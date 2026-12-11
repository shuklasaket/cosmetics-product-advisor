"""Conservative sample quality and catalog-wide coverage. No source totals are inferred."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from schemas.catalog import CatalogEnvelope
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.review_analysis import ReviewFinding
from schemas.reviews import ReviewRecord, ReviewSample
from services.review_import import normalized_text
from services.review_summary import summarize_findings


def unique_reviews(sample: ReviewSample, product_id: str) -> tuple[ReviewRecord, ...]:
    seen: set[str] = set()
    result = []
    for record in sorted(sample.reviews, key=lambda r: r.review_id):
        if record.product_id != product_id:
            continue
        text = normalized_text(record.text)
        if text not in seen:
            result.append(record)
            seen.add(text)
    return tuple(result)


@dataclass(frozen=True)
class SampleQuality:
    basis: Literal["sample_ratings", "validated_sentiment", "unavailable"]
    score: Decimal
    rating_mean: Decimal | None
    rating_ids: tuple[str, ...]
    sentiment_ids: tuple[str, ...]
    confidence: Literal["unavailable", "low", "medium", "high"]
    factor: Decimal


def sample_quality(
    records: tuple[ReviewRecord, ...],
    findings: tuple[ReviewFinding, ...],
    repetitive: bool,
    *,
    prior_count: int = 5,
) -> SampleQuality:
    rated = tuple(
        r for r in records if r.rating and r.rating.scale_min == 1 and r.rating.scale_max == 5
    )
    ids = {r.review_id for r in records}
    supported = tuple(
        f
        for f in findings
        if f.review_id in ids and f.sentiment in {"positive", "negative", "mixed"}
    )
    count = len(rated) if rated else len(supported)
    band = 0 if count < 10 else 1 if count < 30 else 2
    if repetitive:
        band = max(0, band - 1)
    confidence: Literal["unavailable", "low", "medium", "high"] = (
        "unavailable" if not count else "low" if band == 0 else "medium" if band == 1 else "high"
    )
    factor = (Decimal(".5"), Decimal(".75"), Decimal(1))[band] if count else Decimal(0)
    mean = (
        sum((r.rating.score for r in rated if r.rating), Decimal(0)) / len(rated) if rated else None
    )
    basis: Literal["sample_ratings", "validated_sentiment", "unavailable"]
    if mean is not None:
        # Five neutral pseudo-observations temper the convenience sample, not a source rating.
        quality = (len(rated) * (mean - 1) / 4 + Decimal(prior_count) / 2) / (
            len(rated) + prior_count
        )
        basis = "sample_ratings"
    elif supported:
        values = {"positive": Decimal(1), "negative": Decimal(0), "mixed": Decimal(".5")}
        quality = (
            sum((values[f.sentiment] for f in supported), Decimal(0)) + Decimal(prior_count) / 2
        ) / (len(supported) + prior_count)
        basis = "validated_sentiment"
    else:
        quality, basis = Decimal(0), "unavailable"
    return SampleQuality(
        basis,
        100 * quality * factor,
        mean,
        tuple(r.review_id for r in rated),
        tuple(f.review_id for f in supported),
        confidence,
        factor,
    )


def coverage_rows(
    catalog: CatalogEnvelope, evidence: ReviewScoringEvidence | None, minimum: int = 5
) -> list[dict[str, object]]:
    rows = []
    for product in sorted(
        catalog.products, key=lambda p: (p.category, p.brand, p.name, p.product_id)
    ):
        sample = evidence.sample if evidence else None
        records = unique_reviews(sample, product.product_id) if sample else ()
        summary = (
            summarize_findings(
                sample, product.product_id, evidence.candidates_for(product.product_id)
            )
            if sample and evidence
            else None
        )
        rows.append(
            {
                "Product": f"{product.brand} · {product.name} · {product.variant}",
                "Product ID": product.product_id,
                "Category": product.category,
                "Unique collected": len(records),
                "Analyzed": summary.analyzed_count if summary else 0,
                "Target": minimum,
                "Missing to target": max(0, minimum - len(records)),
                "Coverage": "Ready" if len(records) >= minimum else "Needs reviews",
                "Collection date": min(
                    a.collected_on or sample.collection_date
                    for a in sample.source_aggregates
                    if a.product_id == product.product_id
                ).isoformat()
                if records and sample
                else "Unknown",
                "Sources": "; ".join(sorted({r.source_reference for r in records})),
            }
        )
    return rows
