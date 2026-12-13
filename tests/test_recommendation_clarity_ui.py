"""US-142 presentation checks with synthetic product and review evidence."""

import pytest
from streamlit.testing.v1 import AppTest
from test_ranking_ui import find, store


@pytest.mark.parametrize("count", [1, 3])
def test_ac1_compact_cards_and_comparison(count):
    store(count)
    page = find()
    assert not page.exception
    table = page.dataframe[0].value
    assert list(table.columns) == ["Field", *[f"Recommendation {i}" for i in range(1, count + 1)]]
    assert list(table["Field"]) == [
        "Product / variant",
        "Price / pack",
        "Declared skin-type claims",
        "Source rating",
        "Review coverage",
        "Customer observations",
        "Ingredient status",
        "Sponsorship",
        "Total comparative score",
        "Score breakdown",
    ]
    for index in range(1, count + 1):
        card = page.get_by_key(f"recommendation_{index}")
        hidden = {id(node) for expander in card.expander for node in expander}
        labels = [
            c.value.removeprefix("##### **").removesuffix("**")
            for c in card.markdown
            if id(c) not in hidden
        ]
        assert labels.count("Customer feedback") == 1
        assert labels.count("Ingredient checks") == 1
        assert labels.count("Comparative score") == 1
        assert "Review ranking basis" not in labels
        assert "Missing information and limitations" not in labels
        assert "No validated claim displayed" not in " ".join(t.value for t in card.text)
        assert len(card.expander) == 1
        assert card.expander[0].label == "Original evidence"
        assert not card.get("json")
        visible_text = " ".join(t.value for t in card.text if id(t) not in hidden)
        for technical in ("evidence_id", "policy_version", "Freshness:", "synthetic-50ml"):
            assert technical not in visible_text


@pytest.mark.parametrize("validated", [False, True])
def test_ac2_related_limits_and_mixed_feedback_are_grouped(validated):
    def view(validated):
        from test_explanations import mixed_evidence
        from test_personal_exclusions import rules
        from test_ranking_eligibility import NOW, request
        from test_ranking_scores import rank, snapshot

        from services.explanations import build_manifest, explain
        from ui.explanations import render_explanation

        catalog = snapshot()
        review = mixed_evidence()
        ranking = rank(catalog, review_evidence=review)
        value = build_manifest(
            request(), catalog, rules(), ranking, now=NOW, review_evidence=review
        )
        choices = {
            "products": [
                {
                    "product_id": p.facts.product_id,
                    "option_ids": [
                        i for i, option in enumerate(p.options) if option.code == "review_positive"
                    ][:1],
                }
                for p in value.products
            ]
        }
        result = explain(value, choices if validated else None)
        render_explanation(result, value.products[0].facts.product_id)

    page = AppTest.from_function(view, args=(validated,)).run()
    assert not page.exception
    feedback = page.get_by_key("feedback_synthetic-50ml")
    content = " ".join(t.value for t in feedback.text)
    assert "lightweight" in content and "sticky" in content
    assert "supporting reviews" in content
    assert "not consensus" in content
    assert [c.value for c in page.markdown].count("##### **Customer feedback**") == 1
    evidence = next(e for e in page.expander if e.label == "Original evidence")
    evidence_text = " ".join(t.value for t in evidence.text)
    assert "Rule section:" in evidence_text and "Sample:" in evidence_text
    assert "Date:" in evidence_text


def test_ac2_missing_findings_stay_with_relevant_section():
    def view():
        from test_explanations import manifest

        from services.explanations import explain
        from ui.explanations import render_explanation

        value, _ = manifest()
        render_explanation(explain(value), value.products[0].facts.product_id)

    page = AppTest.from_function(view).run()
    assert not page.exception
    feedback = page.get_by_key("feedback_synthetic-50ml")
    content = " ".join(t.value for t in feedback.text)
    assert "No analyzed customer feedback" in content
    assert "Benefits and drawbacks are unknown" in content
    assert "No validated claim displayed" not in content
    assert "no customer benefit is inferred" not in content


def test_ac3_manifest_failure_keeps_facts_and_clickable_evidence(monkeypatch):
    from services.explanations import ExplanationInputError
    from ui import ranking

    store()
    page = find()
    before = page.dataframe[0].value.copy()

    def unavailable(*args, **kwargs):
        raise ExplanationInputError("Invalid explanation inputs; rebuild validated snapshots.")

    monkeypatch.setattr(ranking, "build_manifest", unavailable)
    page.run()
    assert not page.exception
    assert page.dataframe[0].value.equals(before)
    card = page.get_by_key("recommendation_1")
    assert "₹800.00" in " ".join(t.value for t in card.text)
    assert any(link.url == "https://example.test/facts" for link in card.get("link_button"))
    assert "regulatory compliance" in " ".join(t.value for t in card.text)
