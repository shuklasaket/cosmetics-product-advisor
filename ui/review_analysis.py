"""Raw sourced reviews remain readable independently of local model availability."""

import streamlit as st

from repositories.model_usage import ModelUsageRepository
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.settings import Settings
from services.review_analysis import OllamaAdapter, ReviewAnalysisService


def render_reviews(product_id: str, settings: Settings) -> None:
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
        return
    if st.button("Check local analysis", key=f"review_health_{product_id}"):
        if adapter.health() == "available":
            st.success("Configured local model is available.")
        else:
            st.info("Local analysis unavailable. Check Ollama and the configured installed model.")
    if st.button("Run local review extraction", key=f"review_analyze_{product_id}"):
        with st.spinner("Extracting review evidence locally…"):
            run = ReviewAnalysisService(
                adapter, ModelUsageRepository(settings.database_path)
            ).analyze(sample, product_id)
        if run.status in {"candidates", "partial"}:
            st.info(
                "Local extraction returned candidate findings. Evidence validation is required "
                "before findings can be displayed."
            )
        else:
            st.info("Local analysis unavailable. Sourced reviews remain readable above.")
        st.caption(
            f"Unique: {run.plan.unique_count}; submitted: {run.submitted_count}; "
            f"candidate reviews: {run.candidate_count}; failed: {run.failed_count}; "
            f"unprocessed: {run.unprocessed_count}."
        )
        st.caption(
            f"Sampled out: {run.plan.sampled_out_count}; oversized: {run.plan.oversized_count}; "
            f"truncated: {run.truncated_count}; model calls: {len(run.attempts)}. "
            "Unprocessed includes sampling, context, call-budget, and unavailable-model exclusions."
        )
        st.caption(
            "Local API cost: $0. Device cost is unmeasured. Unknown token counts stay unknown."
        )
