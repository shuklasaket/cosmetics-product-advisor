"""US-082 synthetic whole-shortlist model boundary; no live quality claims."""

import json

import httpx
import pytest
from test_explanations import candidate, manifest
from test_review_import import setup_database

from repositories.model_usage import ModelUsageRepository
from schemas.settings import Settings
from services.explanation_generation import ExplanationGenerationService, model_manifest
from services.review_analysis import OllamaAdapter


def runner(tmp_path, handler, **settings):
    database, _ = setup_database(tmp_path)
    adapter = OllamaAdapter(
        Settings(ollama_model="qwen3:4b", **settings), transport=httpx.MockTransport(handler)
    )
    return ExplanationGenerationService(adapter, ModelUsageRepository(database)), database


def response(value):
    return httpx.Response(
        200,
        json={
            "done": True,
            "done_reason": "stop",
            "model": "qwen3:4b",
            "prompt_eval_count": 120,
            "eval_count": 80,
            "message": {"content": json.dumps(candidate(value))},
        },
    )


@pytest.mark.parametrize("count", [1, 3])
def test_ac1_selected_only_structured_dispatch_and_validated_result(tmp_path, count):
    value, ranking = manifest(count)
    calls = []

    def handler(req):
        body = json.loads(req.content)
        calls.append(body)
        assert req.url == "http://127.0.0.1:11434/api/chat"
        assert body["stream"] is body["think"] is False
        assert "tools" not in body
        assert body["format"]["properties"]["products"]
        assert body["options"]["num_predict"] == 1500
        data = json.loads(body["messages"][1]["content"])
        assert data == json.loads(json.dumps(model_manifest(value)))
        return response(value)

    service, database = runner(tmp_path, handler)
    run = service.generate(value)
    assert len(calls) == len(run.attempts) == 1
    assert run.status == "validated" and run.result.status == "validated"
    assert tuple(p.facts.product_id for p in run.result.products) == tuple(
        p.product_id for p in ranking.shortlist
    )
    assert ModelUsageRepository(database).read(run.run_id) == run.attempts
    event = run.attempts[0]
    assert event.role == "explanation-and-citation"
    assert event.protocol_version == "explanation-claims-v1"
    assert (event.input_tokens, event.output_tokens, event.token_provenance) == (
        120,
        80,
        "measured",
    )


@pytest.mark.parametrize("case", ["empty", "unconfigured", "input_limit", "calls", "tokens"])
def test_ac1_no_dispatch_when_unavailable_or_outside_bounds(tmp_path, case):
    value, _ = manifest(0 if case == "empty" else 1)
    calls = []
    service, database = runner(
        tmp_path,
        lambda r: calls.append(r),
        **({"explanation_context_tokens": 4096} if case == "input_limit" else {}),
    )
    if case == "unconfigured":
        service.adapter = OllamaAdapter(
            Settings(), transport=httpx.MockTransport(lambda r: calls.append(r))
        )
    kwargs = (
        {"remaining_calls": 0}
        if case == "calls"
        else {"remaining_output_tokens": 0}
        if case == "tokens"
        else {}
    )
    run = service.generate(value, **kwargs)
    assert not calls and not run.attempts
    assert run.status == {"calls": "budget", "tokens": "budget"}.get(case, case)
    assert run.result.status == "fallback"
    assert ModelUsageRepository(database).read(run.run_id) == ()


@pytest.mark.parametrize(
    "failure",
    [
        "json",
        "foreign",
        "option_id",
        "price",
        "tool",
        "length",
        "incomplete",
        "content",
        "oversize",
        "http",
        "timeout",
        "model",
        "token_overrun",
    ],
)
def test_ac2_failure_keeps_facts_and_bounded_repair(tmp_path, failure):
    from services.explanations import explain

    value, _ = manifest()
    calls = []

    def handler(req):
        calls.append(req)
        if failure == "http":
            return httpx.Response(503, text="PRIVATE_SENTINEL")
        if failure == "timeout":
            raise httpx.ReadTimeout("PRIVATE_SENTINEL", request=req)
        if failure == "oversize":
            return httpx.Response(200, content=b"x" * 131073)
        envelope = json.loads(response(value).content)
        choices = candidate(value)
        if failure == "foreign":
            choices["products"][0]["product_id"] = "foreign"
        if failure == "option_id":
            choices["products"][0]["option_ids"][0] = 999
        if failure == "price":
            choices["products"][0]["price_paise"] = 0
        envelope["message"]["content"] = json.dumps(choices)
        if failure == "json":
            envelope["message"]["content"] = "PRIVATE_SENTINEL"
        if failure == "tool":
            envelope["message"]["tool_calls"] = [{"name": "PRIVATE_SENTINEL"}]
        if failure == "length":
            envelope["done_reason"] = "length"
        if failure == "incomplete":
            envelope["done"] = False
        if failure == "content":
            envelope["message"]["content"] = {"PRIVATE_SENTINEL": 1}
        if failure == "model":
            envelope["model"] = "unexpected"
        if failure == "token_overrun":
            envelope["eval_count"] = 1501
        return httpx.Response(200, json=envelope)

    service, database = runner(tmp_path, handler)
    run = service.generate(value, authorize_repair=True)
    expected = 1 if failure in {"http", "timeout"} else 2
    assert len(calls) == len(run.attempts) == expected
    assert run.result.status == "fallback"
    assert run.result.products == explain(value).products
    assert "unavailable" in run.result.generation_status.lower()
    assert ModelUsageRepository(database).read(run.run_id) == run.attempts
    assert "PRIVATE_SENTINEL" not in "".join(e.model_dump_json() for e in run.attempts)


def test_ac2_repair_uses_fresh_fixed_instructions_not_invalid_output(tmp_path):
    value, _ = manifest()
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        if len(calls) == 1:
            return httpx.Response(
                200, json={"done": True, "message": {"content": "PRIVATE_SENTINEL"}}
            )
        return response(value)

    service, _ = runner(tmp_path, handler)
    run = service.generate(value, authorize_repair=True)
    assert run.status == "validated" and len(calls) == 2
    assert [e.repair for e in run.attempts] == [False, True]
    assert [e.outcome for e in run.attempts] == ["invalid_output", "validated"]
    assert "Validation failed" in calls[1]["messages"][0]["content"]
    assert "PRIVATE_SENTINEL" not in json.dumps(calls[1])
    assert calls[0]["messages"][1] == calls[1]["messages"][1]


@pytest.mark.parametrize(
    "kwargs,expected,output",
    [
        ({}, 1, 1500),
        ({"authorize_repair": True, "remaining_calls": 1}, 1, 1500),
        (
            {"authorize_repair": True, "remaining_calls": 100, "remaining_output_tokens": 1700},
            2,
            200,
        ),
    ],
)
def test_ac2_stricter_shared_limits_and_no_implicit_repair(tmp_path, kwargs, expected, output):
    value, _ = manifest()
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        return httpx.Response(200, json={"done": True, "message": {"content": "{}"}})

    service, _ = runner(tmp_path, handler)
    run = service.generate(value, **kwargs)
    assert len(run.attempts) == len(calls) == expected
    assert calls[-1]["options"]["num_predict"] == output
    assert run.result.status == "fallback"


@pytest.mark.parametrize("phase", ["before", "during", "repair", "storage"])
@pytest.mark.parametrize("reason", ["cancelled", "deadline"])
def test_ac3_cancellation_and_deadline_prevent_late_publication(tmp_path, phase, reason):
    value, _ = manifest()
    state = {"cancelled": False, "now": 0.0}

    def stop():
        state["cancelled"] = True
        state["now"] = 20.0

    calls = []

    def handler(req):
        calls.append(req)
        if phase in {"during", "repair"}:
            stop()
        return (
            httpx.Response(200, json={"done": True, "message": {"content": "{}"}})
            if phase == "repair"
            else response(value)
        )

    service, _ = runner(tmp_path, handler)
    service.clock = lambda: state["now"]
    original = service.usage.save

    def save(event):
        original(event)
        if phase == "storage" and event.dispatch_status == "dispatched":
            stop()

    service.usage.save = save
    if phase == "before":
        stop()
    run = service.generate(
        value,
        authorize_repair=True,
        deadline=10 if reason == "deadline" else 100,
        cancelled=lambda: state["cancelled"] if reason == "cancelled" else False,
    )
    assert run.status == reason and run.result.status == "fallback"
    assert len(calls) == (0 if phase == "before" else 1)
    if phase in {"during", "repair"}:
        assert run.attempts[0].outcome == reason
