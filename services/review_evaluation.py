"""A/B over fixed public reviews: raw repeats versus cold creation plus warm cache reuse."""

from dataclasses import asdict
from decimal import Decimal
from time import monotonic
from typing import Any

import httpx

from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from schemas.review_analysis import ModelAttempt, ReviewCandidate
from schemas.reviews import ReviewSample
from schemas.settings import Settings
from services.review_analysis import OllamaAdapter, ReviewAnalysisService
from services.review_summary import summarize_findings
from services.usage_reporting import aggregate_usage


def reduction_percent(a: int | None, b: int | None) -> str | None:
    if a is None or b is None or a <= 0:
        return None
    return format(Decimal(100) * (Decimal(a) - Decimal(b)) / Decimal(a), "f")


def compare_review_cache(
    sample: ReviewSample,
    product_id: str,
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
    expected_candidates: tuple[ReviewCandidate, ...] | None = None,
) -> dict[str, Any]:
    """Use an isolated migrated database, never the consumer store or a private profile.

    Both arms run the same two workloads. B totals include every cold-creation/repair
    attempt. Cache starts empty (caller owns isolation); warm validation still runs.
    """
    adapter = OllamaAdapter(settings, transport=transport)
    digest = adapter.model_digest()
    arms: dict[str, Any] = {}
    outputs: list[tuple[ReviewCandidate, ...]] = []
    signatures: list[dict[str, Any]] = []
    for arm in ("A", "B"):
        service = ReviewAnalysisService(
            adapter,
            ModelUsageRepository(settings.database_path),
            cache=ReviewCacheRepository(settings.database_path) if arm == "B" else None,
        )
        attempts: list[ModelAttempt] = []
        phases = []
        started = monotonic()
        for phase in ("cold", "warm"):
            run = service.analyze(sample, product_id, authorize_repair=True)
            attempts.extend(run.attempts)
            summary = summarize_findings(sample, product_id, run.candidates)
            signatures.append(
                {
                    "aspects": [asdict(a) for a in summary.aspects],
                    "sentiment": summary.sentiment_counts,
                    "analyzed": summary.analyzed_count,
                }
            )
            outputs.append(run.candidates)
            phases.append(
                {
                    "phase": phase if arm == "B" else "raw-repeat-" + phase,
                    "status": run.status,
                    "cache_hits": run.cache_hit_count,
                    "analyzed_reviews": summary.analyzed_count,
                    "totals": aggregate_usage(run.attempts).model_dump(mode="json"),
                }
            )
        arms[arm] = {
            "phases": phases,
            "elapsed_ms": int((monotonic() - started) * 1000),
            "totals": aggregate_usage(tuple(attempts)).model_dump(mode="json"),
            "attempts": [a.model_dump(mode="json") for a in attempts],
        }
    expected = {r.review_id for r in sample.reviews if r.product_id == product_id}
    same_ids = all(
        {f.review_id for c in output for f in c.findings} == expected for output in outputs
    )
    preserved = bool(expected) and same_ids and all(s == signatures[0] for s in signatures)
    reference_matched = None
    if expected_candidates is not None:
        reference = summarize_findings(sample, product_id, expected_candidates)
        signature = {
            "aspects": [asdict(a) for a in reference.aspects],
            "sentiment": reference.sentiment_counts,
            "analyzed": reference.analyzed_count,
        }
        reference_matched = all(s == signature for s in signatures)
        preserved = preserved and reference_matched
    reduction = reduction_percent(
        arms["A"]["totals"]["input_tokens"], arms["B"]["totals"]["input_tokens"]
    )
    return {
        "checks_passed": preserved,
        "identical_review_ids": same_ids,
        "review_ids": sorted(expected),
        "critical_findings_preserved": preserved,
        "frozen_reference_matched": reference_matched,
        "input_token_reduction_percent": reduction,
        "target_percent": 20,
        "target_met": Decimal(reduction) >= 20 if reduction is not None else None,
        "A": arms["A"],
        "B": arms["B"],
        "model": {
            "tag": settings.ollama_model,
            "digest": digest,
            "temperature": 0,
            "context_tokens": settings.review_context_tokens,
            "output_tokens": settings.review_output_tokens,
            "timeout_seconds": settings.review_timeout_seconds,
        },
        "limitations": [
            "Two identical workloads per arm. B includes cold creation, repairs and warm reuse.",
            "Summary cache is cold at start; model memory is not forcibly unloaded. A precedes B.",
            "Latency is observational, not a randomized benchmark. No hosted comparison.",
            "Local API expenditure $0; device/electricity costs unmeasured.",
            "A missed or unknown 20% target requires tuning; it is never replaced with a claim.",
        ],
    }
