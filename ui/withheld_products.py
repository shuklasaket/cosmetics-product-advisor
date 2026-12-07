"""One compact withheld-products presentation shared by both input paths."""

import streamlit as st

from schemas.ranking import WithheldProduct
from services.source_references import safe_https_reference


def render_withheld_products(products: tuple[WithheldProduct, ...]) -> None:
    _render_products(products, "Withheld products", "withheld")


def render_verification_products(products: tuple[WithheldProduct, ...]) -> None:
    _render_products(products, "Requires verification", "verification")


def _render_products(products: tuple[WithheldProduct, ...], title: str, key: str) -> None:
    if not products:
        return
    with st.container(key=f"{key}_products"):
        st.subheader(title)
        for index, product in enumerate(products[:5], 1):
            with st.container(border=True, key=f"{key}_product_{product.product_id}"):
                st.text(f"{index}. {product.brand} · {product.name}")
                url = safe_https_reference(product.url) if product.url else None
                if url:
                    st.link_button(url, url, key=f"{key}_url_{product.product_id}")
                else:
                    st.text("URL unavailable")
