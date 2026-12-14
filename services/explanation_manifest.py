"""Project selected product evidence into trusted explanation facts and citations."""

from hashlib import sha256

from schemas.catalog import CatalogEnvelope, FactName, FactObservation
from schemas.common import SkinType
from schemas.explanations import (
    ClaimChoice,
    ExplanationCitation,
    ExplanationFacts,
    ExplanationProduct,
)
from schemas.ingredient_screening import IngredientRuleSet
from schemas.ranking_scores import NumericScore, RankingResult, ReviewScoringEvidence
from services.review_summary import summarize_findings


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
