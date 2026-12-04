"""Session-only explanation controls and plain-text, claim-level evidence cards."""

from collections.abc import Callable, MutableMapping
from hashlib import sha256
from threading import Event

import streamlit as st

from repositories.model_usage import ModelUsageRepository
from schemas.explanation_generation import ExplanationRun
from schemas.explanations import ExplanationCitation, ExplanationManifest, ExplanationResult
from schemas.settings import Settings
from services.explanation_generation import ExplanationGenerationService
from services.explanations import explain
from services.review_analysis import OllamaAdapter
from ui.catalog_results import safe_https_reference


def cancel_explanation_work(
    state: MutableMapping[str, object] | MutableMapping[str | int, object],
) -> None:
    pending = state.pop("explanation_pending", None)
    if isinstance(pending, Event):
        pending.set()


def clear_explanations(
    state: MutableMapping[str, object] | MutableMapping[str | int, object],
) -> None:
    cancel_explanation_work(state)
    state.pop("explanation_snapshot", None)


def snapshot_identity(*parts: str) -> str:
    # Private inputs may participate only in this session-local invalidation key.
    return sha256("\0".join(parts).encode()).hexdigest()


STATUS = {
    "unconfigured": "Choose an installed local model in ADVISOR_OLLAMA_MODEL to enable AI.",
    "input_limit": "The evidence exceeds the configured local context limit.",
    "budget": "The generation allowance is exhausted.",
    "invalid_output": "The model did not return supported explanation choices.",
    "timeout": "The local model timed out.",
    "unavailable": "The local model is unavailable.",
    "cancelled": "This request was cancelled.",
    "deadline": "The generation deadline was reached.",
    "accounting_unavailable": "Usage accounting is unavailable; check database recovery.",
}


def explanation_controls(
    manifest: ExplanationManifest,
    identity: str,
    settings: Settings,
    *,
    still_current: Callable[[], bool],
) -> ExplanationResult:
    stored = st.session_state.get("explanation_snapshot")
    if not (isinstance(stored, tuple) and len(stored) == 2 and stored[0] == identity):
        clear_explanations(st.session_state)
        stored = None
    if not manifest.products:
        return explain(manifest)
    st.caption("Explanations use the selected evidence. AI cannot change your recommendations.")
    clicked = st.button("Generate AI explanations", key="generate_explanations")
    if clicked:
        signal = Event()
        st.session_state["explanation_pending"] = signal
        with st.spinner("Checking local AI explanation choices…"):
            generated = ExplanationGenerationService(
                OllamaAdapter(settings), ModelUsageRepository(settings.database_path)
            ).generate(manifest, authorize_repair=True, cancelled=signal.is_set)
        if signal.is_set() or not still_current():
            clear_explanations(st.session_state)
            st.rerun()
        st.session_state.pop("explanation_pending", None)
        stored = (identity, generated)
        st.session_state["explanation_snapshot"] = stored
    run = stored[1] if isinstance(stored, tuple) else None
    if isinstance(run, ExplanationRun):
        if run.status == "validated":
            st.info("AI explanation validated against the selected evidence.")
        else:
            st.info(
                "AI explanation unavailable. Showing factual explanations. " + STATUS[run.status]
            )
        if run.attempts:
            st.caption(
                f"Local generation: {len(run.attempts)} call(s); "
                f"{sum(a.duration_ms for a in run.attempts)} ms. "
                "Local API cost: $0; device cost unmeasured."
            )
        return run.result
    st.info("AI explanation unavailable until requested. Showing factual explanations.")
    return explain(manifest)


def citation_text(citation: ExplanationCitation) -> str:
    fields = [
        f"{citation.kind} / {citation.origin}",
        f"Original evidence: {citation.original_id}",
        f"Date: {citation.dated_on.isoformat()}",
        f"Version: {citation.version}",
        f"Reference: {citation.reference}",
    ]
    if citation.section is not None:
        fields.append(f"Rule section: {citation.section}")
    if citation.sample_id is not None:
        source_total = citation.source_total_count
        fields.append(
            f"Sample: {citation.sample_id}; source total: "
            f"{source_total if source_total is not None else 'Unknown'}; "
            f"collected: {citation.collected_count}; analyzed: {citation.analyzed_count}; "
            f"supporting: {citation.supporting_count}; reviews: {', '.join(citation.review_ids)}"
        )
    return "\n".join(fields)


def render_explanation(result: ExplanationResult, product_id: str) -> None:
    product = next(p for p in result.products if p.facts.product_id == product_id)
    st.caption("Why this recommendation")
    groups = (
        ("Reasons for fit", ("skin_type_claim",)),
        ("Supported benefits", ("review_positive",)),
        ("Observed drawbacks", ("review_negative",)),
        ("Ingredient considerations", ("screening_status", "restricted_satisfied")),
        ("Comparative score context", ("comparative_score",)),
    )
    for title, codes in groups:
        st.caption(title)
        claims = [c for c in product.claims if c.claim.code in codes]
        for claim in claims:
            st.text(claim.text)
        if not claims:
            st.text("No validated claim displayed for this section.")
    st.caption("Missing information and limitations")
    for limitation in product.limitations:
        st.text(limitation)
    with st.expander("Original evidence"):
        for index, claim in enumerate(product.claims):
            st.text(claim.text)
            for citation in claim.citations:
                st.text(citation_text(citation))
                safe = safe_https_reference(citation.reference)
                if safe:
                    st.link_button(
                        "Open claim evidence",
                        safe,
                        key=f"explanation_{product_id}_{index}_{citation.evidence_id}",
                    )
        st.caption("Product identity and price evidence")
        for citation in product.facts.citations:
            st.text(citation_text(citation))
            safe = safe_https_reference(citation.reference)
            if safe:
                st.link_button(
                    "Open fact evidence",
                    safe,
                    key=f"explanation_fact_{product_id}_{citation.evidence_id}",
                )
