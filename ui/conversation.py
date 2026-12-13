"""Responsive session-only conversation; render only controller-owned publication."""

from collections.abc import MutableMapping
from typing import cast

import streamlit as st

from schemas.controller import ROLES, ControllerResult
from schemas.ingredient_screening import IngredientRuleSet
from schemas.settings import Settings
from services.conversation_worker import ConversationWorker, WorkerSnapshot
from services.ingredient_rules import RULE_MANIFEST_PATH, RuleManifestStore
from services.intake import QUESTIONS
from ui.explanations import STATUS, render_explanation
from ui.preferences import current_preferences
from ui.search_form import clear_search_state
from ui.styling import recommendation_label
from ui.withheld_products import render_verification_products, render_withheld_products

# Temporarily hidden at the maintainer's request; keep the feature available for repair.
CONVERSATION_UI_ENABLED = False


def new_worker(settings: Settings) -> ConversationWorker:
    return ConversationWorker(settings)


def load_rules() -> IngredientRuleSet:
    outcome = RuleManifestStore().refresh(RULE_MANIFEST_PATH)
    if outcome.rules is None:
        raise ValueError("Reviewed ingredient rules unavailable. Check the rule manifest.")
    return outcome.rules


def cancel_conversation(
    state: MutableMapping[str, object] | MutableMapping[str | int, object],
) -> None:
    worker = state.get("conversation_worker")
    if isinstance(worker, ConversationWorker):
        worker.cancel()


def reset_conversation() -> None:
    worker = st.session_state.get("conversation_worker")
    if isinstance(worker, ConversationWorker):
        worker.reset()
    clear_search_state(cast(MutableMapping[str, object], st.session_state))
    st.session_state.pop("conversation_input", None)
    st.session_state.pop("conversation_error", None)


def _execution(snapshot: WorkerSnapshot) -> None:
    with st.expander("Execution details"):
        st.caption(f"Request version {snapshot.request_version} · {snapshot.status}")
        if snapshot.events:
            st.text(f"Run ID: {snapshot.events[-1].run_id}")
            st.dataframe(
                [
                    {
                        "Role": e.role,
                        "Stage / status": e.stage,
                        "Capability": e.capability,
                        "Elapsed ms": e.elapsed_ms,
                        "Tools": e.counts.tool_calls,
                        "Model calls": e.counts.model_calls,
                        "Reserved output tokens": e.counts.output_tokens,
                        "Fresh products": e.counts.fresh_products,
                        "Redacted error": e.error or "",
                    }
                    for e in snapshot.events
                ],
                hide_index=True,
                alt="Actual controller transitions, elapsed timing and aggregate call counts",
            )
        else:
            st.text("No controller transitions received for this request.")
        st.caption(
            "Output tokens are reserved allowances, not measured usage. "
            "Local API cost ₹0; device cost unmeasured. "
            "Only redacted controller events persist."
        )


def _result(result: ControllerResult) -> None:
    if result.intake is not None:
        intake = result.intake
        if intake.status == "awaiting_input":
            for question in intake.questions:
                st.text(QUESTIONS[question])
            return
        if intake.status != "ready":
            st.warning(STATUS.get(intake.status, "Please rephrase the required fields and retry."))
            return
    if result.status == "failed":
        st.error(
            f"Recommendation failed ({result.error or 'unavailable'}). "
            "Check local model, catalog migration and evidence, then submit again."
        )
        return
    ranking = result.ranking
    if ranking is None:
        return
    st.caption(f"Assessed at {ranking.assessed_at.isoformat()} · {ranking.policy.version}")
    st.caption(
        "Local catalog evidence; dates and limitations appear with each citation. "
        "Source availability and freshness are not renewed by model analysis. "
        "Comparative scores are uncalibrated; they do not measure safety or effectiveness."
    )
    coverage = result.coverage
    st.text(
        f"Review coverage: {coverage.analyzed} analyzed / {coverage.eligible} eligible products; "
        f"{coverage.unanalyzed} unanalyzed; {coverage.cached_products} from valid cache; "
        f"{coverage.fresh_products} fresh (limit {coverage.fresh_limit}). "
        f"Reviews: {coverage.analyzed_reviews} analyzed, "
        f"{coverage.unprocessed_reviews} unprocessed. Missing analysis uses R=0."
    )
    if result.status == "partial":
        st.warning(
            "Partial result: review or explanation evidence is incomplete. "
            "Only validated recommendations are shown."
            + (f" Execution stopped: {result.error}." if result.error else "")
        )
    if not ranking.shortlist:
        st.info(
            "No eligible products. Correct your requirements to try again; "
            "constraints stay in force."
        )
    elif len(ranking.shortlist) < 5:
        st.info(f"Only {len(ranking.shortlist)} eligible products; constraints were kept.")
    for index, score in enumerate(ranking.shortlist, 1):
        with st.container(border=True):
            recommendation_label(f"Recommendation {index}")
            product = (
                next(
                    (
                        p
                        for p in result.explanation.products
                        if p.facts.product_id == score.product_id
                    ),
                    None,
                )
                if result.explanation
                else None
            )
            if product:
                facts = product.facts
                st.text(f"{facts.brand} · {facts.name} · {facts.variant}")
                st.text(
                    f"₹{facts.price_paise / 100:.2f} · {facts.pack_size or 'Pack size unknown'}"
                )
            if result.explanation is not None and product is not None:
                render_explanation(result.explanation, score.product_id)
            else:
                recommendation_label("Comparative score")
                st.text(f"{score.total:.2f} / 100")
                recommendation_label("Score breakdown")
                st.text(
                    f"Comparative fit {score.suitability:.2f} · "
                    f"Review evidence {score.review:.2f} · "
                    f"Ingredient evidence {score.ingredient:.2f} · "
                    f"Affordability {score.affordability:.2f}"
                )
                st.info("Explanation unavailable after execution stopped. Validated scores only.")
    render_withheld_products(result.withheld_products)
    render_verification_products(result.verification_products)


@st.fragment(run_every=0.5)
def render_conversation(settings: Settings) -> None:
    st.subheader("Recommendation conversation")
    st.caption(
        "Visible defaults: India / INR. Requests, exclusions and corrections stay only in this "
        "browser session. Reset clears them. Optional preferences may be skipped."
    )
    defaults = current_preferences(settings)
    if defaults is not None:
        st.caption(
            f"Saved defaults from this device: {defaults.preferred_purchase_country} / "
            f"{defaults.preferred_currency} / {defaults.preferred_product_finish}. "
            "An explicit current finish overrides this default; only a separate reviewed save "
            "changes memory."
        )
    worker = st.session_state.get("conversation_worker")
    if not isinstance(worker, ConversationWorker):
        worker = new_worker(settings)
        st.session_state["conversation_worker"] = worker
    elif worker.settings != settings:
        worker.configure(settings)
        st.info("Configuration changed. The conversation was reset; submit a new request.")
    actions = st.container(horizontal=True)
    if settings.ollama_model is None:
        st.info(STATUS["unconfigured"])
    turn = st.chat_input(
        "Describe your need or correct your requirements", key="conversation_input", max_chars=2048
    )
    if turn:
        try:
            worker.submit(
                turn,
                load_rules(),
                default_finish=defaults.preferred_product_finish if defaults else None,
            )
            st.session_state.pop("conversation_error", None)
        except ValueError:
            worker.cancel()
            st.session_state["conversation_error"] = (
                "Request not started. Use 1–2,048 UTF-8 bytes and check the reviewed rule manifest."
            )
    with actions:
        if st.button(
            "Cancel recommendation",
            key="cancel_conversation",
            disabled=worker.snapshot().status not in {"running", "queued"},
        ):
            worker.cancel()
        st.button("Reset conversation", key="reset_conversation", on_click=reset_conversation)
    if error := st.session_state.get("conversation_error"):
        st.error(error)
    for text in worker.turns:
        with st.chat_message("user"):
            st.text(text)
    snapshot = worker.snapshot()
    preferences = worker.session.draft.preferences
    if preferences is not None and preferences.finish is not None:
        st.text(f"Current request finish: {preferences.finish} (session only).")
    if snapshot.status == "idle":
        return
    if snapshot.status in {"running", "queued"}:
        label = (
            "Waiting for the cancelled call to stop; latest correction is queued."
            if snapshot.status == "queued"
            else "Running: "
            + (snapshot.events[-1].role if snapshot.events else "starting controller")
        )
        st.info(label)
    elif snapshot.status == "cancelled":
        st.info("Cancelled. No further calls will start; late results are discarded.")
    elif snapshot.error:
        st.error("Execution unavailable. Check local services and submit again.")
    else:
        st.caption(f"Controller outcome: {snapshot.status}")
    completed = sum(
        e.stage in {"validated", "partial", "empty", "unavailable"} for e in snapshot.events
    )
    st.progress(min(completed, len(ROLES)) / len(ROLES), text="Controller stages finished")
    _execution(snapshot)
    if snapshot.result is not None:
        with st.chat_message("assistant"):
            _result(snapshot.result)
