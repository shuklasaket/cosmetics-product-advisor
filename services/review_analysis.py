"""Direct, bounded local review extraction. Candidate findings never authorize controls."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from uuid import uuid4

import httpx
from pydantic import ValidationError

from repositories.model_usage import ModelUsageRepository, UsageStorageError
from repositories.review_cache import ReviewCacheRepository
from schemas.review_analysis import ModelAttempt, ReviewCandidate
from schemas.reviews import ReviewRecord, ReviewSample
from services.review_inference import (
    SYSTEM,
    OllamaAdapter,
    SamplePlan,
    input_bound,
    payload,
    plan_reviews,
    token_count,
)
from services.review_validation import (
    cache_key,
    validate_candidate,
)

__all__ = [
    "SYSTEM",
    "AnalysisRun",
    "OllamaAdapter",
    "ReviewAnalysisService",
    "SamplePlan",
    "input_bound",
    "payload",
    "plan_reviews",
    "token_count",
]


@dataclass(frozen=True)
class AnalysisRun:
    run_id: str
    status: str
    plan: SamplePlan
    attempts: tuple[ModelAttempt, ...]
    candidates: tuple[ReviewCandidate, ...]
    submitted_count: int
    candidate_count: int
    failed_count: int
    unprocessed_count: int
    truncated_count: int = 0
    cache_hit_count: int = 0
    model_digest: str | None = None


class ReviewAnalysisService:
    def __init__(
        self,
        adapter: OllamaAdapter,
        usage: ModelUsageRepository,
        *,
        clock: Callable[[], float] = monotonic,
        cache: ReviewCacheRepository | None = None,
    ) -> None:
        self.adapter = adapter
        self.usage = usage
        self.clock = clock
        self.cache = cache

    def _key(self, batch: tuple[ReviewRecord, ...], digest: str | None) -> str:
        settings = self.adapter.settings
        return cache_key(
            batch,
            json.dumps(
                {
                    "model": settings.ollama_model,
                    "digest": digest,
                    "context": settings.review_context_tokens,
                    "output": settings.review_output_tokens,
                    "temperature": 0,
                },
                sort_keys=True,
            ),
        )

    def cached(self, sample: ReviewSample, product_id: str, *, digest: str | None) -> AnalysisRun:
        """Read supported batches only. No adapter request, inference or usage reservation."""
        plan = plan_reviews(sample, product_id, self.adapter.settings)
        candidates = []
        if self.cache is not None and digest and self.adapter.settings.ollama_model:
            for batch in plan.batches:
                candidate = self.cache.read(self._key(batch, digest), batch)
                if candidate is not None:
                    candidates.append(candidate)
        count = sum(len(c.findings) for c in candidates)
        return AnalysisRun(
            uuid4().hex,
            "candidates" if count else "unavailable",
            plan,
            (),
            tuple(candidates),
            count,
            count,
            0,
            plan.unique_count - count,
            cache_hit_count=len(candidates),
            model_digest=digest,
        )

    def analyze(
        self,
        sample: ReviewSample,
        product_id: str,
        *,
        cancelled: Callable[[], bool] = lambda: False,
        authorize_repair: bool = False,
        allow_fresh: bool = True,
        deadline_at: float | None = None,
    ) -> AnalysisRun:
        settings = self.adapter.settings
        plan = plan_reviews(sample, product_id, settings)
        run_id = uuid4().hex
        deadline = (
            min(self.clock() + 300, deadline_at) if deadline_at is not None else self.clock() + 300
        )
        attempts: list[ModelAttempt] = []
        candidates: list[ReviewCandidate] = []
        submitted = candidate_count = failed = 0
        cache_hits = 0
        repair_used = False
        digest = self.adapter.model_digest() if self.cache is not None else None
        cache_available = self.cache is not None and digest is not None
        status = "unavailable"
        if settings.ollama_model is not None:
            queue = list(enumerate(plan.batches))
            retrying = False
            while queue:
                index, batch = queue.pop(0)
                key = self._key(batch, digest)
                if cancelled() or self.clock() >= deadline:
                    status = "cancelled" if cancelled() else "deadline"
                    break
                cached = (
                    self.cache.read(key, batch)
                    if cache_available and self.cache is not None
                    else None
                )
                if cached is not None:
                    candidates.append(cached)
                    candidate_count += len(batch)
                    submitted += len(batch)
                    cache_hits += 1
                    continue
                if not allow_fresh:
                    continue  # Still inspect later cached batches without reserving model work.
                if len(attempts) >= 6:
                    break
                if cancelled() or self.clock() >= deadline:
                    status = "cancelled" if cancelled() else "deadline"
                    break
                event = ModelAttempt(
                    attempt_id=uuid4().hex,
                    run_id=run_id,
                    product_id=product_id,
                    sample_id=sample.sample_id,
                    batch_index=index,
                    model=settings.ollama_model,
                    model_digest=digest,
                    started_at=datetime.now(UTC).isoformat(),
                    duration_ms=0,
                    outcome="started",
                )
                # Persist before dispatch. A crash leaves an honest started/unknown record.
                try:
                    self.usage.save(event)
                except UsageStorageError:
                    status = "accounting_unavailable"
                    break
                start = self.clock()
                if cancelled() or start >= deadline:
                    status = "cancelled" if cancelled() else "deadline"
                    stopped = ModelAttempt.model_validate(
                        {
                            **event.model_dump(),
                            "outcome": status,
                            "dispatch_status": "not_dispatched",
                        }
                    )
                    try:
                        self.usage.save(stopped)
                    except UsageStorageError:
                        status = "accounting_unavailable"
                    break
                if not retrying:
                    submitted += len(batch)
                outcome = "unavailable"
                measured_in = measured_out = None
                candidate = None
                try:
                    response = self.adapter.request(
                        "/api/chat",
                        payload(batch, settings, repair=retrying),
                        min(settings.review_timeout_seconds, max(0.001, deadline - start)),
                    )

                    measured_in = token_count(response.get("prompt_eval_count"))
                    measured_out = token_count(response.get("eval_count"))
                    message = response.get("message")
                    if (
                        response.get("done") is not True
                        or response.get("done_reason") == "length"
                        or response.get("model", settings.ollama_model) != settings.ollama_model
                        or not isinstance(message, dict)
                        or message.get("tool_calls")
                        or measured_out is not None
                        and measured_out > settings.review_output_tokens
                    ):
                        raise ValueError("Incomplete or unsupported output.")
                    candidate = ReviewCandidate.model_validate_json(message.get("content", ""))
                    ids = [f.review_id for f in candidate.findings]
                    if set(ids) != {r.review_id for r in batch} or len(ids) != len(batch):
                        raise ValueError("Candidate review coverage mismatch.")
                    candidate = validate_candidate(candidate, batch)
                    outcome = "candidate"
                except httpx.TimeoutException:
                    outcome = "timeout"
                except httpx.HTTPError:
                    outcome = "unavailable"
                except (ValidationError, ValueError, TypeError):
                    outcome = "invalid_output"
                if cancelled():
                    outcome = "cancelled"
                elif self.clock() >= deadline:
                    outcome = "deadline"
                event = ModelAttempt.model_validate(
                    {
                        **event.model_dump(),
                        "duration_ms": max(0, int((self.clock() - start) * 1000)),
                        "outcome": outcome,
                        "dispatch_status": "dispatched",
                        "input_tokens": measured_in,
                        "output_tokens": measured_out,
                        "token_provenance": "measured"
                        if measured_in is not None and measured_out is not None
                        else "partial"
                        if measured_in is not None or measured_out is not None
                        else "unknown",
                    }
                )
                attempts.append(event)
                try:
                    self.usage.save(event)
                except UsageStorageError:
                    status = "accounting_unavailable"
                    failed += len(batch)
                    break
                if outcome == "candidate" and candidate is not None:
                    candidates.append(candidate)
                    candidate_count += len(batch)
                    if cache_available and self.cache is not None:
                        self.cache.save(key, candidate, batch)
                elif (
                    outcome == "invalid_output"
                    and authorize_repair
                    and not repair_used
                    and len(attempts) < 6
                ):
                    repair_used = True
                    retrying = True
                    queue.insert(0, (index, batch))
                    continue
                else:
                    failed += len(batch)
                retrying = False
                if outcome in {"unavailable", "timeout", "cancelled", "deadline"}:
                    status = outcome
                    break
            else:
                status = "candidates" if candidate_count else "unavailable"
        failed = submitted - candidate_count
        if status == "unavailable" and candidate_count:
            status = "candidates"
        if (
            status in {"candidates", "unavailable"}
            and candidate_count
            and (failed or submitted < plan.unique_count)
        ):
            status = "partial"
        return AnalysisRun(
            run_id,
            status,
            plan,
            tuple(attempts),
            tuple(candidates),
            submitted,
            candidate_count,
            failed,
            plan.unique_count - submitted,
            cache_hit_count=cache_hits,
            model_digest=digest,
        )
