"""US-087 synthetic bounded loopback interpretation and durable privacy checks."""

import json
import sqlite3

import httpx
import pytest
from test_explanations import manifest
from test_review_import import setup_database

from repositories.model_usage import ModelUsageRepository, UsageStorageError
from schemas.intake import IntakeCandidate
from schemas.settings import Settings
from services.explanation_generation import ExplanationGenerationService
from services.intake import apply_candidate, reset_session
from services.intake_interpretation import IntakeService
from services.review_analysis import OllamaAdapter


def runner(tmp_path, handler, **settings):
    database, _ = setup_database(tmp_path)
    adapter = OllamaAdapter(
        Settings(ollama_model="qwen3:4b", **settings), transport=httpx.MockTransport(handler)
    )
    return IntakeService(adapter, ModelUsageRepository(database)), database


def response(candidate):
    return httpx.Response(
        200,
        json={
            "done": True,
            "done_reason": "stop",
            "model": "qwen3:4b",
            "prompt_eval_count": 100,
            "eval_count": 50,
            "message": {"content": json.dumps(candidate)},
        },
    )


def test_ac3_fixed_quote_dispatch_then_python_validation(tmp_path):
    calls = []

    def handler(req):
        body = json.loads(req.content)
        calls.append(body)
        assert req.url == "http://127.0.0.1:11434/api/chat"
        assert "tools" not in body and "tool_choice" not in body
        assert body["stream"] is body["think"] is False
        assert body["format"]["additionalProperties"] is False
        assert body["options"]["num_predict"] <= 600
        return response({"category": "sunscreen", "skin_type": "oily", "budget_inr": "800"})

    service, database = runner(tmp_path, handler)
    run = service.interpret("sunscreen oily 800")
    assert run.result.status == "ready"
    assert run.result.requirements.budget_paise == 80000
    assert len(calls) == len(run.attempts) == 1
    assert run.attempts[0].outcome == "validated"
    assert run.attempts[0].role == "intake-and-clarification"
    assert ModelUsageRepository(database).read(run.run_id) == run.attempts


def test_invented_budget_digit_requires_bounded_exact_repair_and_legacy_usage_reads(tmp_path):
    attempts = []

    def handler(req):
        attempts.append(req)
        return response(
            {
                "category": "sunscreen",
                "skin_type": "normal",
                "budget_inr": "1201" if len(attempts) == 1 else "INR 1200",
            }
        )

    service, database = runner(tmp_path, handler)
    run = service.interpret(
        "I need sunscreen for normal skin. My maximum is INR 1200.", authorize_repair=True
    )
    assert [a.outcome for a in run.attempts] == ["invalid_output", "validated"]
    assert run.result.requirements.budget_paise == 120000
    assert len(attempts) == 2
    assert all(a.prompt_version == "intake-extraction-v2" for a in run.attempts)
    legacy = run.attempts[0].model_copy(update={"prompt_version": "intake-extraction-v1"})
    ledger = ModelUsageRepository(database)
    ledger.save(legacy)
    assert ledger.read(run.run_id)[0] == legacy


def test_ac4_cancel_during_call_denies_late_publication_and_repair(tmp_path):
    cancelled = False
    calls = []

    def handler(req):
        nonlocal cancelled
        calls.append(req)
        cancelled = True
        return response({"category": "sunscreen", "skin_type": "oily", "budget_inr": "800"})

    service, _ = runner(tmp_path, handler)
    run = service.interpret(
        "sunscreen oily 800", cancelled=lambda: cancelled, authorize_repair=True
    )
    assert run.result.status == "cancelled"
    assert run.result.requirements is None
    assert run.result.session.request_version == 1
    assert len(calls) == 1
    assert run.attempts[0].outcome == "cancelled"


@pytest.mark.parametrize(
    "failure",
    [
        "json",
        "schema",
        "invented",
        "tool",
        "length",
        "incomplete",
        "content",
        "model",
        "token_overrun",
        "oversize",
        "http",
        "timeout",
        "ungrounded",
    ],
)
def test_ac3_invalid_or_unavailable_output_has_one_authorized_repair_only(tmp_path, failure):
    calls = []

    def handler(req):
        calls.append(req)
        if failure == "http":
            return httpx.Response(503, text="PRIVATE_SENTINEL")
        if failure == "timeout":
            raise httpx.ReadTimeout("PRIVATE_SENTINEL", request=req)
        if failure == "oversize":
            return httpx.Response(200, content=b"x" * 131073)
        data = json.loads(
            response({"category": "sunscreen", "skin_type": "oily", "budget_inr": "800"}).content
        )
        if failure == "json":
            data["message"]["content"] = "PRIVATE_SENTINEL"
        if failure == "schema":
            data["message"]["content"] = json.dumps({"tools": "PRIVATE_SENTINEL"})
        if failure == "invented":
            data["message"]["content"] = json.dumps({"category": "PRIVATE_SENTINEL"})
        if failure == "tool":
            data["message"]["tool_calls"] = [{"name": "PRIVATE_SENTINEL"}]
        if failure == "length":
            data["done_reason"] = "length"
        if failure == "incomplete":
            data["done"] = False
        if failure == "content":
            data["message"]["content"] = {}
        if failure == "model":
            data["model"] = "different"
        if failure == "token_overrun":
            data["eval_count"] = 601
        if failure == "ungrounded":
            data["message"]["content"] = json.dumps({"budget_inr": "700"})
        return httpx.Response(200, json=data)

    service, database = runner(tmp_path, handler)
    run = service.interpret("sunscreen oily 800 PRIVATE_SENTINEL", authorize_repair=True)
    expected = 1 if failure in {"http", "timeout"} else 2
    assert len(calls) == len(run.attempts) == expected
    assert run.result.status == {"http": "unavailable", "timeout": "timeout"}.get(
        failure, "invalid_output"
    )
    assert run.result.requirements is None
    assert [a.repair for a in run.attempts] == ([False] if expected == 1 else [False, True])
    assert "PRIVATE_SENTINEL" not in repr(run)
    with sqlite3.connect(database) as con:
        stored = str(con.execute("SELECT payload FROM model_attempts").fetchall())
    assert "PRIVATE_SENTINEL" not in stored and "sunscreen" not in stored


@pytest.mark.parametrize("authorize", [False, True])
def test_ac3_repair_requires_authorization_and_omits_bad_output(tmp_path, authorize):
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        return response({"tools": "PRIVATE_OUTPUT"} if len(calls) == 1 else {"budget_inr": "600"})

    service, _ = runner(tmp_path, handler)
    run = service.interpret("600", authorize_repair=authorize)
    assert len(calls) == (2 if authorize else 1)
    assert run.result.status == ("awaiting_input" if authorize else "invalid_output")
    assert all("PRIVATE_OUTPUT" not in json.dumps(body) for body in calls)
    assert run.result.session.request_version == 1


@pytest.mark.parametrize(
    "case",
    ["empty", "oversize", "calls", "tokens", "cancel", "deadline", "unconfigured", "context"],
)
def test_ac3_no_dispatch_outside_bounds(tmp_path, case):
    calls = []
    service, _ = runner(
        tmp_path,
        lambda r: calls.append(r),
        **({"intake_context_tokens": 4096} if case == "context" else {}),
    )
    if case == "unconfigured":
        service.adapter = OllamaAdapter(
            Settings(), transport=httpx.MockTransport(lambda r: calls.append(r))
        )
    kwargs = {
        "calls": {"remaining_calls": 0},
        "tokens": {"remaining_output_tokens": 0},
        "cancel": {"cancelled": lambda: True},
        "deadline": {"deadline": 0},
    }.get(case, {})
    text = "" if case == "empty" else "x" * 2049 if case == "oversize" else "800"
    run = service.interpret(text, **kwargs)
    assert not calls and not run.attempts and run.result.requirements is None
    assert run.result.status == {
        "empty": "input_limit",
        "oversize": "input_limit",
        "calls": "budget",
        "tokens": "budget",
        "cancel": "cancelled",
        "deadline": "deadline",
        "context": "input_limit",
    }.get(case, case)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"remaining_calls": True},
        {"remaining_output_tokens": -1},
        {"remaining_calls": 1.5},
        {"deadline": float("nan")},
        {"deadline": float("inf")},
        {"deadline": True},
        {"deadline": "oops"},
        {"authorize_repair": "yes"},
    ],
)
def test_ac3_invalid_trusted_limits_rejected(tmp_path, kwargs):
    service, _ = runner(tmp_path, lambda r: pytest.fail("must not dispatch"))
    with pytest.raises(ValueError):
        service.interpret("800", **kwargs)


def test_ac3_stricter_settings_and_remaining_allowances(tmp_path):
    outputs = []

    def handler(req):
        outputs.append(json.loads(req.content)["options"]["num_predict"])
        return response({"budget_inr": "800"}) if len(outputs) == 2 else response({"bad": True})

    service, _ = runner(tmp_path, handler, intake_output_tokens=70, intake_timeout_seconds=1)
    run = service.interpret("800", authorize_repair=True, remaining_output_tokens=120)
    assert outputs == [70, 50] and run.result.status == "awaiting_input"
    outputs.clear()
    run = service.interpret("800", authorize_repair=True, remaining_calls=1)
    assert outputs == [70] and run.result.status == "invalid_output"


@pytest.mark.parametrize("phase", ["reserve", "terminal", "post_terminal"])
def test_ac4_accounting_failure_or_cancellation_stops_publication(tmp_path, phase):
    calls = []
    service, database = runner(
        tmp_path, lambda r: calls.append(r) or response({"budget_inr": "800"})
    )
    original = service.usage.save
    saved = []

    def save(event):
        saved.append(event)
        if (phase == "reserve" and len(saved) == 1) or (phase == "terminal" and len(saved) == 2):
            raise UsageStorageError("Sanitized failure.")
        original(event)

    service.usage.save = save
    run = service.interpret("800", cancelled=lambda: phase == "post_terminal" and len(saved) == 2)
    assert run.result.status == (
        "cancelled" if phase == "post_terminal" else "accounting_unavailable"
    )
    assert len(calls) == (0 if phase == "reserve" else 1)
    assert run.result.requirements is None
    if phase == "terminal":
        assert ModelUsageRepository(database).read(run.run_id)[0].outcome == "started"


def test_ac4_cancel_after_reservation_records_not_dispatched(tmp_path):
    service, database = runner(tmp_path, lambda r: pytest.fail("must not dispatch"))
    reserved = []
    original = service.usage.save

    def save(event):
        reserved.append(event)
        original(event)

    service.usage.save = save
    run = service.interpret("800", cancelled=lambda: bool(reserved))
    assert run.result.status == "cancelled"
    stored = ModelUsageRepository(database).read(run.run_id)
    assert stored[0].outcome == "cancelled" and stored[0].dispatch_status == "not_dispatched"
    assert not run.attempts


@pytest.mark.parametrize("mode", ["deadline", "timeout", "superseded"])
def test_ac4_elapsed_or_superseded_work_cannot_publish(tmp_path, mode):
    now = [10.0]
    previous = apply_candidate(
        "sunscreen oily 800",
        IntakeCandidate(category="sunscreen", skin_type="oily", budget_inr="800"),
    ).session
    current_version = [previous.request_version + 1]

    def handler(req):
        now[0] = 100
        current_version[0] = reset_session(previous).request_version + 1
        return response({"budget_inr": "600"})

    service, _ = runner(tmp_path, handler)
    service.clock = lambda: now[0]
    run = service.interpret(
        "600",
        session=previous,
        deadline=20 if mode == "deadline" else None,
        cancelled=lambda: (
            mode == "superseded" and current_version[0] != previous.request_version + 1
        ),
    )
    assert (
        run.result.status
        == {"deadline": "deadline", "timeout": "timeout", "superseded": "cancelled"}[mode]
    )
    assert run.result.requirements is None
    assert run.result.session.draft == previous.draft
    assert len(run.attempts) == 1


@pytest.mark.parametrize(
    "usage",
    [
        {},
        {"eval_count": 10},
        {"prompt_eval_count": 20},
        {"eval_count": True, "prompt_eval_count": -1},
    ],
)
def test_ac4_nullable_usage_is_truthful(tmp_path, usage):
    def handler(req):
        data = json.loads(response({"budget_inr": "800"}).content)
        data.pop("eval_count")
        data.pop("prompt_eval_count")
        data.update(usage)
        return httpx.Response(200, json=data)

    service, _ = runner(tmp_path, handler)
    run = service.interpret("800")
    event = run.attempts[0]
    assert event.token_provenance == (
        "partial" if usage and True not in usage.values() else "unknown"
    )
    assert event.local_api_cost_usd == "0" and event.device_cost == "unmeasured"


def test_ac4_session_not_sent_to_model_and_no_private_data_in_usage(tmp_path, caplog):
    private = "PRIVATE_EXCLUSION_SENTINEL"
    previous = apply_candidate(
        f"sunscreen oily 800 avoid {private}",
        IntakeCandidate(
            category="sunscreen", skin_type="oily", budget_inr="800", exclusions=(private,)
        ),
    ).session
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        return response({"budget_inr": "600"})

    service, database = runner(tmp_path, handler)
    run = service.interpret("600", session=previous)
    assert run.result.requirements.exclusions == (private,)
    assert private not in json.dumps(calls)
    assert private not in caplog.text
    with sqlite3.connect(database) as con:
        values = str(con.execute("SELECT payload FROM model_attempts").fetchall())
    assert private not in values and '"600"' not in values
    assert "sunscreen" not in values and "oily" not in values


def test_ac4_previous_review_and_explanation_usage_remains_readable(tmp_path):
    from schemas.explanation_generation import ExplanationAttempt
    from schemas.review_analysis import ModelAttempt

    service, database = runner(tmp_path, lambda r: response({"budget_inr": "800"}))
    review = ModelAttempt(
        attempt_id="old-review",
        run_id="old",
        product_id="p1",
        sample_id="s1",
        batch_index=0,
        model="qwen3:4b",
        started_at="2026-12-05T00:00:00Z",
        duration_ms=1,
        outcome="candidate",
    )
    repo = ModelUsageRepository(database)
    repo.save(review)
    explanation = ExplanationAttempt(
        attempt_id="old-explanation",
        run_id="legacy-explanation",
        model="qwen3:4b",
        started_at="2026-12-05T00:00:00Z",
        duration_ms=1,
        outcome="validated",
        prompt_version="explanation-selection-v1",
    )
    repo.save(explanation)
    value, _ = manifest(0)
    empty = ExplanationGenerationService(service.adapter, repo).generate(value)
    run = service.interpret("800")
    assert repo.read("old") == (review,)
    assert repo.read("legacy-explanation") == (explanation,)
    assert empty.status == "empty" and repo.read(empty.run_id) == ()
    assert repo.read(run.run_id) == run.attempts


def test_ac3_invalid_unicode_never_dispatches(tmp_path):
    service, _ = runner(tmp_path, lambda r: pytest.fail("must not dispatch"))
    assert service.interpret("\ud800PRIVATE").result.status == "input_limit"
