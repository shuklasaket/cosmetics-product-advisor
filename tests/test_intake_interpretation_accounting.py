"""Regression cases split by responsibility; shared fixtures retain one definition."""

import json
import sqlite3

import httpx
import pytest
from test_explanations import manifest
from test_intake_interpretation import response as response
from test_intake_interpretation import runner as runner

from repositories.model_usage import ModelUsageRepository, UsageStorageError
from schemas.intake import IntakeCandidate
from services.explanation_generation import ExplanationGenerationService
from services.intake import apply_candidate, reset_session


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
