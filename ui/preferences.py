"""Reviewed local-profile controls outside all model and role capabilities."""

import streamlit as st

from repositories.preferences import PreferenceRepository
from schemas.preferences import PRODUCT_FINISHES, SavedPreferences
from schemas.settings import Settings
from services.preferences import PreferenceMemory


def session_memory(settings: Settings) -> PreferenceMemory:
    memory = st.session_state.get("preference_memory")
    if not isinstance(memory, PreferenceMemory) or st.session_state.get("memory_path") != str(
        settings.database_path
    ):
        if isinstance(memory, PreferenceMemory):
            memory.clear_session()
        memory = PreferenceMemory(PreferenceRepository(settings.database_path))
        saved = memory.get_preferences().preferences
        if saved is not None:
            memory.set_enabled(True)
        st.session_state["preference_memory"] = memory
        st.session_state["memory_path"] = str(settings.database_path)
        st.session_state["remember_preferences"] = saved is not None
        st.session_state["memory_currency"] = "INR"
        st.session_state["memory_country"] = "India"
        st.session_state["memory_finish"] = (
            saved.preferred_product_finish if saved is not None else "matte"
        )
        st.session_state.pop("memory_notice", None)
    return memory


def current_preferences(settings: Settings) -> SavedPreferences | None:
    memory = session_memory(settings)
    return memory.get_preferences().preferences if memory.enabled else None


def _payload() -> dict[str, object]:
    return {
        "preferred_currency": st.session_state.get("memory_currency"),
        "preferred_purchase_country": st.session_state.get("memory_country"),
        "preferred_product_finish": st.session_state.get("memory_finish"),
    }


def _review(memory: PreferenceMemory) -> None:
    st.session_state["memory_notice"] = memory.review_preferences(_payload()).message


def _save(memory: PreferenceMemory) -> None:
    memory.review_preferences(_payload())
    action = memory.record_user_save()
    outcome = memory.save_preferences(_payload(), action=action)
    st.session_state["memory_notice"] = outcome.message


def _toggle(memory: PreferenceMemory) -> None:
    outcome = memory.set_enabled(st.session_state["remember_preferences"])
    st.session_state["memory_notice"] = outcome.message
    if not memory.enabled:
        st.session_state["memory_finish"] = "matte"


def _delete(memory: PreferenceMemory) -> None:
    outcome = memory.delete_preferences()
    st.session_state["remember_preferences"] = False
    st.session_state["memory_finish"] = "matte"
    st.session_state["memory_notice"] = outcome.message


def clear_current_session() -> None:
    # Local import keeps the reset path independent of rendering/import order.
    from ui.conversation import reset_conversation

    reset_conversation()
    memory = st.session_state.get("preference_memory")
    if isinstance(memory, PreferenceMemory):
        memory.clear_session()
    st.session_state.pop("memory_notice", None)


def render_preferences(settings: Settings) -> SavedPreferences | None:
    memory = session_memory(settings)
    stored = memory.get_preferences()
    with st.sidebar:
        st.subheader("Preferences on this device")
        st.text(
            "One shared local profile on this installation. Local SQLite stores only currency "
            "(INR), purchase country (India) and preferred finish (matte, natural or dewy). "
            "Budget, exclusions, medical details and conversation are never saved."
        )
        st.toggle(
            "Remember preferences on this device",
            key="remember_preferences",
            on_change=_toggle,
            args=(memory,),
        )
        st.text(stored.message)
        if stored.preferences is not None:
            saved = stored.preferences
            st.text(
                f"Currently saved: {saved.preferred_currency} / "
                f"{saved.preferred_purchase_country} / {saved.preferred_product_finish}"
            )
        if memory.enabled:
            st.text("Review these three values, then choose Save reviewed preferences.")
            st.selectbox("Saved currency", ["INR"], key="memory_currency", disabled=True)
            st.selectbox("Saved purchase country", ["India"], key="memory_country", disabled=True)
            st.selectbox(
                "Saved product finish",
                PRODUCT_FINISHES,
                key="memory_finish",
                on_change=_review,
                args=(memory,),
            )
            st.button(
                "Save reviewed preferences", key="save_preferences", on_click=_save, args=(memory,)
            )
        if notice := st.session_state.get("memory_notice"):
            st.text(f"Last preference action: {notice}")
        st.button(
            "Delete saved preferences", key="delete_preferences", on_click=_delete, args=(memory,)
        )
        st.button(
            "Clear current session", key="clear_current_session", on_click=clear_current_session
        )
        st.text(
            "Clear current session cancels active work and removes private inputs and results. "
            "Saved preferences remain until you delete them or turn memory off."
        )
    return stored.preferences if memory.enabled else None
