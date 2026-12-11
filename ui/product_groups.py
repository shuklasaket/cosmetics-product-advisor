"""Session-only discovery, shortlist and eligibility overview."""

from decimal import Decimal
from string import punctuation
from urllib.parse import quote

import streamlit as st

from schemas.ranking import WithheldProduct
from services.source_references import safe_https_reference


def _literal(value: str) -> str:
    """Keep source-controlled text inert in Markdown-enabled table cells."""
    return " ".join(value.split()).translate({ord(char): f"\\{char}" for char in punctuation})


def _cell(index: int, product: WithheldProduct) -> str:
    url = safe_https_reference(product.url) if product.url else None
    reference = "URL unavailable"
    if url:
        # Encode Markdown delimiters without changing URL separators or existing escapes.
        destination = quote(url, safe="/:#?&=%+;,@!$*~")
        reference = f"[Product URL](<{destination}>)"
    return f"{index}\\. {_literal(product.brand)} · {_literal(product.name)}\n\n{reference}"


def render_product_groups(
    withheld: tuple[WithheldProduct, ...],
    verification: tuple[WithheldProduct, ...],
    *,
    discovery: tuple[WithheldProduct, ...],
    ranked: tuple[tuple[WithheldProduct, Decimal], ...],
    customer_review_fallback: bool = False,
) -> None:
    """Keep independent group positions aligned without implying cross-group ranking."""
    columns = {
        "Catalog Discovery": discovery,
        "Ranked Shortlist": tuple(product for product, _ in ranked[:5]),
        "Withheld Products": withheld[:5],
        "Requires verification": verification[:5],
    }
    rows = max(1, *(len(products) for products in columns.values()))
    table = {}
    for title, products in columns.items():
        cells = [_cell(index, product) for index, product in enumerate(products, 1)] or ["None"]
        if title == "Ranked Shortlist" and products:
            cells = [
                f"{cell}\n\nTotal score: {score:.2f} / 100"
                for cell, (_, score) in zip(cells, ranked[:5], strict=True)
            ]
        table[title] = cells + [""] * (rows - len(cells))
    with st.container(key="product_groups"):
        st.subheader("Product results")
        shortlist_order = (
            "customer review evidence before comparative fit (review fallback)."
            if customer_review_fallback
            else "total comparative score."
        )
        st.markdown(
            "- **Catalog Discovery:** Category, India availability and budget matches; "
            "ingredient eligibility is not yet established.\n"
            "- **Ranked Shortlist:** Up to five eligible recommendations, ordered by "
            f"{shortlist_order}\n"
            "- **Withheld Products:** Up to five products excluded by the current constraints.\n"
            "- **Requires verification:** Up to five products needing evidence checks "
            "before eligibility can be established."
        )
        st.caption(
            "Scores describe comparative fit, review evidence, ingredient evidence and "
            "affordability, not effectiveness, safety probability or pack-normalized value. "
            "The scoring policy is proposed and uncalibrated; product/data release review "
            "is required. Discovery, withheld and verification products are unscored. "
            "Rows across columns are independent lists."
        )
        st.table(
            table,
            hide_index=True,
            hide_header=False,
            alt="Catalog discovery, scored shortlist, withheld and verification products",
        )
