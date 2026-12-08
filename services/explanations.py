"""Pure Python claim validation and rendering; no model, network, logging or storage.

Only build_manifest produces the trusted manifest. Model output may supply an
ExplanationCandidate, never a manifest, citations, final facts or display wording.
The trusted caller must rebuild the manifest whenever request/evidence/time changes.
"""

from datetime import datetime
from hashlib import sha256
from typing import Literal

from schemas.catalog import CatalogEnvelope, FactName, FactObservation
from schemas.common import SkinType
from schemas.explanations import (
    ClaimChoice,
    ExplanationCandidate,
    ExplanationCitation,
    ExplanationFacts,
    ExplanationManifest,
    ExplanationProduct,
    ExplanationResult,
    RenderedClaim,
    RenderedExplanationProduct,
)
from schemas.ingredient_screening import IngredientRuleSet, ScreeningInput
from schemas.ranking_scores import NumericScore, RankingResult, ReviewScoringEvidence
from schemas.requirements import UserRequirements
from services.ranking_scores import rank_products
from services.review_summary import summarize_findings


class ExplanationInputError(ValueError):
    """Fixed payload-free boundary diagnostic."""


def _id(*parts: str) -> str:
    # Session-only opaque citation IDs; retain 128 bits and the original evidence mapping.
    return "exp-" + sha256("\0".join(parts).encode()).hexdigest()[:32]


def _selected(catalog: CatalogEnvelope, pid: str, field: FactName) -> tuple[FactObservation, ...]:
    ids = {
        eid
        for r in catalog.resolutions
        if r.product_id == pid and r.field_name == field and r.status == "selected"
        for eid in r.evidence_ids
    }
    return tuple(
        sorted(
            (o for o in catalog.observations if o.evidence_id in ids), key=lambda o: o.evidence_id
        )
    )


def _catalog_citation(catalog: CatalogEnvelope, item: FactObservation) -> ExplanationCitation:
    source = next(s for s in catalog.sources if s.source_id == item.source_id)
    return ExplanationCitation(
        evidence_id=_id("catalog", item.evidence_id),
        product_id=item.product_id,
        kind="catalog",
        origin=source.source_type,
        original_id=item.evidence_id,
        reference=item.source_reference,
        dated_on=item.verified_at.date(),
        version=item.content_version,
    )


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


FACT_FIELDS: tuple[FactName, ...] = ("brand", "name", "variant", "pack_size", "price_paise")
INGREDIENT_FIELDS: tuple[FactName, ...] = ("ingredient_declaration", "ingredient_completeness")


def _product(
    catalog: CatalogEnvelope,
    rules: IngredientRuleSet,
    ranking: RankingResult,
    pid: str,
    rank: int,
    review: ReviewScoringEvidence | None,
    skin_type: SkinType,
) -> ExplanationProduct:
    product = next(p for p in catalog.products if p.product_id == pid)
    score = next(p for p in ranking.shortlist if p.product_id == pid)
    screening = next(c.screening for c in ranking.eligibility.eligible if c.product_id == pid)
    citations: dict[str, ExplanationCitation] = {}
    options: list[ClaimChoice] = []
    limitations = [
        "Ingredient checks cover only the supplied declaration and versioned rule set; "
        "they do not establish overall safety, efficacy or regulatory compliance.",
        "Comparative scores describe preference fit, evidence coverage and affordability; "
        "they are not effectiveness, safety probabilities or pack-normalized value.",
        "Evidence may be incomplete; individual experience may differ.",
    ]
    fact_citations = tuple(
        _catalog_citation(catalog, item)
        for field in FACT_FIELDS
        for item in _selected(catalog, pid, field)
    )
    citations.update((c.evidence_id, c) for c in fact_citations)
    for support in score.support:
        if support.origin != "catalog_claim":
            continue
        observations = tuple(
            o
            for o in _selected(catalog, pid, "skin_type_claims")
            if o.evidence_id in support.reference_ids
        )
        # The ranking has already validated current support for the requested attribute.
        # Preserve the minimum relevant attribute only, not other claimed skin types.
        claims = catalog.resolved_value(pid, "skin_type_claims")
        if not isinstance(claims, tuple):
            continue
        for skin in claims:
            if skin != skin_type:
                continue
            refs = tuple(_catalog_citation(catalog, o) for o in observations)
            citations.update((c.evidence_id, c) for c in refs)
            options.append(
                ClaimChoice.model_validate(
                    {
                        "kind": "product_claim",
                        "code": "skin_type_claim",
                        "value": skin,
                        "evidence_ids": tuple(c.evidence_id for c in refs),
                    }
                )
            )
    ingredient_refs = tuple(
        _catalog_citation(catalog, o)
        for field in INGREDIENT_FIELDS
        for o in _selected(catalog, pid, field)
    )
    citations.update((c.evidence_id, c) for c in ingredient_refs)
    rule_refs = tuple(
        ExplanationCitation(
            evidence_id=_id("rule", pid, r.rule_id),
            product_id=pid,
            kind="rule",
            origin="rule",
            original_id=r.rule_id,
            reference=r.source_reference,
            dated_on=r.checked_on,
            version=r.version,
            section=r.source_section,
        )
        for r in rules.rules
    )
    citations.update((c.evidence_id, c) for c in rule_refs)
    options.append(
        ClaimChoice(
            kind="screening_finding",
            code="screening_status",
            evidence_ids=tuple(c.evidence_id for c in (*ingredient_refs, *rule_refs)),
        )
    )
    for finding in screening.findings:
        if finding.status == "restricted_satisfied":
            rule = next(c for c in rule_refs if c.original_id == finding.rule_id)
            options.append(
                ClaimChoice(
                    kind="screening_finding",
                    code="restricted_satisfied",
                    evidence_ids=(*tuple(c.evidence_id for c in ingredient_refs), rule.evidence_id),
                )
            )
    computed = ExplanationCitation(
        evidence_id=_id("score", pid, ranking.catalog_version),
        product_id=pid,
        kind="computed",
        origin="computed",
        original_id=pid,
        reference=f"document:{ranking.policy.version}",
        dated_on=ranking.assessed_at.date(),
        version=ranking.policy.version,
    )
    citations[computed.evidence_id] = computed
    options.append(
        ClaimChoice(
            kind="comparative_score_fact",
            code="comparative_score",
            evidence_ids=(computed.evidence_id,),
        )
    )
    negative = False
    analyzed = 0
    if review is not None:
        summary = summarize_findings(review.sample, pid, review.candidates_for(pid))
        analyzed = summary.analyzed_count
        records = {r.review_id: r for r in review.sample.reviews}
        for aspect in summary.aspects:
            review_refs: list[str] = []
            for rid in aspect.review_ids:
                record = records[rid]
                citation = ExplanationCitation(
                    evidence_id=_id(
                        "review", review.sample.sample_id, pid, aspect.polarity, aspect.aspect, rid
                    ),
                    product_id=pid,
                    kind="review",
                    origin="customer",
                    original_id=rid,
                    reference=record.source_reference,
                    dated_on=record.review_date,
                    version=ranking.review_version or "unavailable",
                    sample_id=review.sample.sample_id,
                    source_total_count=summary.source_total_count,
                    collected_count=summary.collected_count,
                    analyzed_count=summary.analyzed_count,
                    supporting_count=len(aspect.review_ids),
                    review_ids=aspect.review_ids,
                )
                citations[citation.evidence_id] = citation
                review_refs.append(citation.evidence_id)
            options.append(
                ClaimChoice.model_validate(
                    {
                        "kind": "review_observation",
                        "code": f"review_{aspect.polarity}",
                        "value": aspect.aspect,
                        "evidence_ids": tuple(review_refs),
                    }
                )
            )
            negative |= aspect.polarity == "negative"
        source_total = (
            summary.source_total_count if summary.source_total_count is not None else "unknown"
        )
        limitations.append(
            f"Review sample {review.sample.sample_id}: {summary.analyzed_count} analyzed of "
            f"{summary.unique_count} unique / {summary.collected_count} collected; source total "
            f"{source_total}; "
            f"coverage confidence {summary.confidence}. This is sample evidence, not consensus."
        )
    if not analyzed:
        limitations.append("Review evidence unavailable; no customer benefit is inferred.")
    if not any(o.code == "review_positive" for o in options):
        limitations.append(
            "Customer benefit evidence unavailable; no positive observation is inferred."
        )
    if not negative:
        limitations.append(
            "Drawback evidence unavailable; absence of findings is not absence of drawbacks."
        )
    if product.pack_size is None:
        limitations.append("Pack size information unavailable.")
    if not score.review_details.rating_evidence_ids:
        limitations.append("Current compatible rating information unavailable.")
    if not any(o.code == "skin_type_claim" for o in options):
        limitations.append("Current sourced skin-type suitability claim unavailable.")
    price = catalog.resolved_value(pid, "price_paise")
    if type(price) is not int or screening.eligibility != "eligible_within_checks":
        raise ValueError("Invalid selected product")
    return ExplanationProduct(
        facts=ExplanationFacts(
            product_id=pid,
            rank=rank,
            brand=product.brand,
            name=product.name,
            variant=product.variant,
            pack_size=product.pack_size,
            price_paise=price,
            score=score.total,
            components=NumericScore.model_validate(score.numeric_fields()),
            policy_version=ranking.policy.version,
            screening_status=screening.eligibility,
            citations=(*fact_citations, *ingredient_refs, *rule_refs, computed),
        ),
        options=tuple(options),
        evidence=tuple(citations.values()),
        limitations=tuple(limitations),
    )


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
