"""Readable typography and distinct native field treatments."""

import re

import streamlit as st


def recommendation_label(label: str) -> None:
    """Render a code-defined field label above normal-sized, literal values."""
    st.markdown(f"##### **{label}**")


def recommendation_details(*values: object) -> None:
    """Bullet detail sentences as literal text, including explicit empty values."""
    for value in values:
        text = str(value).strip() if value is not None else ""
        for sentence in re.split(r"\n+|(?<=[.!?])\s+", text or "Not Available"):
            if sentence.strip():
                st.text("• " + sentence.strip())


def recommendation_field(number: int, label: str, *values: object) -> None:
    recommendation_label(f"{number}. {label}")
    recommendation_details(*values)


def render_styles() -> None:
    # Native theme tokens own the palette. Streamlit additionally fades captions
    # and disabled text, so explicitly restore contrast for these text surfaces.
    st.html("""
        <style>
        [data-testid="stCaptionContainer"] {
            color: #111111;
            opacity: 1;
            font-size: 0.9375rem;
            line-height: 1.6;
        }
        [data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] p {
            color: #111111;
            opacity: 1;
            font-weight: 600;
        }
        [data-testid="stTextInput"] input:disabled,
        [data-testid="stTextArea"] textarea:disabled {
            color: #111111;
            -webkit-text-fill-color: #111111;
            opacity: 1;
        }
        [data-testid="stTextInput"] input::placeholder,
        [data-testid="stTextArea"] textarea::placeholder {
            color: #37463e;
            opacity: 1;
        }
        [data-testid="stTextInputRootElement"]:has(input:disabled) {
            background-color: #e7eeea;
            border-style: dashed;
        }
        [data-testid="stTextInputRootElement"] input:disabled {
            background-color: transparent;
        }
        [data-testid="stSelectbox"] div:has(> input[role="combobox"]) {
            background-color: #edf5f0;
        }
        [data-testid="stSelectbox"] input[role="combobox"] {
            background-color: transparent;
        }
        .st-key-catalog_search {
            background-color: #ffffff;
            border-top: 4px solid #006b5e;
            box-shadow: 0 8px 28px rgb(0 68 50 / 6%);
        }
        [data-testid="stHeading"] h1 {
            color: #111111;
            font-size: clamp(2rem, 4vw, 2.65rem);
            letter-spacing: -0.035em;
        }
        </style>
    """)
