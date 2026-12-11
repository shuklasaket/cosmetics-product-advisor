"""US-138: reactive guidance with explicit search and no operator report reads."""

import pytest
from streamlit.testing.v1 import AppTest
from test_app import APP


def captions(page: AppTest) -> str:
    return "\n".join(item.value for item in page.caption)


def test_category_guidance_updates_without_search_and_preserves_custom_draft() -> None:
    page = AppTest.from_file(str(APP)).run()
    assert "Sunscreen textures: gel, cream, lotion or fluid." in captions(page)
    assert "Sunscreen finishes: matte, natural or dewy." in captions(page)
    page.text_input(key="search_budget").set_value("600")
    page.text_input(key="search_texture").set_value("my custom texture")
    page.text_input(key="search_finish").set_value("my custom finish")
    page.text_area(key="search_exclusions").set_value("private draft")
    page.segmented_control(key="search_category").set_value("Moisturiser").run()

    assert not page.exception
    assert "Moisturiser textures: gel, cream, lotion or balm." in captions(page)
    assert "Moisturiser finishes: matte, natural or dewy." in captions(page)
    assert "Sunscreen textures:" not in captions(page)
    assert page.text_input(key="search_texture").value == "my custom texture"
    assert page.text_input(key="search_finish").value == "my custom finish"
    assert page.text_input(key="search_budget").value == "600"
    assert page.text_area(key="search_exclusions").value == "private draft"
    assert page.session_state.get("search_dispatch_count", 0) == 0
    assert "active_search_request" not in page.session_state

    page.button(key="submit_search").click().run()
    request = page.session_state["active_search_request"]
    assert request.category == "moisturiser"
    assert request.preferences.texture == "my custom texture"
    assert request.preferences.finish == "my custom finish"
    assert page.session_state["search_dispatch_count"] == 1


def test_review_guidance_is_immediate_and_clear_restores_optional_defaults() -> None:
    page = AppTest.from_file(str(APP)).run()
    collected = "Collected reviews are customer reviews saved from sources, ready to read."
    analyzed = "Analyzed reviews have been checked by the local model for benefits and drawbacks."
    assert collected in captions(page)
    page.text_input(key="search_budget").set_value("600")
    page.checkbox(key="search_has_reviews").set_value(True)
    page.number_input(key="search_minimum_reviews").set_value(7)
    page.selectbox(key="search_review_basis").set_value("Analyzed reviews").run()
    assert not page.exception
    assert analyzed in captions(page)
    assert collected not in captions(page)
    assert page.session_state.get("search_dispatch_count", 0) == 0
    page.button(key="submit_search").click().run()
    assert page.session_state["active_search_request"].review_filter.basis == "analyzed"
    assert page.session_state["active_search_request"].review_filter.minimum == 7

    page.selectbox(key="search_review_basis").set_value("Collected reviews").run()
    assert collected in captions(page)
    assert page.session_state["search_dispatch_count"] == 1
    page.button(key="submit_search").click().run()
    assert page.session_state["active_search_request"].review_filter.basis == "collected"
    page.button(key="clear_search").click().run()
    assert collected in captions(page)
    assert "Sunscreen textures:" in captions(page)
    assert page.text_input(key="search_texture").value == ""
    assert page.text_input(key="search_finish").value == ""
    assert "active_search_request" not in page.session_state
    page.text_input(key="search_budget").set_value("600")
    page.button(key="submit_search").click().run()
    assert page.session_state["active_search_request"].preferences is None
    assert page.session_state["active_search_request"].review_filter is None


@pytest.mark.parametrize("stale_enabled", [False, True])
def test_operator_status_is_hidden_and_does_not_read_catalog(monkeypatch, stale_enabled) -> None:
    def forbidden_read(*args, **kwargs):
        raise AssertionError("Hidden operator status must not read the catalog")

    monkeypatch.setattr("repositories.catalog.CatalogRepository.read", forbidden_read)
    page = AppTest.from_file(str(APP))
    page.session_state["show_operator_status"] = stale_enabled
    page.run()
    assert not page.exception
    assert "show_operator_status" not in {item.key for item in page.toggle}
    assert not any(item.value == "Operator status" for item in page.subheader)
    assert "operator_status" not in {item.key for item in page.get("container")}
