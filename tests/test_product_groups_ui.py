"""US-124/US-126 synthetic checks for the structured-search product summary table."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_ranking_ui import find, store

from repositories.catalog import CatalogRepository, migrate
from schemas.catalog import CatalogEnvelope
from schemas.ranking import WithheldProduct

HEADERS = [
    "Catalog Discovery",
    "Ranked Shortlist",
    "Matching products",
    "Withheld Products",
    "Requires verification",
]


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
    assert table.shape == (11, 5)
    expected_discovery = sorted(
        (p for i, p in enumerate(data["products"]) if i < 5 or i >= 11),
        key=lambda p: (p["name"], p["product_id"]),
    )
    assert all(
        product["name"] in table["Catalog Discovery"][row]
        for row, product in enumerate(expected_discovery)
    )
    assert not any("Screen 5" in cell for cell in table["Catalog Discovery"])
    for row, index in enumerate((4, 3, 2)):
        assert f"Synthetic Screen {index}" in table["Ranked Shortlist"][row]
        actual_total = (
            page.dataframe[0]
            .value.iloc[:, row + 1][page.dataframe[0].value["Field"] == "Total comparative score"]
            .iloc[0]
        )
        assert f"Total score: {actual_total}" in table["Ranked Shortlist"][row]
    assert all(
        "Total score:" not in cell
        for column in HEADERS
        if column != "Ranked Shortlist"
        for cell in table[column]
    )
    assert all(
        f"Synthetic Screen {index}" in table["Matching products"][row]
        for row, index in enumerate((4, 3, 2))
    )
    assert table["Matching products"].tolist()[3:] == [""] * 8
    assert table["Ranked Shortlist"].tolist()[3:] == [""] * 8
    for column, candidates in (
        ("Withheld Products", ids[5:11]),
        ("Requires verification", ids[11:]),
    ):
        for row, pid in enumerate(sorted(candidates)[:5]):
            assert f"Synthetic Screen {ids.index(pid)}" in table[column][row]
    assert all("https://example.test/facts" in table.iloc[0, col] for col in range(5))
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
    assert all(table[column][0] == "None" for column in HEADERS if column != "Withheld Products")
    if not count:
        assert table["Withheld Products"][0] == "None"
    page.button(key="clear_search").click().run()
    assert not page.exception and not page.table


@pytest.mark.parametrize("url", [None, "javascript:alert(1)", "https://user:pass@example.test/p"])
def test_literal_names_and_unsafe_urls(url):
    def script():
        import streamlit as st

        from ui.product_groups import render_product_groups

        render_product_groups(
            (),
            (st.session_state["product"],),
            (),
            discovery=(st.session_state["product"],),
            ranked=(),
        )

    page = AppTest.from_function(script)
    page.session_state["product"] = WithheldProduct(
        product_id="synthetic-private-id",
        brand="[Brand](https://untrusted.test)",
        name="**Screen** :red[claim] <img> | name",
    ).model_copy(update={"url": url})
    page.run()
    assert not page.exception
    cell = summary(page)["Withheld Products"][0]
    assert summary(page)["Catalog Discovery"][0] == cell
    assert r"\[Brand\]\(https\:\/\/untrusted\.test\)" in cell
    assert r"\*\*Screen\*\* \:red\[claim\] \<img\> \| name" in cell
    assert cell.endswith("URL unavailable")
    assert "synthetic-private-id" not in cell
    assert not page.link_button and not page.button


def test_sourced_url_markdown_syntax_is_encoded():
    def script():
        import streamlit as st

        from ui.product_groups import render_product_groups

        render_product_groups(
            (st.session_state["product"],),
            (),
            (),
            discovery=(st.session_state["product"],),
            ranked=(),
        )

    page = AppTest.from_function(script)
    page.session_state["product"] = WithheldProduct(
        product_id="synthetic-product",
        brand="Brand",
        name="Screen",
        url="https://example.test/p(a)?q=[x]",
    )
    page.run()
    assert not page.exception
    assert "https://example.test/p%28a%29?q=%5Bx%5D" in summary(page)["Matching products"][0]


def test_table_recomputes_and_invalid_search_removes_previous_result():
    store()
    page = find()
    assert "Synthetic Screen" in summary(page)["Matching products"][0]
    page.text_area(key="search_exclusions").set_value("Synthetic A")
    page.form_submit_button[0].click().run()
    assert summary(page)["Matching products"][0] == "None"
    assert "Synthetic Screen" in summary(page)["Withheld Products"][0]
    assert "Synthetic Screen" in summary(page)["Catalog Discovery"][0]
    assert summary(page)["Ranked Shortlist"][0] == "None"
    page.text_input(key="search_budget").set_value("invalid")
    page.form_submit_button[0].click().run()
    assert not page.exception and not page.table
