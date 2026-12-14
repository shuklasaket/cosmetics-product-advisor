"""US-087 synthetic bounded loopback interpretation and durable privacy checks."""

import json
import sqlite3

import httpx
import pytest
from test_review_import import setup_database

from repositories.model_usage import ModelUsageRepository
from schemas.settings import Settings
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
