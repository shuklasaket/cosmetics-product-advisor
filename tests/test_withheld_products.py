"""US-107 synthetic source selection and literal/safe presentation boundaries."""

import pytest
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest
from test_personal_exclusions import rules
from test_ranking_eligibility import NOW, request
from test_ranking_scores import snapshot

from schemas.catalog import CatalogEnvelope
from schemas.controller import ControllerResult
from schemas.ranking import WithheldProduct
from services.ranking_scores import rank_products
from services.withheld_products import withheld_product_links


def excluded(value):
    return rank_products(request(), value, rules(), now=NOW).eligibility.excluded


def test_product_specific_manufacturer_link_preferred_and_order_is_stable():
    data = snapshot(7, price_paise=80_001).model_dump()
    for source in data["sources"]:
        source["source_type"] = "manufacturer" if source["source_id"] == "maker" else "retailer"
    for observation in data["observations"]:
        observation["source_reference"] = (
            f"https://maker.test/products/{observation['product_id']}"
            if observation["source_id"] == "maker"
            else "https://aaa-retailer.test/product"
        )
    value = CatalogEnvelope.model_validate(data)
    candidates = excluded(value)
    rows = withheld_product_links(value, tuple(reversed(candidates)))
    assert [r.product_id for r in rows] == sorted(c.product_id for c in candidates)[:5]
    assert all(r.url == f"https://maker.test/products/{r.product_id}" for r in rows)
    reordered = value.model_copy(update={"observations": tuple(reversed(value.observations))})
    assert withheld_product_links(reordered, candidates) == rows


def test_document_only_evidence_never_invents_product_url():
    data = snapshot(price_paise=80_001).model_dump()
    for observation in data["observations"]:
        observation["source_reference"] = "document:synthetic-facts"
    value = CatalogEnvelope.model_validate(data)
    assert withheld_product_links(value, excluded(value))[0].url is None


def test_document_manufacturer_reference_falls_back_to_product_retailer():
    data = snapshot(price_paise=80_001).model_dump()
    for source in data["sources"]:
        source["source_type"] = "manufacturer" if source["source_id"] == "maker" else "retailer"
    for observation in data["observations"]:
        observation["source_reference"] = (
            "document:synthetic-facts"
            if observation["source_id"] == "maker"
            else "https://retailer.test/product"
        )
    value = CatalogEnvelope.model_validate(data)
    assert withheld_product_links(value, excluded(value))[0].url == "https://retailer.test/product"


def test_does_not_include_eligible_or_verification_required_products():
    value = snapshot()
    result = rank_products(request(), value, rules(), now=NOW)
    assert withheld_product_links(value, result.eligibility.candidates) == ()
    value = snapshot(ingredient_declaration=None)
    result = rank_products(request(), value, rules(), now=NOW)
    assert result.eligibility.verification_required
    assert withheld_product_links(value, result.eligibility.candidates) == ()


@pytest.mark.parametrize("group", ["withheld", "verification"])
@pytest.mark.parametrize("url", [None, "javascript:alert(1)", "https://user:pass@example.test/p"])
def test_names_stay_literal_and_missing_or_unsafe_links_stay_inert(url, group):
    def script():
        import streamlit as st

        from ui.withheld_products import render_verification_products, render_withheld_products

        render = (
            render_verification_products
            if st.session_state["group"] == "verification"
            else render_withheld_products
        )
        render(st.session_state["rows"])

    row = WithheldProduct.model_construct(
        product_id="synthetic",
        brand="[Brand](https://evil.test)",
        name="**Name** <script>",
        url=url,
    )
    page = AppTest.from_function(script)
    page.session_state["rows"] = (row,)
    page.session_state["group"] = group
    page.run()
    assert not page.exception
    assert [t.value for t in page.text] == [
        "1. [Brand](https://evil.test) · **Name** <script>",
        "URL unavailable",
    ]
    assert not page.link_button and not page.markdown and not page.html


def test_publication_rejects_unrelated_rows_and_failed_payloads():
    value = snapshot(price_paise=80_001)
    ranking = rank_products(request(), value, rules(), now=NOW)
    rows = withheld_product_links(value, ranking.eligibility.excluded)
    published = ControllerResult(
        run_id="synthetic",
        request_version=1,
        status="empty",
        ranking=ranking,
        withheld_products=rows,
    )
    assert published.withheld_products == rows
    for updates in (
        {"status": "failed", "ranking": None},
        {"withheld_products": (rows[0].model_copy(update={"product_id": "unrelated"}),)},
        {"withheld_products": rows * 6},
    ):
        with pytest.raises(ValidationError):
            ControllerResult.model_validate({**published.model_dump(), **updates})
