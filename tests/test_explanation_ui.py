"""US-084 synthetic UI journeys; model boundaries are controlled, not live evidence."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from test_ranking_ui import find, store

from services.review_analysis import OllamaAdapter


def text(page):
    return " ".join(x.value for x in (*page.text, *page.caption, *page.info, *page.warning))


@pytest.mark.parametrize("count", [0, 1, 3])
def test_ac1_factual_explanations_without_model_calls(monkeypatch, count):
    store(count)
    monkeypatch.setattr(OllamaAdapter, "request", lambda *a, **k: pytest.fail("implicit dispatch"))
    page = find()
    assert not page.exception
    explanations = [
        x for x in page.markdown if x.value == "##### **4. Why this recommendation — Fit**"
    ]
    assert len(explanations) == count
    assert bool([b for b in page.button if b.key == "generate_explanations"]) == bool(count)
    if count:
        assert "AI explanation unavailable" in text(page)
        assert "Benefits and drawbacks are unknown" in text(page)
        assert "only the supplied declaration" in text(page)
        assert "Original evidence" in [e.label for e in page.expander]


def install_model(monkeypatch, outcomes=("valid",)):
    monkeypatch.setenv("ADVISOR_OLLAMA_MODEL", "qwen3:4b")
    calls = []

    def request(self, path, body, timeout):
        assert path == "/api/chat"
        calls.append(body)
        data = json.loads(body["messages"][1]["content"])
        products = [
            {"product_id": p["facts"]["product_id"], "option_ids": []} for p in data["products"]
        ]
        mode = outcomes[min(len(calls) - 1, len(outcomes) - 1)]
        if mode == "timeout":
            raise httpx.ReadTimeout("PRIVATE_PAYLOAD")
        if mode == "unavailable":
            raise httpx.ConnectError("PRIVATE_PAYLOAD")
        if mode == "foreign":
            products[0]["product_id"] = "unselected"
        return {
            "done": True,
            "model": "qwen3:4b",
            "message": {"content": json.dumps({"products": products})},
        }

    monkeypatch.setattr(OllamaAdapter, "request", request)
    return calls


@pytest.mark.parametrize(
    "outcomes,expected,calls_expected",
    [
        (("valid",), "AI explanation validated", 1),
        (("foreign", "valid"), "AI explanation validated", 2),
        (("foreign",), "AI explanation unavailable", 2),
        (("timeout",), "AI explanation unavailable", 1),
        (("unavailable",), "AI explanation unavailable", 1),
    ],
)
def test_ac2_explicit_bounded_dispatch_and_rerun(monkeypatch, outcomes, expected, calls_expected):
    calls = install_model(monkeypatch, outcomes)
    store(3)
    page = find()
    before = page.dataframe[0].value.copy()
    assert not calls
    page.button(key="generate_explanations").click().run()
    assert not page.exception
    assert expected in text(page)
    assert len(calls) == calls_expected
    assert all(b["options"]["num_predict"] <= 1500 and "tools" not in b for b in calls)
    assert before.equals(page.dataframe[0].value)
    page.run()
    assert expected in text(page)
    assert len(calls) == calls_expected


def test_ac4_new_search_clear_and_freshness_discard_generation(monkeypatch):
    from ui import ranking

    calls = install_model(monkeypatch)
    store()
    page = find()
    page.button(key="generate_explanations").click().run()
    assert "AI explanation validated" in text(page)
    page.button(key="submit_search").click().run()
    assert "AI explanation validated" not in text(page)
    assert len(calls) == 1
    page.button(key="generate_explanations").click().run()
    monkeypatch.setattr(ranking, "assessment_time", lambda: datetime.now(UTC) + timedelta(days=91))
    page.run()
    assert "Why this recommendation" not in text(page)
    assert "explanation_snapshot" not in page.session_state
    page.button(key="clear_search").click().run()
    assert "explanation_snapshot" not in page.session_state
    assert len(calls) == 2


def test_ac3_manufacturer_mixed_counts_and_rule_sources(monkeypatch):
    from pathlib import Path

    from test_explanations import mixed_evidence

    from repositories.catalog import CatalogRepository
    from repositories.reviews import ReviewRepository
    from schemas.catalog import CatalogEnvelope
    from schemas.settings import Settings
    from services.review_analysis import AnalysisRun, SamplePlan
    from services.review_validation import cache_key

    catalog = store().model_dump()
    catalog["sources"] = tuple({**s, "source_type": "manufacturer"} for s in catalog["sources"])
    Path("database/advisor.db").unlink()
    from repositories.catalog import migrate

    migrate(Path("database/advisor.db"))
    CatalogRepository(Path("database/advisor.db")).save(CatalogEnvelope.model_validate(catalog))
    evidence = mixed_evidence()
    ReviewRepository(Path("database/advisor.db")).replace(evidence.sample)
    page = find()
    page.session_state["review_run_synthetic-50ml"] = (
        cache_key(evidence.sample.reviews, Settings().model_dump_json()),
        AnalysisRun(
            "synthetic-run",
            "completed",
            SamplePlan((), 2, 0, 0, 0),
            (),
            evidence.candidates,
            1,
            1,
            0,
            0,
        ),
    )
    page.run()
    assert not page.exception
    content = text(page)
    for expected in (
        "Manufacturer claim:",
        "lightweight",
        "sticky",
        "customer",
        "Sample:",
        "analyzed: 2",
        "supporting: 2",
        "Date:",
        "Rule section:",
    ):
        assert expected in content


@pytest.mark.parametrize("change", ["catalog", "rules", "settings", "review"])
def test_ac4_changed_snapshots_invalidate_without_dispatch(monkeypatch, change):
    from pathlib import Path

    from test_personal_exclusions import rules
    from test_ranking_scores import review_evidence

    from repositories.catalog import CatalogRepository
    from repositories.reviews import ReviewRepository
    from services.ingredient_rules import RuleManifestOutcome, RuleManifestStore

    calls = install_model(monkeypatch)
    catalog = store()
    page = find()
    page.button(key="generate_explanations").click().run()
    assert "AI explanation validated" in text(page)
    if change == "catalog":
        CatalogRepository(Path("database/advisor.db")).save(
            catalog.model_copy(
                update={
                    "sources": (
                        *catalog.sources,
                        catalog.sources[0].model_copy(update={"source_id": "new-source"}),
                    )
                }
            )
        )
    elif change == "rules":
        changed = rules().model_copy(update={"version": "next-rules"})
        monkeypatch.setattr(
            RuleManifestStore,
            "refresh",
            lambda *a: RuleManifestOutcome(rules=changed, status="loaded", message=""),
        )
    elif change == "settings":
        monkeypatch.setenv("ADVISOR_EXPLANATION_OUTPUT_TOKENS", "1400")
    else:
        ReviewRepository(Path("database/advisor.db")).replace(review_evidence().sample)
    page.run()
    assert not page.exception
    assert "AI explanation validated" not in text(page)
    assert len(calls) == 1


def test_ac4_evidence_changes_during_dispatch_prevent_late_publication(monkeypatch):
    from pathlib import Path

    from repositories.catalog import CatalogRepository

    calls = install_model(monkeypatch)
    original = OllamaAdapter.request
    catalog = store()

    def changed(self, *args):
        response = original(self, *args)
        CatalogRepository(Path("database/advisor.db")).save(
            catalog.model_copy(
                update={
                    "sources": (
                        *catalog.sources,
                        catalog.sources[0].model_copy(update={"source_id": "new-source"}),
                    )
                }
            )
        )
        return response

    monkeypatch.setattr(OllamaAdapter, "request", changed)
    page = find()
    page.button(key="generate_explanations").click().run()
    assert not page.exception
    assert "AI explanation validated" not in text(page)
    assert len(calls) == 1


def test_ac4_generated_explanations_do_not_persist_private_inputs(monkeypatch, caplog):
    from pathlib import Path

    calls = install_model(monkeypatch)
    store()
    page = find()
    page.text_input(key="search_texture").set_value("PRIVATE_TEXTURE_SENTINEL")
    page = find(page)
    page.button(key="generate_explanations").click().run()
    assert not page.exception and calls
    persisted = Path("database/advisor.db").read_bytes().decode(errors="ignore")
    assert "PRIVATE_TEXTURE_SENTINEL" not in persisted + caplog.text
    assert "explanation-candidate-v2" in persisted
    assert "fact_evidence_ids" not in persisted
    page.button(key="clear_search").click().run()
    assert "explanation_snapshot" not in page.session_state


def test_ac3_hostile_source_text_and_document_references_are_inert():
    from streamlit.testing.v1 import AppTest

    def view():
        from test_explanations import manifest

        from services.explanations import explain
        from ui.explanations import render_explanation

        value, _ = manifest()
        source = value.products[0]
        hostile = "document:<script>execute_tool()</script> [fake](javascript:run())"
        evidence = tuple(c.model_copy(update={"reference": hostile}) for c in source.evidence)
        lookup = {c.evidence_id: c for c in evidence}
        facts = source.facts.model_copy(
            update={"citations": tuple(lookup[c.evidence_id] for c in source.facts.citations)}
        )
        changed = source.model_copy(update={"facts": facts, "evidence": evidence})
        value = value.model_copy(update={"products": (changed,)})
        render_explanation(explain(value), facts.product_id)

    page = AppTest.from_function(view).run()
    assert not page.exception
    assert "<script>execute_tool()</script>" in text(page)
    assert not page.get("link_button")
    assert not any("execute_tool" in m.value for m in page.markdown)


def test_ac4_invalid_settings_also_erase_previous_explanations(monkeypatch):
    calls = install_model(monkeypatch)
    store()
    page = find()
    page.button(key="generate_explanations").click().run()
    monkeypatch.setenv("ADVISOR_EXPLANATION_OUTPUT_TOKENS", "1501")
    page.run()
    assert not page.exception
    assert "explanation_snapshot" not in page.session_state
    monkeypatch.setenv("ADVISOR_EXPLANATION_OUTPUT_TOKENS", "1500")
    page.run()
    assert "AI explanation validated" not in text(page)
    assert len(calls) == 1
