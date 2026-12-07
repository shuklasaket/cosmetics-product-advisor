"""One compact withheld-products presentation shared by both input paths."""

import streamlit as st

from schemas.ranking import WithheldProduct
from services.source_references import safe_https_reference


def render_withheld_products(products: tuple[WithheldProduct, ...]) -> None:
    if not products:
        return
    with st.container(key="withheld_products"):
        st.subheader("Withheld products")
        for index, product in enumerate(products[:5], 1):
            with st.container(border=True, key=f"withheld_product_{product.product_id}"):
                st.text(f"{index}. {product.brand} · {product.name}")
                url = safe_https_reference(product.url) if product.url else None
                if url:
                    st.link_button(url, url, key=f"withheld_url_{product.product_id}")
                else:
                    st.text("URL unavailable")
