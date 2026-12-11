"""Validated, session-only search form for US-017."""

from collections.abc import MutableMapping
from typing import Final

import streamlit as st
from pydantic import ValidationError

from schemas.preferences import SavedPreferences
from schemas.requirements import Preferences, UserRequirements
from ui.explanations import clear_explanations

CATEGORY_LABELS: Final = {"Sunscreen": "sunscreen", "Moisturiser": "moisturiser"}
SKIN_TYPE_LABELS: Final = {
    "Oily": "oily",
    "Dry": "dry",
    "Combination": "combination",
    "Normal": "normal",
    "Sensitive": "sensitive",
}
SEARCH_WIDGET_DEFAULTS: Final = {
    "search_category": "Sunscreen",
    "search_skin_type": "Oily",
    "search_country": "India",
    "search_currency": "INR",
    "search_budget": "",
    "search_exclusions": "",
    "search_texture": "",
    "search_finish": "",
    "search_has_reviews": False,
    "search_minimum_reviews": 5,
    "search_review_basis": "Collected reviews",
}
SEARCH_TRANSIENT_KEYS: Final = (
    "active_search_request",
    "active_search_result",
    "catalog_search_error",
    "selected_product_id",
    "search_validation_messages",
    "search_dispatch_count",
)


def clear_search_state(state: MutableMapping[str, object]) -> None:
    """Remove only state owned by the search form."""
    clear_explanations(state)
    state.update(SEARCH_WIDGET_DEFAULTS)
    for key in SEARCH_TRANSIENT_KEYS:
        state.pop(key, None)
    for key in tuple(state):
        if key.startswith("review_run_"):
            state.pop(key, None)
    for key in ("screening_avoid_list", "ingredient_rule_manifest_store"):
        state.pop(key, None)


def _optional_text(value: str) -> str | None:
    stripped = value.strip()
    return stripped or None


def build_search_request(
    *,
    category_label: str,
    skin_type_label: str,
    budget: str,
    exclusions: str,
    texture: str,
    finish: str,
    has_reviews: bool = False,
    minimum_reviews: int = 5,
    review_basis: str = "collected",
) -> UserRequirements:
    """Validate widget values at the UI-to-domain boundary."""
    texture_value = _optional_text(texture)
    finish_value = _optional_text(finish)
    preferences = None
    if texture_value is not None or finish_value is not None:
        preferences = Preferences(texture=texture_value, finish=finish_value)

    return UserRequirements.model_validate(
        {
            "category": CATEGORY_LABELS.get(category_label, category_label),
            "skin_type": SKIN_TYPE_LABELS.get(skin_type_label, skin_type_label),
            "country": "India",
            "currency": "INR",
            "budget_inr": budget,
            "exclusions": tuple(line.strip() for line in exclusions.splitlines() if line.strip()),
            "preferences": preferences,
            "review_filter": {"minimum": minimum_reviews, "basis": review_basis}
            if has_reviews
            else None,
        }
    )


def _accept_validated_request(request: UserRequirements) -> None:
    """Controlled handoff point for the result UI introduced by US-018."""
    st.session_state["active_search_request"] = request
    st.session_state.pop("active_search_result", None)
    st.session_state["search_dispatch_count"] = st.session_state.get("search_dispatch_count", 0) + 1


def render_search_form(defaults: SavedPreferences | None = None) -> UserRequirements | None:
    """Render the inputs and return a newly validated request for one dispatch."""
    st.subheader("Find products")
    st.caption(
        "Ingredient exclusions and preferences stay only in this browser session. "
        "Find products applies hard ingredient checks before ranking. "
        "The separate discovery list remains available for inspecting evidence."
    )
    if defaults is not None:
        st.session_state.setdefault("search_finish", defaults.preferred_product_finish)
        st.caption(
            f"Saved defaults from this device: {defaults.preferred_purchase_country} / "
            f"{defaults.preferred_currency} / {defaults.preferred_product_finish}. "
            "Your current finish can override the saved default; only a separate reviewed save "
            "changes memory."
        )

    with st.form("catalog_search"):
        category_label = st.segmented_control(
            "Category",
            list(CATEGORY_LABELS),
            default="Sunscreen",
            key="search_category",
        )
        skin_type_label = st.selectbox(
            "Skin type",
            list(SKIN_TYPE_LABELS),
            key="search_skin_type",
        )
        market, money = st.columns(2)
        with market:
            st.text_input("Country", value="India", disabled=True, key="search_country")
        with money:
            st.text_input("Currency", value="INR", disabled=True, key="search_currency")
        budget = st.text_input(
            "Maximum budget (INR)",
            placeholder="For example, 800.00",
            key="search_budget",
        )
        exclusions = st.text_area(
            "Ingredient exclusions (optional)",
            placeholder="Enter one ingredient per line",
            key="search_exclusions",
        )
        texture = st.text_input(
            "Preferred texture (optional)",
            placeholder="For example, gel",
            key="search_texture",
        )
        finish = st.text_input(
            "Preferred finish (optional)",
            placeholder="For example, matte",
            key="search_finish",
        )
        has_reviews = st.checkbox(
            "Has customer reviews",
            key="search_has_reviews",
            help="Require real imported reviews for the exact product variant.",
        )
        minimum_reviews = st.number_input(
            "Minimum unique customer reviews",
            min_value=1,
            max_value=60,
            value=5,
            step=1,
            key="search_minimum_reviews",
        )
        review_basis_label = st.selectbox(
            "Review coverage to require",
            ["Collected reviews", "Analyzed reviews"],
            key="search_review_basis",
        )
        submitted = st.form_submit_button("Find products", icon=":material/search:")

    st.button(
        "Clear",
        key="clear_search",
        icon=":material/clear_all:",
        on_click=clear_search_state,
        args=(st.session_state,),
    )

    validated_request = None
    if submitted:
        clear_explanations(st.session_state)
        st.session_state.pop("active_search_request", None)
        st.session_state.pop("active_search_result", None)
        st.session_state.pop("search_validation_messages", None)
        try:
            request = build_search_request(
                category_label=category_label or "",
                skin_type_label=skin_type_label,
                budget=budget,
                exclusions=exclusions,
                texture=texture,
                finish=finish,
                has_reviews=has_reviews,
                minimum_reviews=minimum_reviews,
                review_basis="analyzed"
                if review_basis_label == "Analyzed reviews"
                else "collected",
            )
        except ValidationError as error:
            messages = UserRequirements.validation_messages(error)
            st.session_state["search_validation_messages"] = messages
        else:
            _accept_validated_request(request)
            validated_request = request

    for message in st.session_state.get("search_validation_messages", ()):
        st.error(message)
    if "active_search_request" in st.session_state:
        st.success("Search requirements validated for this browser session.")
    return validated_request
