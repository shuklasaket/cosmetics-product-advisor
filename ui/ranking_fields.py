"""Comparison summaries and detailed score/evidence audit fields."""

from schemas.catalog import CatalogEnvelope, FactName
from schemas.ranking_scores import ProductScore, RankingResult, ReviewScoringEvidence
from services.catalog_policy import CatalogPolicyResult, evaluate_catalog
from services.review_summary import summarize_findings
from ui.catalog_results import _fact_text, _selected_evidence


def _fact(catalog: CatalogEnvelope, pid: str, field: FactName, policy: CatalogPolicyResult) -> str:
    text = _fact_text(field, catalog.resolved_value(pid, field))
    evidence = _selected_evidence(catalog, pid, field)
    fact = next((f for f in policy.facts if f.product_id == pid and f.field_name == field), None)
    sources = {s.source_id: s for s in catalog.sources}
    origins = [
        f"{o.evidence_id} · {sources[o.source_id].attribution} · {o.validation_status} "
        f"{o.verified_at.isoformat()} · {o.source_reference}"
        for o in evidence
    ]
    return (
        text
        + "\n"
        + "\n".join(origins or ["No selected source evidence."])
        + (f"\nFreshness: {fact.freshness if fact else 'unknown'}")
    )


def audit_fields(
    catalog: CatalogEnvelope,
    result: RankingResult,
    score: ProductScore,
    review: ReviewScoringEvidence | None,
) -> dict[str, str]:
    """Full provenance and policy details, available only in the collapsed audit."""
    pid = score.product_id
    basis_label = {
        "source_aggregate": "Source-wide rating with analyzed coverage",
        "sample_ratings": "Collected customer star ratings",
        "validated_sentiment": "Supported customer review sentiment",
        "unavailable": "Unavailable",
    }[score.review_details.basis]
    product = next(p for p in catalog.products if p.product_id == pid)
    policy = evaluate_catalog(catalog, now=result.assessed_at)
    fields = {
        "Product / variant": f"{product.brand} · {product.name} · {product.variant} · {pid}",
        "Pack size": _fact(catalog, pid, "pack_size", policy),
        "India price / date / source": _fact(catalog, pid, "price_paise", policy),
        "Declared skin-type claims / origins": _fact(catalog, pid, "skin_type_claims", policy),
        "Source rating / scale": _fact(catalog, pid, "rating", policy),
        "Source review count": _fact(catalog, pid, "review_count", policy),
    }
    if review is not None:
        summary = summarize_findings(review.sample, pid, review.candidates_for(pid))
        source_total = summary.source_total_count
        fields["Review coverage"] = (
            f"Source total: {source_total if source_total is not None else 'Unknown'}; "
            f"collected: {summary.collected_count}; unique: {summary.unique_count}; "
            f"analyzed: {summary.analyzed_count}; unprocessed: {summary.unprocessed_count}; "
            f"confidence: {summary.confidence}; repetitive: {summary.repetitive}. "
            "Source totals may extend beyond the sample; coverage is not a probability."
        )
        records = {r.review_id: r for r in review.sample.reviews}
        for label, polarity in (("Benefits", "positive"), ("Drawbacks", "negative")):
            fields[label] = (
                "\n".join(
                    f"{a.aspect} ({'Recurring' if a.recurring else 'Single observation'}): "
                    + "; ".join(f"{rid} · {records[rid].source_reference}" for rid in a.review_ids)
                    for a in summary.aspects
                    if a.polarity == polarity
                )
                or "Unknown — no supported finding."
            )
    else:
        fields["Review coverage"] = "Unavailable — analyzed: 0; review evidence score R=0."
        fields["Benefits"] = fields["Drawbacks"] = "Unknown — no validated review analysis."
    fields["Review availability"] = (
        "No imported customer reviews; customer findings unavailable."
        if not score.review_details.unique_count
        else f"{score.review_details.unique_count} unique customer reviews collected; "
        f"{score.review_details.analyzed_count} analyzed. "
        f"Ranking evidence: {basis_label}."
    )
    details = score.review_details
    fields["Sample customer rating"] = (
        f"{details.sample_rating_mean:.2f} / 5 from "
        f"{details.sample_rating_count} unique sample reviews. "
        "Collected sample only; this is not the source-wide rating or count."
        if details.sample_rating_mean is not None
        else "Unknown — no compatible sample star ratings."
    )
    fields["Review ranking basis"] = (
        f"{basis_label}; coverage factor {details.coverage_factor}; "
        "small convenience samples are limited evidence, not customer consensus."
    )
    fields["Ingredient status"] = (
        "Eligible within limited checks; no safety or allergy guarantee. "
        f"Rule set: {result.eligibility.rule_set_id} / {result.eligibility.rule_set_version}. "
        "Coverage is limited; complete regulatory compliance is not established.\n"
        + _fact(catalog, pid, "ingredient_completeness", policy)
        + "\n"
        + _fact(catalog, pid, "ingredient_declaration", policy)
    )
    fields["Sponsorship"] = _fact(catalog, pid, "sponsorship", policy)
    for label, value, weight in zip(
        ("Comparative fit S", "Review evidence R", "Ingredient evidence I", "Affordability P"),
        (score.suitability, score.review, score.ingredient, score.affordability),
        result.policy.weights,
        strict=True,
    ):
        fields[label] = f"{value:.2f} / 100 · weight {weight}"
    fields["Total comparative score"] = f"{score.total:.2f} / 100"
    rating_ids = ", ".join(score.review_details.rating_evidence_ids) or "Unavailable"
    fields["Score evidence / policy"] = (
        f"{result.policy.version}; precision {result.policy.precision}; "
        f"C={score.review_details.category_mean}; aggregate prior n={result.policy.prior_count}; "
        f"sample prior n={result.policy.sample_prior_count}; "
        f"coverage factor={score.review_details.coverage_factor}; "
        f"compatible rating evidence: {rating_ids}; "
        "attribute support: "
        + "; ".join(
            f"{s.attribute} / {s.origin} / {', '.join(s.reference_ids)}" for s in score.support
        )
    )
    return fields


def comparison_fields(
    catalog: CatalogEnvelope,
    result: RankingResult,
    score: ProductScore,
    review: ReviewScoringEvidence | None,
) -> dict[str, str]:
    """Shopper-facing summaries; provenance and policy records stay in the audit."""
    pid = score.product_id
    product = next(p for p in catalog.products if p.product_id == pid)

    def fact(field: FactName) -> str:
        value = catalog.resolved_value(pid, field)
        if value is None or value == () or isinstance(value, str) and not value.strip():
            return "Not Available"
        return _fact_text(field, value)

    price_sources = _selected_evidence(catalog, pid, "price_paise")
    sources = {source.source_id: source for source in catalog.sources}
    price_context = "; ".join(
        dict.fromkeys(
            f"{sources[item.source_id].attribution}, checked {item.verified_at.date()}"
            for item in price_sources
        )
    )
    details = score.review_details
    coverage = (
        f"{details.unique_count} unique customer reviews collected; "
        f"analyzed: {details.analyzed_count}."
        if details.unique_count
        else "No customer reviews collected."
    )
    if details.sample_rating_mean is not None:
        coverage += (
            f" Sample rating: {details.sample_rating_mean:.2f} / 5 from "
            f"{details.sample_rating_count} reviews (collected sample only)."
        )
    summary = summarize_findings(review.sample, pid, review.candidates_for(pid)) if review else None
    if summary is not None:
        coverage += (
            f" {summary.collected_count} records collected; "
            f"coverage confidence: {summary.confidence}."
        )
    findings = []
    for label, polarity in (("Benefits", "positive"), ("Drawbacks", "negative")):
        observations = []
        if summary is not None:
            observations = [
                f"{aspect.aspect} ({'Recurring' if aspect.recurring else 'Single observation'})"
                for aspect in summary.aspects
                if aspect.polarity == polarity
            ]
        findings.append(f"{label}: " + ("; ".join(observations) or "Not Available"))
    coverage += " Sample evidence is not customer consensus."
    source_rating = (
        "Source-wide customer rating: "
        + fact("rating")
        + "; source review count: "
        + fact("review_count")
    )
    declaration = fact("ingredient_completeness")
    return {
        "Product / variant": f"{product.brand} · {product.name} · {product.variant}",
        "Price / pack": f"{fact('price_paise')} · {fact('pack_size')}"
        + (f" · {price_context}" if price_context else ""),
        "Declared skin-type claims": fact("skin_type_claims") + " (source claim)",
        "Source rating": source_rating,
        "Review coverage": coverage,
        "Customer observations": "\n".join(findings),
        "Ingredient status": f"Eligible within limited checks; declaration: {declaration.lower()}.",
        "Sponsorship": fact("sponsorship"),
        "Total comparative score": f"{score.total:.2f} / 100",
        "Score breakdown": (
            f"Comparative fit {score.suitability:.2f}; Review evidence {score.review:.2f}; "
            f"Ingredient evidence {score.ingredient:.2f}; Affordability {score.affordability:.2f} "
            "(each out of 100)"
        ),
    }
