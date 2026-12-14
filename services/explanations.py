"""Pure Python claim validation and rendering; no model, network, logging or storage.

Only build_manifest produces the trusted manifest. Model output may supply an
ExplanationCandidate, never a manifest, citations, final facts or display wording.
The trusted caller must rebuild the manifest whenever request/evidence/time changes.
"""

from datetime import datetime
from typing import Literal

from schemas.catalog import CatalogEnvelope
from schemas.explanations import (
    ClaimChoice,
    ExplanationCandidate,
    ExplanationCitation,
    ExplanationManifest,
    ExplanationResult,
    RenderedClaim,
    RenderedExplanationProduct,
)
from schemas.ingredient_screening import IngredientRuleSet, ScreeningInput
from schemas.ranking_scores import RankingResult, ReviewScoringEvidence
from schemas.requirements import UserRequirements
from services.explanation_manifest import _product
from services.ranking_scores import rank_products


class ExplanationInputError(ValueError):
    """Fixed payload-free boundary diagnostic."""


def build_manifest(
    requirements: UserRequirements,
    catalog: CatalogEnvelope,
    rules: IngredientRuleSet,
    ranking: RankingResult,
    *,
    now: datetime,
    review_evidence: ReviewScoringEvidence | None = None,
    screening_inputs: tuple[ScreeningInput, ...] = (),
) -> ExplanationManifest:
    """Recompute the trusted ranking before projecting the minimum selected payload.

    Personal requirements are used for validation here, never copied wholesale to
    the model handoff. In particular budget/avoid lists/private fingerprints and
    raw review text do not enter it. No global/persistent cache is used.
    """
    try:
        snap = CatalogEnvelope.model_validate(catalog.model_dump(warnings=False))
        rule_set = IngredientRuleSet.model_validate(rules.model_dump(warnings=False))
        supplied = RankingResult.model_validate(ranking.model_dump(warnings=False))
        review = (
            None
            if review_evidence is None
            else ReviewScoringEvidence.model_validate(review_evidence.model_dump(warnings=False))
        )
        actual = rank_products(
            requirements,
            snap,
            rule_set,
            now=now,
            review_evidence=review,
            screening_inputs=screening_inputs,
            policy=supplied.policy,
        )
        if supplied != actual:
            raise ValueError("Ranking snapshot mismatch")
        products = tuple(
            _product(
                snap, rule_set, actual, score.product_id, index, review, requirements.skin_type
            )
            for index, score in enumerate(actual.shortlist, 1)
        )
        return ExplanationManifest(
            assessed_at=actual.assessed_at,
            catalog_version=actual.catalog_version,
            review_version=actual.review_version,
            rule_set_version=rule_set.version,
            products=products,
        )
    except (ValueError, TypeError, AttributeError, KeyError, StopIteration):
        raise ExplanationInputError(
            "Invalid explanation inputs; rebuild validated snapshots."
        ) from None


def _wording(claim: ClaimChoice, refs: tuple[ExplanationCitation, ...]) -> str:
    if claim.code == "skin_type_claim":
        label = (
            "Manufacturer claim"
            if all(c.origin == "manufacturer" for c in refs)
            else "Sourced product claim"
        )
        return (
            f"{label}: suitability for {claim.value} skin is stated, not independently established."
        )
    if claim.code in ("review_positive", "review_negative"):
        count = refs[0].supporting_count
        return (
            f"Customer observation ({count} supporting review(s)): {claim.value}. "
            "This describes the analyzed sample, not an established product effect."
        )
    if claim.code == "restricted_satisfied":
        return (
            "An applicable restriction was satisfied within the supplied checks; "
            "see exact rule references."
        )
    if claim.code == "screening_status":
        return (
            "Eligible within the supplied ingredient checks only; "
            "see declaration and exact rule coverage."
        )
    return (
        "Selected by the recorded comparative scoring policy; "
        "immutable component scores and rank are shown with the product facts."
    )


def explain(manifest: ExplanationManifest, candidate: object = None) -> ExplanationResult:
    """Validate an untrusted candidate against an app-built manifest or use fallback.

    All negative review evidence and screening/score context are mandatory even if
    the candidate omits them. Neither candidates nor source text become prose.
    """
    try:
        trusted = ExplanationManifest.model_validate(manifest.model_dump(warnings=False))
    except (ValueError, TypeError, AttributeError):
        raise ExplanationInputError(
            "Invalid explanation inputs; rebuild validated snapshots."
        ) from None
    checked = None
    resolved_choices: tuple[tuple[ClaimChoice, ...], ...] | None = None
    code: Literal["supported_choices", "invalid_candidate", "unavailable"] = (
        "unavailable" if candidate is None else "invalid_candidate"
    )
    if candidate is not None:
        try:
            checked = ExplanationCandidate.model_validate(
                candidate.model_dump(warnings=False)
                if isinstance(candidate, ExplanationCandidate)
                else candidate
            )
            if tuple(p.product_id for p in checked.products) != tuple(
                p.facts.product_id for p in trusted.products
            ):
                raise ValueError("Selection mismatch")
            resolved: list[tuple[ClaimChoice, ...]] = []
            for product, choices in zip(trusted.products, checked.products, strict=True):
                selectable = {
                    option_id
                    for option_id, option in enumerate(product.options)
                    if option.code in ("skin_type_claim", "review_positive")
                }
                if len(set(choices.option_ids)) != len(choices.option_ids) or any(
                    option_id not in selectable for option_id in choices.option_ids
                ):
                    raise ValueError("Unsupported claim")
                resolved.append(tuple(product.options[i] for i in choices.option_ids))
            resolved_choices = tuple(resolved)
            code = "supported_choices"
        except (ValueError, TypeError, AttributeError):
            checked = None
            resolved_choices = None
    rendered = []
    for index, product in enumerate(trusted.products):
        chosen = set(product.options if resolved_choices is None else resolved_choices[index])
        chosen.update(
            c
            for c in product.options
            if c.code
            in ("review_negative", "screening_status", "restricted_satisfied", "comparative_score")
        )
        claims = []
        evidence = {c.evidence_id: c for c in product.evidence}
        for option in product.options:
            if option in chosen:
                refs = tuple(evidence[eid] for eid in option.evidence_ids)
                claims.append(
                    RenderedClaim(claim=option, text=_wording(option, refs), citations=refs)
                )
        rendered.append(
            RenderedExplanationProduct(
                facts=product.facts, claims=tuple(claims), limitations=product.limitations
            )
        )
    return ExplanationResult(
        status="fallback" if checked is None else "validated",
        validation_code=code,
        generation_status="AI explanation unavailable; showing validated factual explanation."
        if checked is None
        else "Validated explanation claim choices; wording and facts rendered by Python.",
        products=tuple(rendered),
    )
