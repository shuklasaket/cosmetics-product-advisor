"""Synthetic worker checks: real controller, isolated stores, no Streamlit thread access."""

import json
import sqlite3
from threading import Event

import httpx
import pytest
from test_controller_integration import prepare, response
from test_personal_exclusions import rules

from services.conversation_worker import ConversationWorker


def turns(req):
    if req.url.path != "/api/chat":
        return response(req)
    body = json.loads(req.content)
    if body["format"]["title"] != "IntakeCandidate":
        return response(req)
    text = body["messages"][1]["content"]
    # Response fixture is a controlled boundary, never a substitute for business logic.
    if "My maximum" in text:
        candidate = {"budget_inr": "INR 800"}
    elif "600.25" in text:
        candidate = {"budget_inr": "600.25"}
    elif "cheaper" in text:
        candidate = {}
    else:
        candidate = {"category": "sunscreen", "skin_type": "oily"}
    data = response(req).json()
    data["message"]["content"] = json.dumps(candidate)
    return httpx.Response(200, json=data)


def test_clarify_cheaper_correction_and_rerender_never_redispatch(tmp_path):
    runner, _, _, _ = prepare(tmp_path, handler=turns)
    worker = ConversationWorker(
        runner.settings, controller_factory=lambda s, cb: runner_with(runner, cb)
    )
    worker.submit("I need sunscreen for oily skin.", rules())
    assert worker.wait(5)
    first = worker.snapshot()
    assert first.result.status == "awaiting_input"
    assert first.result.intake.questions == ("budget_inr",)
    worker.submit("My maximum is INR 800", rules())
    assert worker.wait(5)
    before = worker.snapshot().result
    assert before.ranking and before.intake.requirements.budget_paise == 80000
    assert worker.snapshot().result == before
    worker.submit("Show cheaper options", rules())
    assert worker.snapshot().result is None
    assert worker.wait(5)
    assert worker.snapshot().result.intake.questions == ("budget_inr",)
    worker.submit("600.25", rules())
    assert worker.wait(5)
    current = worker.snapshot().result
    assert current.request_version == 4
    assert current.intake.requirements.budget_paise == 60025
    assert current.intake.requirements.category == "sunscreen"
    assert current.intake.requirements.skin_type == "oily"


def runner_with(runner, callback):
    from services.recommendation_controller import RecommendationController

    return RecommendationController(
        runner.settings, transport=runner.transport, now=runner.now, on_event=callback
    )


def test_cancel_reset_and_late_output_are_immediate_and_private(tmp_path):
    entered, release = Event(), Event()

    def blocked(req):
        entered.set()
        assert release.wait(5)
        return response(req)

    runner, _, _, _ = prepare(tmp_path, handler=blocked)
    worker = ConversationWorker(
        runner.settings, controller_factory=lambda s, cb: runner_with(runner, cb)
    )
    worker.submit("sunscreen oily INR 800 PRIVATE_SENTINEL", rules())
    assert entered.wait(5)
    assert worker.snapshot().events[-1].stage == "started"
    worker.cancel()
    assert worker.snapshot().status == "cancelled"
    assert worker.snapshot().result is None
    worker.reset()
    assert worker.snapshot().status == "idle"
    assert worker.session.draft.category is None
    assert not worker.turns and not worker.snapshot().events
    release.set()
    assert worker.wait(5)
    assert worker.snapshot().result is None
    assert "PRIVATE_SENTINEL" not in repr(worker)


def test_corrections_queue_only_latest_and_use_one_worker(tmp_path):
    entered, release = Event(), Event()
    calls = []

    def blocked(req):
        if req.url.path == "/api/chat":
            calls.append(req)
            if len(calls) == 1:
                entered.set()
                assert release.wait(5)
        return turns(req)

    runner, _, _, _ = prepare(tmp_path, handler=blocked)
    worker = ConversationWorker(
        runner.settings, controller_factory=lambda s, cb: runner_with(runner, cb)
    )
    worker.submit("I need sunscreen for oily skin", rules())
    assert entered.wait(5)
    for _ in range(20):
        worker.submit("I need sunscreen for oily skin", rules())
    assert len(calls) == 1
    assert worker.snapshot().status == "queued"
    release.set()
    assert worker.wait(5)
    assert len(calls) == 2
    assert worker.snapshot().result.request_version == 21
    assert len(worker.turns) <= 12


def test_worker_reset_removes_private_turn_draft_and_results_from_session(tmp_path, caplog):
    runner, database, _, _ = prepare(tmp_path)
    worker = ConversationWorker(
        runner.settings, controller_factory=lambda s, cb: runner_with(runner, cb)
    )
    worker.submit("sunscreen oily INR 800 PRIVATE_SENTINEL_889", rules())
    assert worker.wait(5)
    worker.reset()
    assert not worker.turns and worker.session.draft.category is None
    assert worker.snapshot().result is None and not worker.snapshot().events
    with sqlite3.connect(database) as con:
        content = "\n".join(con.iterdump())
    assert "PRIVATE_SENTINEL_889" not in content + caplog.text


def test_worker_exception_is_sanitized_and_sessions_are_independent(tmp_path, caplog):
    runner, _, _, _ = prepare(tmp_path)

    def fail(settings, callback):
        raise RuntimeError("PRIVATE_SENTINEL_889")

    worker = ConversationWorker(runner.settings, controller_factory=fail)
    other = ConversationWorker(runner.settings)
    worker.submit("private turn", rules())
    assert worker.wait(5)
    assert worker.snapshot().status == "failed" and worker.snapshot().error == "unavailable"
    assert worker.snapshot().result is None
    assert other.snapshot().status == "idle" and not other.turns
    assert "PRIVATE_SENTINEL_889" not in caplog.text + repr(worker.snapshot())


@pytest.mark.parametrize("text", ["", "  ", "x" * 2049, "अ" * 700])
def test_invalid_or_multibyte_oversize_input_never_starts_worker(tmp_path, text):
    runner, _, _, _ = prepare(tmp_path)
    worker = ConversationWorker(runner.settings)
    with pytest.raises(ValueError):
        worker.submit(text, rules())
    assert worker.snapshot().status == "idle"
    assert worker.session.request_version == 0 and not worker.turns
