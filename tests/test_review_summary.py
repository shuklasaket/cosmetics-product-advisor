"""US-067 aggregation and shopper-view behavior."""

import pytest
from test_review_analysis import reviews, service, success

from services.review_summary import summarize_reviews


@pytest.mark.parametrize(
    "count,band", [(0, "unavailable"), (9, "low"), (10, "medium"), (29, "medium"), (30, "high")]
)
def test_confidence_boundaries(tmp_path, count, band):
    runner, _ = service(tmp_path, success, review_context_tokens=32768)
    value = reviews(count, 2)
    run = runner.analyze(value, "synthetic-50ml")
    summary = summarize_reviews(value, "synthetic-50ml", run)
    assert summary.confidence == band
    assert summary.analyzed_count + summary.failed_count + summary.unprocessed_count == count


def evidence():
    value = reviews(3)
    return value.model_copy(
        update={
            "reviews": tuple(
                r.model_copy(
                    update={
                        "text": (
                            "It absorbs smoothly. It is sticky. "
                            + ("It is lightweight. " if i == 2 else "")
                            + f"Sample {i}."
                        ),
                        "explicit_skin_types": ("dry",) if i == 0 else (),
                    }
                )
                for i, r in enumerate(value.reviews)
            )
        }
    )


def supported(request):
    import json

    import httpx

    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "digest": "abc"}]})
    body = success(request).json()
    findings = json.loads(body["message"]["content"])
    for i, f in enumerate(findings["findings"]):
        f.update(
            sentiment="mixed",
            positive_aspects=["absorbs smoothly"] + (["lightweight"] if i == 2 else []),
            negative_aspects=["sticky"],
            explicit_skin_types=["dry"] if i == 0 else [],
        )
    body["message"]["content"] = json.dumps(findings)
    return httpx.Response(200, json=body)


def test_recurring_single_and_explicit_skin_type(tmp_path):
    runner, _ = service(tmp_path, supported)
    value = evidence()
    run = runner.analyze(value, "synthetic-50ml")
    summary = summarize_reviews(value, "synthetic-50ml", run, "dry")
    assert summary.analyzed_count == 3
    assert summary.relevant_review_ids == ("r-000",)
    aspects = {a.aspect: a for a in summary.aspects}
    assert aspects["absorbs smoothly"].recurring and aspects["sticky"].recurring
    assert not aspects["lightweight"].recurring
    assert summarize_reviews(value, "synthetic-50ml", run, "oily").relevant_review_ids == ()


def test_duplicate_weight_and_repetition_downgrade(tmp_path):
    runner, _ = service(tmp_path, success, review_context_tokens=32768)
    value = reviews(30, 2)
    value = value.model_copy(
        update={
            "reviews": (
                *value.reviews,
                value.reviews[0].model_copy(update={"review_id": "duplicate"}),
            )
        }
    )
    summary = summarize_reviews(value, "synthetic-50ml", runner.analyze(value, "synthetic-50ml"))
    assert summary.unique_count == summary.analyzed_count == 30
    assert summary.confidence == "medium" and summary.repetitive


def test_failed_unprocessed_and_unknown_totals(tmp_path):
    import httpx

    runner, _ = service(tmp_path, lambda _: httpx.Response(503))
    value = reviews(45, 100)
    summary = summarize_reviews(value, "synthetic-50ml", runner.analyze(value, "synthetic-50ml"))
    assert summary.source_total_count is None
    assert summary.analyzed_count == 0 and summary.failed_count > 0
    assert summary.failed_count + summary.unprocessed_count == summary.unique_count


def test_view_sources_session_rerun_and_evidence_change(tmp_path, monkeypatch):
    import httpx
    from streamlit.testing.v1 import AppTest
    from test_review_import import setup_database

    from repositories.reviews import ReviewRepository
    from services.review_analysis import OllamaAdapter

    database, _ = setup_database(tmp_path)
    ReviewRepository(database).replace(evidence())
    monkeypatch.setattr(
        OllamaAdapter,
        "request",
        lambda self, path, body, timeout: supported(
            httpx.Request("GET" if body is None else "POST", "http://localhost" + path, json=body)
        ).json(),
    )
    script = f"""
from pathlib import Path
from schemas.settings import Settings
from ui.review_analysis import render_reviews
settings = Settings(database_path=Path({str(database)!r}), ollama_model='qwen3:4b')
render_reviews('synthetic-50ml', settings, 'dry')
"""
    app = AppTest.from_string(script).run()
    app.button(key="review_analyze_synthetic-50ml").click().run()
    assert not app.exception
    assert any("Recurring" in t.value for t in app.text)
    assert any("Single observation" in t.value for t in app.text)
    assert any("Explicit dry evidence: 1" in t.value for t in app.text)
    assert app.get("link_button")
    app.run()
    assert any("Recurring" in t.value for t in app.text)
    ReviewRepository(database).replace(reviews(1))
    app.run()
    assert not any("Recurring" in t.value for t in app.text)
    assert any("analyzed: 0" in t.value for t in app.caption)


def test_whitespace_duplicates_have_zero_weight(tmp_path):
    runner, _ = service(tmp_path, success)
    value = reviews(1)
    duplicate = value.reviews[0].model_copy(
        update={"review_id": "copy", "text": value.reviews[0].text.replace(" ", "  ")}
    )
    value = value.model_copy(update={"reviews": (*value.reviews, duplicate)})
    run = runner.analyze(value, "synthetic-50ml")
    summary = summarize_reviews(value, "synthetic-50ml", run)
    assert summary.collected_count == 2
    assert summary.unique_count == summary.analyzed_count == run.candidate_count == 1


def test_clear_session_removes_active_review_results():
    from ui.search_form import clear_search_state

    state = {"review_run_product": ("public-key", object()), "unrelated": True}
    clear_search_state(state)
    assert "review_run_product" not in state and state["unrelated"]
