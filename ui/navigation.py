"""Session navigation with a separate header-level usage control."""

import streamlit as st

from ui.search_form import SEARCH_WIDGET_DEFAULTS


def select_mode(mode: str) -> None:
    st.session_state["input_mode"] = mode


def render_navigation(*, conversation_enabled: bool) -> str:
    modes = {"Form", "Usage"}
    if conversation_enabled:
        modes.add("Conversation")
    if st.session_state.get("input_mode") not in modes:
        select_mode("Form")
    mode: str = st.session_state["input_mode"]

    # Streamlit has no native slot beside Deploy. Position only our keyed container;
    # retain native button semantics, focus handling and theme colors.
    st.html("""
        <style>
        .st-key-usage_navigation {
            position: fixed;
            top: 0.5rem;
            right: 8rem;
            width: max-content;
            z-index: 999999;
        }
        @media (max-width: 640px) {
            .st-key-usage_navigation { right: 6.5rem; }
        }
        </style>
    """)
    with st.container(key="usage_navigation", width="content"):
        st.button(
            "Usage",
            key="show_usage",
            type="primary" if mode == "Usage" else "secondary",
            on_click=select_mode,
            args=("Usage",),
        )
    with st.container(horizontal=True, key="input_navigation"):
        st.button(
            "Form",
            key="show_form",
            type="primary" if mode == "Form" else "secondary",
            on_click=select_mode,
            args=("Form",),
        )
        st.button(
            "Conversation",
            key="show_conversation",
            type="primary" if mode == "Conversation" else "secondary",
            disabled=not conversation_enabled,
            help=None if conversation_enabled else "Temporarily unavailable",
            on_click=select_mode,
            args=("Conversation",),
        )
    if mode != "Form":
        # Keep session-only draft fields when Streamlit cleans up unrendered widgets.
        for key in SEARCH_WIDGET_DEFAULTS:
            if key in st.session_state:
                st.session_state[key] = st.session_state[key]
    return mode
