"""Model-free, session-only hard policy for the Python Policy and Ranking role."""

from datetime import datetime
from hashlib import sha256

from pydantic import TypeAdapter, ValidationError

from schemas.catalog import CatalogEnvelope, UtcTimestamp
from schemas.common import Contract
from schemas.ingredient_screening import IngredientRuleSet, ScreeningInput
from schemas.ranking import CandidateEligibility, EligibilityReason, EligibilityResult
from schemas.requirements import UserRequirements
from services.catalog_policy import evaluate_catalog
from services.ingredient_screening import evaluate_ingredients, screening_input_from_catalog
from services.personal_exclusions import evaluate_personal_exclusions


class EligibilityInputError(ValueError):
    """Fixed diagnostics only; never expose input validation payloads."""


def fingerprint(value: Contract) -> str:
    return sha256(value.model_dump_json().encode()).hexdigest()


def evaluate_eligibility(
    requirements: UserRequirements,
    catalog: CatalogEnvelope,
    rules: IngredientRuleSet,
    *,
    now: datetime,
    screening_inputs: tuple[ScreeningInput, ...] = (),
) -> EligibilityResult:
    """Account for every variant before scoring; accept no caller-supplied decisions.

    Copy/construct bypasses are revalidated recursively. Return values and request
    fingerprints contain personal decisions and must remain session-only.
    """
    try:
        request = UserRequirements.model_validate(requirements.model_dump(warnings=False))
        snapshot = CatalogEnvelope.model_validate(catalog.model_dump(warnings=False))
        rule_set = IngredientRuleSet.model_validate(rules.model_dump(warnings=False))
        assessed = TypeAdapter(UtcTimestamp).validate_python(now)
        supplied: dict[str, ScreeningInput] = {}
        for item in screening_inputs:
            checked = ScreeningInput.model_validate(item.model_dump(warnings=False))
            base = screening_input_from_catalog(snapshot, checked.product_id)
            if checked.product_id in supplied or any(
                getattr(checked, field) != getattr(base, field)
                for field in (
                    "evidence_id",
                    "evidence_version",
                    "category",
                    "declaration",
                    "completeness",
                )
            ):
                raise ValueError("Mismatched screening snapshot")
            supplied[checked.product_id] = checked
    except (ValidationError, ValueError, TypeError, AttributeError, StopIteration):
        raise EligibilityInputError(
            "Invalid eligibility inputs; reload validated snapshots."
        ) from None

    policy = evaluate_catalog(snapshot, now=assessed)
    candidates: list[CandidateEligibility] = []
    for product in sorted(snapshot.products, key=lambda item: item.product_id):
        product_id = product.product_id
        reasons: set[EligibilityReason] = set(policy.qualification(product_id).reason_codes)
        excluded = False
        if product.category != request.category:
            reasons.add("category_mismatch")
            excluded = True
        price = snapshot.resolved_value(product_id, "price_paise")
        availability = snapshot.resolved_value(product_id, "availability")
        if price is None:
            reasons.add("unknown_price")
        elif isinstance(price, int) and price > request.budget_paise:
            reasons.add("over_budget")
            excluded = True
        if availability is None:
            reasons.add("unknown_availability")
        elif isinstance(availability, tuple) and "India" not in availability:
            reasons.add("not_available_in_india")
            excluded = True

        critical = {
            "brand",
            "name",
            "category",
            "variant",
            "price_paise",
            "availability",
            "ingredient_declaration",
            "ingredient_completeness",
        }
        for resolution in snapshot.resolutions:
            if resolution.product_id != product_id or resolution.field_name not in critical:
                continue
            if resolution.status != "selected":
                # Source precedence is informative, never a substitute for resolution.
                field = resolution.field_name
                reasons.add(
                    "unresolved_price"
                    if field == "price_paise"
                    else "unresolved_availability"
                    if field == "availability"
                    else "unresolved_ingredient"
                    if field.startswith("ingredient_")
                    else "unresolved_identity"
                )
        for observation in snapshot.observations:
            if observation.product_id != product_id or observation.field_name not in critical:
                continue
            if observation.validation_status != "verified":
                reasons.add("unverified_critical_evidence")
            if observation.verified_at > assessed:
                reasons.add("future_critical_evidence")

        screening_input = supplied.get(product_id) or screening_input_from_catalog(
            snapshot, product_id
        )
        screening = evaluate_ingredients(screening_input, rule_set)
        personal = evaluate_personal_exclusions(
            declaration=screening_input.declaration, exclusions=request.exclusions, rules=rule_set
        )
        reasons.update(screening.unresolved_reason_codes)
        for finding in screening.findings:
            if finding.status == "prohibited":
                reasons.add("prohibited_ingredient")
                excluded = True
            elif finding.status == "restricted_failed":
                reasons.add("failed_restriction")
                excluded = True
            elif finding.status == "requires_verification":
                reasons.add("unresolved_restriction")
        if personal.excluded:
            reasons.add("personal_exclusion_match")
            excluded = True
        if any(item.status == "requires_clarification" for item in personal.findings):
            reasons.add("personal_clarification_required")
        candidates.append(
            CandidateEligibility(
                product_id=product_id,
                status="excluded"
                if excluded
                else "requires_verification"
                if reasons
                else "eligible",
                reason_codes=tuple(sorted(reasons)),
                screening=screening,
                personal=personal,
            )
        )
    combined = ":".join(
        (
            fingerprint(request),
            fingerprint(snapshot),
            fingerprint(rule_set),
            *(fingerprint(supplied[key]) for key in sorted(supplied)),
        )
    )
    return EligibilityResult(
        assessed_at=assessed,
        input_fingerprint=sha256(combined.encode()).hexdigest(),
        catalog_fingerprint=fingerprint(snapshot),
        rule_set_id=rule_set.rule_set_id,
        rule_set_version=rule_set.version,
        rule_set_fingerprint=fingerprint(rule_set),
        candidates=tuple(candidates),
    )


def validate_eligibility_result(
    result: EligibilityResult,
    requirements: UserRequirements,
    catalog: CatalogEnvelope,
    rules: IngredientRuleSet,
    *,
    now: datetime,
    screening_inputs: tuple[ScreeningInput, ...] = (),
) -> EligibilityResult:
    """Recompute at the scoring boundary; fingerprints alone cannot certify decisions."""
    current = evaluate_eligibility(
        requirements, catalog, rules, now=now, screening_inputs=screening_inputs
    )
    try:
        checked = EligibilityResult.model_validate(result.model_dump(warnings=False))
        if checked != current:
            raise ValueError("Mismatched handoff")
    except (ValidationError, ValueError, TypeError, AttributeError):
        raise EligibilityInputError(
            "Invalid eligibility handoff; recompute before scoring."
        ) from None
    return current
