"""Compact, session-only overview of the three assessed product groups."""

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
    matching: tuple[WithheldProduct, ...],
    withheld: tuple[WithheldProduct, ...],
    verification: tuple[WithheldProduct, ...],
) -> None:
    """Keep independent group positions aligned without implying cross-group ranking."""
    columns = {
        "Matching products": matching[:3],
        "Withheld Products": withheld[:5],
        "Requires Verification": verification[:5],
    }
    rows = max(1, *(len(products) for products in columns.values()))
    table = {}
    for title, products in columns.items():
        cells = [_cell(index, product) for index, product in enumerate(products, 1)] or ["None"]
        table[title] = cells + [""] * (rows - len(cells))
    with st.container(key="product_groups"):
        st.subheader("Product results")
        st.caption(
            "Matching products are eligible recommendations in score order. "
            "Other columns are unscored, with up to five products each; "
            "their numbers are for navigation only. Rows across columns are independent."
        )
        st.table(
            table,
            hide_index=True,
            hide_header=False,
            alt="Eligible matches, withheld products and products requiring verification",
        )
