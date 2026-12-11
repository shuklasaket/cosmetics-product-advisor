"""Raw sourced reviews remain readable independently of local model availability."""

import streamlit as st

from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.common import SkinType
from schemas.settings import Settings
from services.review_analysis import AnalysisRun, OllamaAdapter, ReviewAnalysisService
from services.review_summary import summarize_reviews
from services.review_validation import cache_key


def render_reviews(product_id: str, settings: Settings, skin_type: SkinType | None = None) -> None:
    st.markdown("### Customer review evidence")
    try:
        sample = ReviewRepository(settings.database_path).read()
    except ReviewStorageError:
        st.info("Review sample unavailable. Import a permitted sample or check database recovery.")
        return
    records = tuple(r for r in sample.reviews if r.product_id == product_id) if sample else ()
    if not records or sample is None:
        st.info("No permitted review evidence is available for this product.")
        return
    st.caption(f"Collected on {sample.collection_date.isoformat()}; {len(records)} stored reviews.")
    with st.expander("Read sourced reviews"):
        for review in records:
            st.caption(f"Review {review.review_id} · {review.review_date.isoformat()}")
            st.text(review.text)
            st.caption("Source reference")
            st.text(review.source_reference)
            st.caption("Rating")
            st.text(
                f"{review.rating.score} / {review.rating.scale_max}"
                if review.rating is not None
                else "Unknown"
            )
    adapter = OllamaAdapter(settings)
    if settings.ollama_model is None:
        st.info("Local analysis unavailable: configure the documented Ollama model to enable it.")
    if st.button("Check local analysis", key=f"review_health_{product_id}"):
        if adapter.health() == "available":
            st.success("Configured local model is available.")
        else:
            st.info("Local analysis unavailable. Check Ollama and the configured installed model.")
    allow_repair = st.checkbox(
        "Allow one repair if extraction is invalid", key=f"review_repair_{product_id}"
    )
    identity = cache_key(records, settings.model_dump_json())
    state_key = f"review_run_{product_id}"
    stored = st.session_state.get(state_key)
    run = (
        stored[1]
        if (
            isinstance(stored, tuple)
            and len(stored) == 2
            and stored[0] == identity
            and isinstance(stored[1], AnalysisRun)
        )
        else None
    )
    cache = ReviewCacheRepository(settings.database_path)
    if (
        run is not None
        and settings.ollama_model
        and run.model_digest is not None
        and adapter.model_digest() != run.model_digest
    ):
        run = None
    if run is None and settings.ollama_model and cache.has_entries():
        cached = ReviewAnalysisService(
            adapter,
            ModelUsageRepository(settings.database_path),
            cache=ReviewCacheRepository(settings.database_path),
        ).cached(sample, product_id, digest=adapter.model_digest())
        if cached.candidates:
            run = cached
    if st.button(
        "Analyze customer reviews",
        key=f"review_analyze_{product_id}",
        disabled=settings.ollama_model is None,
    ):
        with st.spinner("Analyzing review evidence locally…"):
            run = ReviewAnalysisService(
                adapter,
                ModelUsageRepository(settings.database_path),
                cache=ReviewCacheRepository(settings.database_path),
            ).analyze(sample, product_id, authorize_repair=allow_repair)
        st.session_state[state_key] = (identity, run)
        st.rerun()
    try:
        summary = summarize_reviews(sample, product_id, run, skin_type)
    except ValueError:
        st.session_state.pop(state_key, None)
        st.info("Local analysis unavailable. Evidence changed or findings failed validation.")
        return
    source_total = (
        summary.source_total_count if summary.source_total_count is not None else "Unknown"
    )
    st.caption(
        f"Source total: {source_total}; "
        f"collected: {summary.collected_count}; unique: {summary.unique_count}; "
        f"analyzed: {summary.analyzed_count}; failed: {summary.failed_count}; "
        f"unprocessed: {summary.unprocessed_count}."
    )
    st.caption(
        "Source totals may cover reviews outside this collected sample. "
        "Missing ratings remain unknown."
    )
    if not summary.analyzed_count:
        st.info(
            "Local analysis unavailable. No validated analysis is available; "
            "sourced reviews remain readable above."
        )
        return
    st.markdown("#### Review summary")
    st.text(f"Confidence: {summary.confidence}")
    st.caption(
        "Coverage heuristic, not a probability: low <10, medium 10–29, "
        "high ≥30 unique analyzed reviews. "
        "Repetitive sampling downgrades one band; this does not detect fake reviews."
    )
    if summary.repetitive:
        st.info("Repetitive sample: confidence downgraded where possible.")
    if summary.failed_count or summary.unprocessed_count:
        st.info("Partial coverage: failed or unprocessed evidence is excluded from findings.")
    st.text(
        "Sentiment: " + "; ".join(f"{label}: {count}" for label, count in summary.sentiment_counts)
    )
    st.caption("Only supported vocabulary is extracted; other language may remain unknown.")
    by_id = {r.review_id: r for r in records}
    for aspect in summary.aspects:
        with st.container(border=True):
            label = "Recurring" if aspect.recurring else "Single observation"
            st.text(
                f"{label} · {aspect.polarity}: {aspect.aspect} "
                f"({len(aspect.review_ids)} unique reviews)"
            )
            for review_id in aspect.review_ids:
                _source_link(review_id, by_id[review_id].source_reference)
    if not summary.aspects:
        st.info("No supported aspects established from the analyzed evidence.")
    st.markdown("#### Explicit skin-type feedback")
    if skin_type is None or not summary.relevant_review_ids:
        st.text("Skin-type relevance: not established.")
    else:
        st.text(
            f"Explicit {skin_type} evidence: {len(summary.relevant_review_ids)} analyzed reviews."
        )
        for review_id in summary.relevant_review_ids:
            finding = next(
                f
                for c in (run.candidates if run is not None else ())
                for f in c.findings
                if f.review_id == review_id
            )
            st.text(
                "; ".join((*finding.positive_aspects, *finding.negative_aspects))
                or "No supported aspect established."
            )
            _source_link(review_id, by_id[review_id].source_reference)
    if run is not None:
        st.caption(
            f"Model calls: {len(run.attempts)}; cache hits: {run.cache_hit_count}; "
            f"sampled out: {run.plan.sampled_out_count}; oversized: {run.plan.oversized_count}; "
            f"truncated: {run.truncated_count}. Local API cost: $0; device cost unmeasured. "
            "Missing token counts remain unknown."
        )


def _source_link(review_id: str, reference: str) -> None:
    # URLs are validated HTTPS references; opaque local references remain plain text.
    if reference.startswith("https://"):
        st.link_button(f"Review {review_id} source", reference)
    else:
        st.text(f"Review {review_id} source: {reference}")
