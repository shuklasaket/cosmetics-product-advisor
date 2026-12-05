"""Read-only local reports. Full consumer results remain in their original session."""

import streamlit as st

from repositories.controller_events import ControllerEventRepository
from repositories.model_usage import ModelUsageRepository, UsageStorageError
from schemas.settings import Settings
from services.conversation_worker import ConversationWorker
from services.usage_reporting import POLICY, build_run_report


def render_usage(settings: Settings) -> None:
    st.subheader("Usage and run reports")
    for line in POLICY[:3]:
        st.caption(line)
    worker = st.session_state.get("conversation_worker")
    snapshot = worker.snapshot() if isinstance(worker, ConversationWorker) else None
    current = snapshot.result if snapshot else None
    try:
        repository = ModelUsageRepository(settings.database_path)
        runs = repository.recent_runs()
        if current and current.run_id not in runs:
            runs = (current.run_id, *runs)
        if not runs:
            st.info(
                "No recorded runs. Complete a conversation or explicitly analyze "
                "public reviews first."
            )
            return
        identity = st.selectbox("Recorded run", runs, key="usage_run")
        result = current if current and current.run_id == identity else None
        report = build_run_report(
            identity,
            repository.read(identity),
            result=result,
            events=ControllerEventRepository(settings.database_path).read(identity),
        )
    except (UsageStorageError, ValueError):
        st.warning(
            "Usage history unavailable. Check database migration/recovery and retry. "
            "No zero-usage report has been substituted."
        )
        return
    totals = report.totals
    st.text(f"Run ID: {report.run_id} · terminal outcome: {report.terminal_outcome}")
    if not totals.complete:
        st.warning(
            "Partial usage: missing measurements or unresolved reservations. "
            "Known subtotals are shown separately."
        )
    with st.container(horizontal=True):
        st.metric("Dispatched model calls", totals.model_calls)
        st.metric(
            "Input tokens", totals.input_tokens if totals.input_tokens is not None else "Unknown"
        )
        st.metric(
            "Output tokens", totals.output_tokens if totals.output_tokens is not None else "Unknown"
        )
        st.metric("Local API cost (USD)", "$0")
    st.text(
        f"Known token subtotals: {totals.known_input_tokens} input / "
        f"{totals.known_output_tokens} output. Model-attempt duration: {totals.duration_ms} ms. "
        f"Pending reservations: {totals.pending_attempts}; denied: {totals.denied_attempts}."
    )
    st.text(
        "Cached products: "
        + (
            str(report.cached_products)
            if report.cached_products is not None
            else "unknown for this historical record"
        )
    )
    if report.counts:
        st.text(
            f"Controller: {report.counts.tool_calls} tools / {report.counts.model_calls} model "
            f"reservations / {report.counts.output_tokens} reserved output tokens."
        )
    if report.groups:
        st.dataframe(
            [
                {
                    "Role": g.role,
                    "Activity": g.activity,
                    "Model": g.model,
                    "Cache": g.cache_status,
                    "Cached products": g.cached_products,
                    "Calls": g.totals.model_calls,
                    "Input tokens": g.totals.input_tokens,
                    "Output tokens": g.totals.output_tokens,
                    "Complete": g.totals.complete,
                    "Duration ms": g.totals.duration_ms,
                }
                for g in report.groups
            ],
            hide_index=True,
            alt="Actual usage grouped by role, activity, model and cache status",
        )
    with st.expander("Attempts, versions and validation"):
        if report.attempts:
            st.dataframe(
                [a.model_dump() for a in report.attempts],
                hide_index=True,
                alt="Redacted model attempts with versions, validation and token provenance",
            )
        if report.transitions:
            st.dataframe(
                [e.model_dump(mode="json") for e in report.transitions],
                hide_index=True,
                alt="Actual controller transitions and redacted errors",
            )
        for limitation in report.limitations[3:]:
            st.caption(limitation)
    st.caption(
        "Download contains allowlisted identifiers and aggregate outcomes only. "
        "Selected IDs and evidence versions are available for the current session result; "
        "historical private request/result state is not reconstructed."
    )
    st.download_button(
        "Download redacted JSON report",
        report.model_dump_json(indent=2),
        file_name="advisor-run-report.json",
        mime="application/json",
        key="download_usage",
        on_click="ignore",
    )
