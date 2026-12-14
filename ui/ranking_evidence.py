"""Read current validated review evidence without dispatching inference."""

from collections.abc import Mapping

from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.review_analysis import ReviewCandidate
from schemas.settings import Settings
from services.review_analysis import AnalysisRun, OllamaAdapter, ReviewAnalysisService
from services.review_validation import cache_key


def session_review_evidence(
    settings: Settings, state: Mapping[str, object]
) -> ReviewScoringEvidence | None:
    """Consume current explicit analysis (including its validated cache hits), never dispatch."""
    sample = ReviewRepository(settings.database_path).read()
    if sample is None:
        return None
    candidates: list[ReviewCandidate] = []
    missing: list[str] = []
    adapter = OllamaAdapter(settings)
    cache = ReviewCacheRepository(settings.database_path)
    bound_session = any(
        isinstance(stored, tuple)
        and len(stored) == 2
        and isinstance(stored[1], AnalysisRun)
        and stored[1].model_digest
        for stored in state.values()
    )
    digest = (
        adapter.model_digest()
        if settings.ollama_model and (cache.has_entries() or bound_session)
        else None
    )
    for pid in sorted({r.product_id for r in sample.reviews}):
        records = tuple(r for r in sample.reviews if r.product_id == pid)
        stored = state.get(f"review_run_{pid}")
        identity = cache_key(records, settings.model_dump_json())
        if (
            isinstance(stored, tuple)
            and len(stored) == 2
            and stored[0] == identity
            and isinstance(stored[1], AnalysisRun)
            and (
                not settings.ollama_model
                or stored[1].model_digest is None
                or digest is not None
                and stored[1].model_digest == digest
            )
        ):
            candidates.extend(stored[1].candidates)
        else:
            missing.append(pid)
    if missing and settings.ollama_model:
        # One bounded local metadata lookup; no inference is dispatched during rendering.
        service = ReviewAnalysisService(
            adapter,
            ModelUsageRepository(settings.database_path),
            cache=cache,
        )
        for pid in missing:
            candidates.extend(service.cached(sample, pid, digest=digest).candidates)
    return ReviewScoringEvidence(sample=sample, candidates=tuple(candidates))
