"""Session-only explanation controls and plain-text, claim-level evidence cards."""

from collections.abc import Callable, Mapping, MutableMapping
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
from ui.styling import recommendation_label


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


def render_explanation(
    result: ExplanationResult,
    product_id: str,
    *,
    details: Mapping[str, str] | None = None,
    audit: Mapping[str, str] | None = None,
) -> None:
    product = next(p for p in result.products if p.facts.product_id == product_id)
    details = details or {}
    recommendation_label("Why this recommendation")
    recommendation_label("Fit")
    fit = [c for c in product.claims if c.claim.code == "skin_type_claim"]
    for claim in fit:
        st.text(claim.text)
    if not fit:
        st.text("No sourced skin-type fit claim is displayed.")

    with st.container(key=f"feedback_{product_id}"):
        recommendation_label("Customer feedback")
        if details.get("Source rating"):
            recommendation_label("Source rating")
            st.text(details["Source rating"])
        if details.get("Review coverage"):
            st.text(details["Review coverage"])
        if not details.get("Source rating"):
            for limitation in product.limitations:
                if limitation.startswith("Current compatible rating information unavailable."):
                    st.text(limitation)
        review_claims = [c for c in product.claims if c.claim.kind == "review_observation"]
        no_analysis = any(
            limitation.startswith("Review evidence unavailable;")
            for limitation in product.limitations
        )
        if no_analysis:
            st.text(
                "No analyzed customer feedback. Benefits and drawbacks are unknown; "
                "absence of findings does not mean there are no drawbacks."
            )
        else:
            for label, code in (("Benefit", "review_positive"), ("Drawback", "review_negative")):
                claims = [c for c in review_claims if c.claim.code == code]
                for claim in claims:
                    count = claim.citations[0].supporting_count
                    count_text = str(count) if count is not None else "Unknown"
                    unit = "review" if count == 1 else "reviews"
                    st.text(f"{label} — {claim.claim.value} ({count_text} supporting {unit}).")
                if not claims:
                    st.text(
                        "No supported benefit is displayed."
                        if code == "review_positive"
                        else "Drawback evidence unavailable; absence of findings is not absence "
                        "of drawbacks."
                    )
            if review_claims:
                st.text(
                    "Customer observations describe the analyzed sample, not established effects."
                )
            # The service's sample limitation preserves analyzed/unique/collected counts.
            # The structured form supplies those counts in its combined review field.
            if not details.get("Review coverage"):
                for limitation in product.limitations:
                    if limitation.startswith("Review sample "):
                        st.text(limitation)

    recommendation_label("Ingredient checks")
    if details.get("Ingredient status"):
        st.text(details["Ingredient status"])
    else:
        st.text("Eligible within the supplied ingredient checks.")
    for claim in product.claims:
        if claim.claim.code == "restricted_satisfied":
            st.text(claim.text)
    for limitation in product.limitations:
        if limitation.startswith("Ingredient checks cover"):
            st.text(limitation)

    recommendation_label("Comparative score")
    facts = product.facts
    components = facts.components
    st.text(f"{facts.score:.2f} / 100")
    recommendation_label("Score breakdown")
    st.text(
        f"Comparative fit {components.suitability:.2f} · Review evidence {components.review:.2f} · "
        f"Ingredient evidence {components.ingredient:.2f} · "
        f"Affordability {components.affordability:.2f} (each out of 100)"
    )
    for limitation in product.limitations:
        if limitation.startswith("Comparative scores describe"):
            st.text(limitation)

    # Known repeated missing-evidence messages are represented in their sections above.
    # Preserve unfamiliar future limitations rather than silently dropping them.
    grouped_prefixes = (
        "Ingredient checks cover",
        "Comparative scores describe",
        "Review sample ",
        "Review evidence unavailable;",
        "Customer benefit evidence unavailable;",
        "Drawback evidence unavailable;",
        "Current sourced skin-type suitability",
        "Pack size information unavailable.",
        "Evidence may be incomplete;",
        "Current compatible rating information unavailable.",
    )
    remaining = [item for item in product.limitations if not item.startswith(grouped_prefixes)]
    if remaining:
        st.text("\n".join(dict.fromkeys(remaining)))
    with st.expander("Original evidence"):
        citations = {c.evidence_id: c for claim in product.claims for c in claim.citations}
        citations.update((c.evidence_id, c) for c in product.facts.citations)
        for citation in citations.values():
            supported = [claim.text for claim in product.claims if citation in claim.citations]
            if supported:
                st.text("Supports: " + " ".join(dict.fromkeys(supported)))
            st.text(citation_text(citation))
            safe = safe_https_reference(citation.reference)
            if safe:
                st.link_button(
                    "Open source",
                    safe,
                    key=f"explanation_{product_id}_{citation.evidence_id}",
                )
        if audit:
            recommendation_label("Catalog and calculation details")
            for label, value in audit.items():
                recommendation_label(label)
                st.text(value)
