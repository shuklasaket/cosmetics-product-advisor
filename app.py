"""Local Streamlit entry point for the cosmetic product advisor."""

import streamlit as st
from pydantic import ValidationError

from repositories.catalog import CatalogRepository
from schemas.settings import Settings
from services.catalog_search import CatalogSearchService
from ui.catalog_results import execute_search, render_catalog_results
from ui.conversation import CONVERSATION_UI_ENABLED, cancel_conversation, render_conversation
from ui.explanations import clear_explanations
from ui.navigation import render_navigation
from ui.preferences import render_preferences
from ui.ranking import render_ranking
from ui.refresh_status import render_operator_status, session_refresh_service
from ui.review_coverage import render_coverage_audit
from ui.search_form import render_search_form
from ui.styling import render_styles
from ui.usage_reporting import render_usage


def main() -> None:
    st.set_page_config(page_title="AI Cosmetic Product Advisor", page_icon="🧴")
    render_styles()
    st.title("AI Cosmetic Product Advisor")
    st.caption("Private, local catalog search")

    try:
        settings = Settings()
    except ValidationError:
        cancel_conversation(st.session_state)
        clear_explanations(st.session_state)
        st.error(
            "Configuration is invalid. Check the documented ADVISOR_ settings in .env.example. "
            "Configuration values have been omitted from this message."
        )
        st.stop()

    preferences = render_preferences(settings)
    mode = render_navigation(conversation_enabled=CONVERSATION_UI_ENABLED)
    if mode == "Usage":
        render_usage(settings)
        return
    if mode == "Conversation":
        with st.container():
            render_conversation(settings)
        return
    cancel_conversation(st.session_state)
    service = CatalogSearchService(CatalogRepository(settings.database_path))
    request = render_search_form(preferences)
    if request is not None:
        execute_search(service, request)
    refresh_service = session_refresh_service(settings.database_path)
    render_operator_status(refresh_service)
    render_coverage_audit(settings)
    render_ranking(settings)
    render_catalog_results(service, refresh_service)

    with st.expander("Development status"):
        st.write("Configuration validated. Source requests run only on explicit manual refresh.")
        st.write(f"Catalog directory: {settings.data_dir}")
        st.write("Hosted inference: disabled")
        st.write(
            "Catalog search and evidence detail display are enabled when valid data is loaded."
        )


if __name__ == "__main__":
    main()
