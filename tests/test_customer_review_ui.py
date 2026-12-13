"""US-132: real UI journeys over synthetic isolated review evidence."""

from pathlib import Path

import httpx
import pytest
from test_ranking_scores import review_evidence
from test_ranking_ui import find, store

from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository
from schemas.settings import Settings
from services.review_analysis import OllamaAdapter, ReviewAnalysisService


def test_review_filter_and_coverage_audit_do_not_relax_or_invent_evidence(monkeypatch):
    monkeypatch.setattr("ui.review_coverage.SHORTLIST_ANALYSIS_UI_ENABLED", True)
    store(3)
    evidence = review_evidence(5)
    ReviewRepository(Path("database/advisor.db")).replace(evidence.sample)
    page = find()
    page.checkbox(key="search_has_reviews").check()
    page.button(key="submit_search").click().run()
    assert not page.exception
    assert len([c for c in page.markdown if c.value.startswith("##### **Recommendation ")]) == 1
    assert "5 unique customer reviews collected" in " ".join(t.value for t in page.text)
    page.selectbox(key="search_review_basis").select("Analyzed reviews")
    page.button(key="submit_search").click().run()
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)
    assert any("review coverage" in i.value for i in page.info)
    assert page.button(key="analyze_result_reviews").disabled  # Unconfigured model stays explicit.
    page.checkbox(key="show_review_coverage").check().run()
    assert not page.exception
    assert any("1 of 3 catalog products" in t.value for t in page.text)
    plan = page.dataframe[0].value
    assert sum(plan["Missing to target"]) == 10
    page.button(key="clear_search").click().run()
    assert page.checkbox(key="search_has_reviews").value is False


def test_fresh_sessions_reuse_validated_cache_without_chat_calls(monkeypatch):
    store()
    database = Path("database/advisor.db")
    evidence = review_evidence(5)
    ReviewRepository(database).replace(evidence.sample)
    monkeypatch.setenv("ADVISOR_OLLAMA_MODEL", "qwen3:4b")
    monkeypatch.setattr(OllamaAdapter, "model_digest", lambda self: "test-digest")
    settings = Settings()
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "done": True,
                "message": {"content": evidence.candidates[0].model_dump_json()},
                "prompt_eval_count": 100,
                "eval_count": 100,
            },
        )

    runner = ReviewAnalysisService(
        OllamaAdapter(settings, transport=httpx.MockTransport(handler)),
        ModelUsageRepository(database),
        cache=ReviewCacheRepository(database),
    )
    assert runner.analyze(evidence.sample, "synthetic-50ml").candidate_count == 5

    def forbidden(*args, **kwargs):
        raise AssertionError("Ordinary rendering dispatched an inference request")

    monkeypatch.setattr(OllamaAdapter, "request", forbidden)
    for _ in range(2):
        page = find()
        assert not page.exception
        assert "lightweight (Recurring)" in " ".join(t.value for t in page.text)
        assert "analyzed: 5" in " ".join(t.value for t in page.text)
    assert calls == ["/api/chat"]
    page.checkbox(key="show_review_coverage").check().run()
    assert not page.exception
    assert page.dataframe[0].value["Analyzed"].tolist() == [5]
    monkeypatch.setattr(OllamaAdapter, "model_digest", lambda self: "different-digest")
    page.run()
    assert "lightweight (Recurring)" not in " ".join(t.value for t in page.text)


def test_explicit_results_analysis_can_satisfy_analyzed_only_filter(monkeypatch):
    monkeypatch.setattr("ui.review_coverage.SHORTLIST_ANALYSIS_UI_ENABLED", True)
    store()
    evidence = review_evidence(5)
    ReviewRepository(Path("database/advisor.db")).replace(evidence.sample)
    monkeypatch.setenv("ADVISOR_OLLAMA_MODEL", "qwen3:4b")
    chats = []

    def request(self, path, body, timeout):
        if path == "/api/tags":
            return {"models": [{"name": "qwen3:4b", "digest": "test-digest"}]}
        assert path == "/api/chat"
        chats.append(path)
        return {
            "done": True,
            "message": {"content": evidence.candidates[0].model_dump_json()},
            "prompt_eval_count": 100,
            "eval_count": 100,
        }

    monkeypatch.setattr(OllamaAdapter, "request", request)
    page = find()
    page.checkbox(key="search_has_reviews").check()
    page.selectbox(key="search_review_basis").select("Analyzed reviews")
    page.button(key="submit_search").click().run()
    assert not page.exception and not chats
    assert not any(c.value.startswith("##### **Recommendation ") for c in page.markdown)
    page.button(key="analyze_result_reviews").click().run()
    assert not page.exception
    assert chats == ["/api/chat"]
    assert "analyzed: 5" in " ".join(t.value for t in page.text)
    assert len([c for c in page.markdown if c.value.startswith("##### **Recommendation ")]) == 1
    page.run()
    assert chats == ["/api/chat"]


@pytest.mark.parametrize("model", [None, "qwen3:4b"])
@pytest.mark.parametrize("stale_action", [False, True])
def test_results_analysis_is_hidden_without_dispatch(monkeypatch, model, stale_action):
    store()
    evidence = review_evidence(5)
    ReviewRepository(Path("database/advisor.db")).replace(evidence.sample)
    if model:
        monkeypatch.setenv("ADVISOR_OLLAMA_MODEL", model)
    monkeypatch.setattr(OllamaAdapter, "model_digest", lambda self: "test-digest")

    def forbidden(*args, **kwargs):
        raise AssertionError("Hidden analysis action dispatched inference")

    monkeypatch.setattr(ReviewAnalysisService, "analyze", forbidden)
    page = find()
    page.session_state["analyze_result_reviews"] = stale_action
    page.checkbox(key="search_has_reviews").check()
    page.selectbox(key="search_review_basis").select("Analyzed reviews")
    page.button(key="submit_search").click().run()
    assert not page.exception
    assert "analyze_result_reviews" not in {button.key for button in page.button}
    assert not any("Review analysis is optional" in caption.value for caption in page.caption)
    assert not any("Configure the documented local Ollama" in info.value for info in page.info)
    page.checkbox(key="show_review_coverage").check().run()
    assert not page.exception
    assert page.dataframe[0].value["Unique collected"].tolist() == [5]
