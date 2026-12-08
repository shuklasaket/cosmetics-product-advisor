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
    matching: tuple[WithheldProduct, ...],
    withheld: tuple[WithheldProduct, ...],
    verification: tuple[WithheldProduct, ...],
    *,
    discovery: tuple[WithheldProduct, ...],
    ranked: tuple[tuple[WithheldProduct, Decimal], ...],
) -> None:
    """Keep independent group positions aligned without implying cross-group ranking."""
    columns = {
        "Catalog Discovery": discovery,
        "Ranked Shortlist": tuple(product for product, _ in ranked[:3]),
        "Matching products": matching[:3],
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
                for cell, (_, score) in zip(cells, ranked[:3], strict=True)
            ]
        table[title] = cells + [""] * (rows - len(cells))
    with st.container(key="product_groups"):
        st.subheader("Product results")
        st.caption(
            "Catalog Discovery lists category, India availability and budget matches in "
            "name order; it is unscored and does not establish eligibility. "
            "Ranked Shortlist shows up to three eligible recommendations and their total "
            "comparative scores. Matching products repeats those recommendations as compact "
            "links in score order. Withheld Products and Requires verification are unscored, "
            "with up to five products each. Rows across columns are independent lists."
        )
        st.table(
            table,
            hide_index=True,
            hide_header=False,
            alt="Catalog discovery, scored shortlist, matching, withheld and verification products",
        )
