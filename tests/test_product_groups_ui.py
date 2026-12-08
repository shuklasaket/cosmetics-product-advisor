"""US-124 synthetic checks for the structured-search product summary table."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_ranking_ui import find, store

from repositories.catalog import CatalogRepository, migrate
from schemas.catalog import CatalogEnvelope
from schemas.ranking import WithheldProduct

HEADERS = ["Matching products", "Withheld Products", "Requires Verification"]


def summary(page):
    return page.get_by_key("product_groups").table[0].value


def test_mixed_groups_preserve_eligibility_order_caps_and_details():
    data = store(17).model_dump()
    ids = [p["product_id"] for p in data["products"]]
    for index, product in enumerate(data["products"]):
        product["name"] = f"Synthetic Screen {index}"
    for observation in data["observations"]:
        index = ids.index(observation["product_id"])
        if observation["field_name"] == "name":
            observation["value"] = f"Synthetic Screen {index}"
        if observation["field_name"] == "price_paise":
            observation["value"] = (4 - index) * 10_000 if index < 5 else 80_000
            if 5 <= index < 11:
                observation["value"] = 80_001
        if observation["field_name"] == "ingredient_declaration" and index >= 11:
            observation["value"] = None
    path = Path("database/advisor.db")
    path.unlink()
    migrate(path)
    CatalogRepository(path).save(CatalogEnvelope.model_validate(data))
    page = find()
    assert not page.exception
    table = summary(page)
    assert list(table.columns) == HEADERS
    assert table.shape == (5, 3)
    assert all(
        f"Synthetic Screen {index}" in table.iloc[row, 0] for row, index in enumerate((4, 3, 2))
    )
    assert table.iloc[3:, 0].tolist() == ["", ""]
    for column, candidates in ((1, ids[5:11]), (2, ids[11:])):
        for row, pid in enumerate(sorted(candidates)[:5]):
            assert f"Synthetic Screen {ids.index(pid)}" in table.iloc[row, column]
    assert all("https://example.test/facts" in table.iloc[0, col] for col in range(3))
    assert len([c for c in page.caption if c.value.startswith("Recommendation ")]) == 3
    assert page.dataframe and "Catalog discovery" in [s.value for s in page.subheader]
    page.button(key="detail_synthetic-50ml-4").click().run()
    assert not page.exception
    assert "Product details" in [s.value for s in page.subheader]
    assert summary(page).equals(table)


@pytest.mark.parametrize("count", [0, 1, 5, 7])
def test_empty_groups_and_search_clear(count):
    store(count, price_paise=80_001)
    page = find()
    table = summary(page)
    assert list(table.columns) == HEADERS
    assert len(table) == max(1, min(count, 5))
    assert table.iloc[0, 0] == table.iloc[0, 2] == "None"
    if not count:
        assert table.iloc[0, 1] == "None"
    page.button(key="clear_search").click().run()
    assert not page.exception and not page.table


@pytest.mark.parametrize("url", [None, "javascript:alert(1)", "https://user:pass@example.test/p"])
def test_literal_names_and_unsafe_urls(url):
    def script():
        import streamlit as st

        from ui.product_groups import render_product_groups

        render_product_groups((), (st.session_state["product"],), ())

    page = AppTest.from_function(script)
    page.session_state["product"] = WithheldProduct(
        product_id="synthetic-private-id",
        brand="[Brand](https://untrusted.test)",
        name="**Screen** :red[claim] <img> | name",
    ).model_copy(update={"url": url})
    page.run()
    assert not page.exception
    cell = summary(page).iloc[0, 1]
    assert r"\[Brand\]\(https\:\/\/untrusted\.test\)" in cell
    assert r"\*\*Screen\*\* \:red\[claim\] \<img\> \| name" in cell
    assert cell.endswith("URL unavailable")
    assert "synthetic-private-id" not in cell
    assert not page.link_button and not page.button


def test_sourced_url_markdown_syntax_is_encoded():
    def script():
        import streamlit as st

        from ui.product_groups import render_product_groups

        render_product_groups((st.session_state["product"],), (), ())

    page = AppTest.from_function(script)
    page.session_state["product"] = WithheldProduct(
        product_id="synthetic-product",
        brand="Brand",
        name="Screen",
        url="https://example.test/p(a)?q=[x]",
    )
    page.run()
    assert not page.exception
    assert "https://example.test/p%28a%29?q=%5Bx%5D" in summary(page).iloc[0, 0]


def test_table_recomputes_and_invalid_search_removes_previous_result():
    store()
    page = find()
    assert "Synthetic Screen" in summary(page).iloc[0, 0]
    page.text_area(key="search_exclusions").set_value("Synthetic A")
    page.form_submit_button[0].click().run()
    assert summary(page).iloc[0, 0] == "None"
    assert "Synthetic Screen" in summary(page).iloc[0, 1]
    page.text_input(key="search_budget").set_value("invalid")
    page.form_submit_button[0].click().run()
    assert not page.exception and not page.table
