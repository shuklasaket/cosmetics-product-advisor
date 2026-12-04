"""Deterministic aggregation of validated public review evidence."""

from dataclasses import dataclass
from typing import Literal

from schemas.common import SkinType
from schemas.review_analysis import ReviewCandidate, ReviewFinding
from schemas.reviews import ReviewSample
from services.review_analysis import AnalysisRun
from services.review_import import near_duplicate_pairs, normalized_text
from services.review_validation import validate_candidate


@dataclass(frozen=True)
class AspectSummary:
    aspect: str
    polarity: str
    review_ids: tuple[str, ...]

    @property
    def recurring(self) -> bool:
        return len(self.review_ids) >= 2


@dataclass(frozen=True)
class ReviewSummary:
    source_total_count: int | None
    collected_count: int
    unique_count: int
    analyzed_count: int
    failed_count: int
    unprocessed_count: int
    confidence: Literal["unavailable", "low", "medium", "high"]
    repetitive: bool
    aspects: tuple[AspectSummary, ...]
    relevant_review_ids: tuple[str, ...]
    sentiment_counts: tuple[tuple[str, int], ...]


def summarize_reviews(
    sample: ReviewSample,
    product_id: str,
    run: AnalysisRun | None,
    skin_type: SkinType | None = None,
) -> ReviewSummary:
    return summarize_findings(
        sample,
        product_id,
        run.candidates if run else (),
        skin_type,
        failed_count=run.failed_count if run else 0,
    )


def summarize_findings(
    sample: ReviewSample,
    product_id: str,
    candidates: tuple[ReviewCandidate, ...],
    skin_type: SkinType | None = None,
    *,
    failed_count: int = 0,
) -> ReviewSummary:
    """Reuse validation and coverage without constructing a model run or dispatching one."""
    records = tuple(r for r in sample.reviews if r.product_id == product_id)
    by_id = {r.review_id: r for r in records}
    unique_texts = {normalized_text(r.text) for r in records}
    findings: dict[str, ReviewFinding] = {}
    if candidates:
        # Validate again at publication, including sample changes and duplicate candidates.
        for candidate in candidates:
            batch = tuple(by_id[f.review_id] for f in candidate.findings if f.review_id in by_id)
            validate_candidate(candidate, batch)
            for finding in candidate.findings:
                if finding.review_id in findings:
                    raise ValueError("Duplicate analyzed review.")
                findings[finding.review_id] = finding
    aspects: dict[tuple[str, str], set[str]] = {}
    relevant: list[str] = []
    sentiment: dict[str, int] = {}
    seen_text: set[str] = set()
    for finding in findings.values():
        text = normalized_text(by_id[finding.review_id].text)
        if text in seen_text:
            continue
        seen_text.add(text)
        sentiment[finding.sentiment] = sentiment.get(finding.sentiment, 0) + 1
        for polarity, labels in (
            ("positive", finding.positive_aspects),
            ("negative", finding.negative_aspects),
        ):
            for label in labels:
                aspects.setdefault((polarity, label), set()).add(finding.review_id)
        if skin_type is not None and skin_type in finding.explicit_skin_types:
            relevant.append(finding.review_id)
    analyzed = len(seen_text)
    repetitive = len(unique_texts) < len(records) or near_duplicate_pairs(records) > 0
    band = 0 if analyzed < 10 else 1 if analyzed < 30 else 2
    if repetitive:
        band = max(0, band - 1)
    totals = [s.source_total_count for s in sample.source_aggregates if s.product_id == product_id]
    total = (
        sum(t for t in totals if t is not None)
        if totals and all(t is not None for t in totals)
        else None
    )
    failed = min(failed_count, len(unique_texts) - analyzed)
    return ReviewSummary(
        total,
        len(records),
        len(unique_texts),
        analyzed,
        failed,
        len(unique_texts) - analyzed - failed,
        "unavailable"
        if not analyzed
        else "low"
        if band == 0
        else "medium"
        if band == 1
        else "high",
        repetitive,
        tuple(
            AspectSummary(label, polarity, tuple(sorted(ids)))
            for (polarity, label), ids in sorted(aspects.items())
        ),
        tuple(sorted(relevant)),
        tuple(sorted(sentiment.items())),
    )
