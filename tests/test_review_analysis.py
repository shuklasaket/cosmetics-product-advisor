"""US-065: offline local-model boundaries, synthetic reviews, isolated stores."""

import json

import httpx
import pytest
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest
from test_review_import import sample, setup_database

from repositories.model_usage import ModelUsageRepository, UsageStorageError
from repositories.reviews import ReviewRepository
from schemas.reviews import ReviewSample
from schemas.settings import Settings
from services.review_analysis import OllamaAdapter, ReviewAnalysisService, input_bound, plan_reviews


def test_local_model_settings_and_endpoint_validation() -> None:
    configured = Settings(ollama_model="qwen3:4b")
    assert configured.ollama_endpoint == "http://127.0.0.1:11434"
    for endpoint in (
        "https://example.com",
        "http://localhost.evil.test:11434",
        "http://u:p@localhost",
        "http://127.0.0.1:11434/path",
    ):
        with pytest.raises(ValidationError):
            Settings(ollama_endpoint=endpoint)


def reviews(count=2, length=50):
    data = sample()
    template = data["reviews"][0]
    data["reviews"] = [
        {**template, "review_id": f"r-{i:03}", "text": f"Synthetic evidence {i}: " + "x" * length}
        for i in range(count)
    ]
    data["source_aggregates"][0]["source_total_count"] = None
    return ReviewSample.model_validate(data)


def service(tmp_path, handler, **settings):
    database, _ = setup_database(tmp_path)
    adapter = OllamaAdapter(
        Settings(ollama_model="qwen3:4b", **settings), transport=httpx.MockTransport(handler)
    )
    return ReviewAnalysisService(adapter, ModelUsageRepository(database)), database


def success(request, *, usage=True):
    body = json.loads(request.content)
    records = json.loads(body["messages"][1]["content"])
    assert "tools" not in body
    assert body["stream"] is False
    assert body["options"]["num_predict"] <= 1000
    assert body["options"]["num_ctx"] <= 32768
    result = {
        "done": True,
        "done_reason": "stop",
        "message": {
            "content": json.dumps(
                {
                    "findings": [
                        {
                            "review_id": r["review_id"],
                            "sentiment": "unknown",
                            "positive_aspects": [],
                            "negative_aspects": [],
                            "explicit_skin_types": [],
                        }
                        for r in records
                    ]
                }
            )
        },
    }
    if usage:
        result.update(prompt_eval_count=123, eval_count=45)
    return httpx.Response(200, json=result)


def test_sampling_is_deterministic_and_bounded():
    value = reviews(75)
    settings = Settings(ollama_model="qwen3:4b", review_context_tokens=32768)
    plan = plan_reviews(value, "synthetic-50ml", settings)
    reverse = value.model_copy(update={"reviews": tuple(reversed(value.reviews))})
    assert plan == plan_reviews(reverse, "synthetic-50ml", settings)
    assert plan.sampled_out_count == 15
    assert sum(map(len, plan.batches)) == 60
    assert all(len(batch) <= 20 for batch in plan.batches)
    assert all(
        input_bound(b, settings) + settings.review_output_tokens <= settings.review_context_tokens
        for b in plan.batches
    )


def test_six_call_budget_counts_unprocessed_reviews(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return success(request)

    runner, _ = service(tmp_path, handler, review_context_tokens=8192)
    run = runner.analyze(reviews(75, 1900), "synthetic-50ml")
    assert len(calls) == len(run.attempts) == 6
    assert run.status == "partial"
    assert run.plan.sampled_out_count == 15
    assert run.candidate_count + run.failed_count + run.unprocessed_count == 75
    assert run.truncated_count == 0


def test_ledger_records_each_call_without_payloads(tmp_path):
    runner, database = service(tmp_path, success)
    run = runner.analyze(reviews(), "synthetic-50ml")
    events = ModelUsageRepository(database).read(run.run_id)
    assert run.status == "candidates"
    assert events == run.attempts
    event = events[0]
    assert (event.input_tokens, event.output_tokens, event.token_provenance) == (
        123,
        45,
        "measured",
    )
    assert event.model_digest is None
    assert event.role == "review-evidence"
    assert event.protocol_version == "review-evidence-v1"
    assert event.run_id == run.run_id and event.product_id == "synthetic-50ml"
    assert event.duration_ms >= 0 and event.outcome == "candidate"
    assert "Synthetic evidence" not in event.model_dump_json()
    assert event.local_api_cost_usd == "0" and event.device_cost == "unmeasured"


def test_unknown_tokens_are_not_zero(tmp_path):
    runner, _ = service(tmp_path, lambda r: success(r, usage=False))
    event = runner.analyze(reviews(), "synthetic-50ml").attempts[0]
    assert event.input_tokens is event.output_tokens is None
    assert event.token_provenance == "unknown"


@pytest.mark.parametrize(
    "kind", ["timeout", "http", "invalid", "tool", "length", "foreign", "oversize"]
)
def test_failures_are_bounded_and_accounted(tmp_path, kind):
    calls = []

    def handler(request):
        calls.append(request)
        if kind == "timeout":
            raise httpx.ReadTimeout("private response text", request=request)
        if kind == "http":
            return httpx.Response(503, text="private response text")
        if kind == "oversize":
            return httpx.Response(200, content=b"x" * 131073)
        response = success(request).json()
        if kind == "invalid":
            response["message"]["content"] = "not json private response text"
        if kind == "tool":
            response["message"]["tool_calls"] = [{"function": {"name": "change_policy"}}]
        if kind == "length":
            response["done_reason"] = "length"
        if kind == "foreign":
            response["message"]["content"] = json.dumps({"findings": []})
        return httpx.Response(200, json=response)

    runner, database = service(tmp_path, handler)
    run = runner.analyze(reviews(), "synthetic-50ml")
    assert len(calls) == 1 and not run.candidates
    assert run.failed_count == 2
    assert "private response text" not in str(run)
    event = ModelUsageRepository(database).read(run.run_id)[0]
    assert event.outcome in {"timeout", "unavailable", "invalid_output"}


def test_no_dispatch_when_accounting_fails(tmp_path, monkeypatch):
    runner, _ = service(tmp_path, lambda _: pytest.fail("must not dispatch"))

    def fail(event):
        raise UsageStorageError("accounting unavailable")

    monkeypatch.setattr(runner.usage, "save", fail)
    run = runner.analyze(reviews(), "synthetic-50ml")
    assert run.status == "accounting_unavailable" and run.submitted_count == 0


def test_cancelled_and_late_results_are_discarded(tmp_path):
    state = {"cancelled": False}

    def handler(request):
        state["cancelled"] = True
        return success(request)

    runner, _ = service(tmp_path, handler)
    run = runner.analyze(reviews(), "synthetic-50ml", cancelled=lambda: state["cancelled"])
    assert run.status == "cancelled" and not run.candidates
    assert run.attempts[0].outcome == "cancelled"


def test_health_only_accepts_installed_model_and_never_follows_redirects():
    for response, expected in [
        (httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]}), "available"),
        (httpx.Response(200, json={"models": []}), "unavailable"),
        (httpx.Response(302, headers={"Location": "https://example.com"}), "unavailable"),
    ]:
        adapter = OllamaAdapter(
            Settings(ollama_model="qwen3:4b"),
            transport=httpx.MockTransport(lambda _, response=response: response),
        )
        assert adapter.health() == expected
    assert OllamaAdapter(Settings()).health() == "unconfigured"


def test_raw_reviews_remain_visible_without_model(tmp_path):
    database, _ = setup_database(tmp_path)
    ReviewRepository(database).replace(ReviewSample.model_validate(sample()))
    script = f"""
from pathlib import Path
from schemas.settings import Settings
from ui.review_analysis import render_reviews
render_reviews("synthetic-50ml", Settings(database_path=Path({str(database)!r})))
"""
    app = AppTest.from_string(script).run()
    assert not app.exception
    assert any("analysis unavailable" in i.value.lower() for i in app.info)
    assert any("absorbs smoothly" in text.value for text in app.text)
    assert any("https://example.test/reviews" in text.value for text in app.text)


def test_inference_limits_load_from_environment(monkeypatch):
    monkeypatch.setenv("ADVISOR_REVIEW_CONTEXT_TOKENS", "8192")
    monkeypatch.setenv("ADVISOR_REVIEW_OUTPUT_TOKENS", "900")
    monkeypatch.setenv("ADVISOR_REVIEW_TIMEOUT_SECONDS", "30")
    assert Settings().review_output_tokens == 900


def test_duplicate_and_context_exclusions_are_explicit():
    value = reviews(3, 1900)
    duplicate = value.reviews[0].model_copy(update={"review_id": "copy"})
    value = value.model_copy(update={"reviews": (*value.reviews, duplicate)})
    plan = plan_reviews(value, "synthetic-50ml", Settings(review_context_tokens=4096))
    assert plan.duplicate_count == 1 and plan.unique_count == 3
    assert plan.oversized_count == 3 and plan.batches == ()


def test_deadline_discards_late_candidate(tmp_path):
    now = [0.0]

    def handler(request):
        now[0] = 301.0
        return success(request)

    runner, _ = service(tmp_path, handler)
    runner.clock = lambda: now[0]
    run = runner.analyze(reviews(), "synthetic-50ml")
    assert run.status == "deadline" and not run.candidates
    assert run.attempts[0].outcome == "deadline"


def test_terminal_write_failure_retains_started_attempt(tmp_path, monkeypatch):
    runner, database = service(tmp_path, success)
    save = runner.usage.save

    def fail_terminal(event):
        if event.outcome != "started":
            raise UsageStorageError("unavailable")
        save(event)

    monkeypatch.setattr(runner.usage, "save", fail_terminal)
    run = runner.analyze(reviews(), "synthetic-50ml")
    assert run.status == "accounting_unavailable" and not run.candidates
    stored = ModelUsageRepository(database).read(run.run_id)
    assert stored[0].outcome == "started" and stored[0].output_tokens is None


def test_v4_upgrade_preserves_reviews_and_creates_backup(tmp_path):
    from repositories.catalog import connection, migrate

    database, _ = setup_database(tmp_path)
    value = ReviewSample.model_validate(sample())
    ReviewRepository(database).replace(value)
    with connection(database) as con:
        con.execute("DROP TABLE local_preferences")
        con.execute("DROP TABLE controller_events")
        con.execute("DROP TABLE ranking_audits")
        con.execute("DROP TABLE review_extractions")
        con.execute("DROP TABLE model_attempts")
        con.execute("PRAGMA user_version = 4")
    backup = migrate(database)
    assert backup is not None and backup.exists()
    assert ReviewRepository(database).read() == value
    assert ModelUsageRepository(database).read("absent") == ()


def test_unavailable_model_keeps_raw_reviews_on_explicit_extraction(tmp_path, monkeypatch):
    database, _ = setup_database(tmp_path)
    ReviewRepository(database).replace(ReviewSample.model_validate(sample()))
    calls = []

    def unavailable(self, path, body, timeout):
        calls.append(path)
        raise httpx.ConnectError("private model error")

    monkeypatch.setattr(OllamaAdapter, "request", unavailable)
    script = f"""
from pathlib import Path
from schemas.settings import Settings
from ui.review_analysis import render_reviews
settings = Settings(database_path=Path({str(database)!r}), ollama_model="qwen3:4b")
render_reviews("synthetic-50ml", settings)
"""
    app = AppTest.from_string(script).run()
    assert not app.exception and not calls
    app.button(key="review_analyze_synthetic-50ml").click().run()
    assert not app.exception and calls == ["/api/tags", "/api/chat"]
    assert any("absorbs smoothly" in t.value for t in app.text)
    assert any("analysis unavailable" in i.value.lower() for i in app.info)
    assert not any("private model error" in i.value for i in app.info)


def test_deadline_expiring_during_reservation_prevents_dispatch(tmp_path, monkeypatch):
    runner, database = service(tmp_path, lambda _: pytest.fail("deadline expired"))
    now = [0.0]
    runner.clock = lambda: now[0]
    save = runner.usage.save

    def slow_save(event):
        save(event)
        now[0] = 301.0

    monkeypatch.setattr(runner.usage, "save", slow_save)
    run = runner.analyze(reviews(), "synthetic-50ml")
    assert run.submitted_count == 0 and run.status == "deadline"
    assert ModelUsageRepository(database).read(run.run_id)[0].dispatch_status == "not_dispatched"
