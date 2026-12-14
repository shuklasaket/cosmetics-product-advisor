"""Regression cases split by responsibility; shared fixtures retain one definition."""

import json
import sqlite3

import httpx
import pytest
from test_controller import ready
from test_controller_integration import prepare as prepare
from test_controller_integration import response as response
from test_personal_exclusions import rules
from test_ranking_eligibility import NOW, request

from repositories.controller_events import ControllerEventRepository
from repositories.model_usage import ModelUsageRepository
from repositories.reviews import ReviewRepository
from schemas.controller import ROLES, IntakeView, RoleLimit, RunLimits
from schemas.ranking_scores import ReviewScoringEvidence
from services.ranking_scores import rank_products
from services.run_control import RunSignal


@pytest.mark.parametrize("stage", ROLES)
def test_cancel_before_each_stage_starts_no_new_work(tmp_path, stage):
    signal = RunSignal(1)

    def event(e):
        if e.role == stage and e.stage == "started":
            signal.cancel()

    runner, _, _, _ = prepare(tmp_path, on_event=event)
    result = runner.run(ready(), signal, rules=rules())
    assert not result.withheld_products and not result.verification_products
    assert result.status == "cancelled" and result.events[-1].error == "cancelled"
    assert result.events[-1].role == stage and signal.result is None


@pytest.mark.parametrize("limit", ["models", "tokens", "role", "deadline", "tools"])
def test_stricter_nested_limits_stop_dispatch(tmp_path, limit):
    clock = [0.0]
    dispatched = []

    def handler(req):
        if req.url.path == "/api/chat":
            dispatched.append(req)
            if limit == "deadline":
                clock[0] = 300
        return response(req)

    runner, database, _, _ = prepare(
        tmp_path, review_count=60, length=1000, handler=handler, clock=lambda: clock[0]
    )
    limits = {
        "models": RunLimits(model_calls=3),
        "tokens": RunLimits(output_tokens=1000),
        "role": RunLimits(roles=(RoleLimit(role=ROLES[2], models=1),)),
        "deadline": RunLimits(),
        "tools": RunLimits(tools=2),
    }[limit]
    result = runner.run(ready(), RunSignal(1), rules=rules(), limits=limits)
    assert not result.withheld_products and not result.verification_products
    assert result.status == "failed" and result.ranking is None
    assert result.error == ("deadline" if limit == "deadline" else "limit")
    assert (
        result.counts.model_calls
        == len(dispatched)
        <= {"models": 3, "tokens": 1, "role": 1, "deadline": 1, "tools": 0}[limit]
    )
    attempts = ModelUsageRepository(database).read(result.run_id)
    assert sum(a.dispatch_status == "dispatched" for a in attempts) == len(dispatched)


def test_six_review_attempts_include_repairs_and_keep_partial_coverage(tmp_path):
    calls = []

    def handler(req):
        if req.url.path == "/api/chat":
            title = json.loads(req.content)["format"]["title"]
            if title == "ReviewCandidate":
                calls.append(req)
                if len(calls) == 1:
                    return httpx.Response(200, json={"done": True, "message": {"content": "{}"}})
        return response(req)

    runner, _, _, _ = prepare(tmp_path, review_count=60, length=1000, handler=handler)
    result = runner.run(ready(), RunSignal(1), rules=rules())
    assert len(calls) == 6 and result.counts.model_calls == 7
    assert result.status == "partial" and result.ranking is not None
    assert 0 < result.coverage.analyzed_reviews < 60
    assert result.coverage.analyzed_reviews + result.coverage.unprocessed_reviews == 60


@pytest.mark.parametrize("case", ["hostile", "timeout", "unavailable", "wrong-model"])
def test_review_failure_preserves_missing_review_policy_and_eligibility(tmp_path, case):
    def handler(req):
        if (
            req.url.path == "/api/chat"
            and json.loads(req.content)["format"]["title"] == "ReviewCandidate"
        ):
            if case == "timeout":
                raise httpx.ReadTimeout("private payload")
            if case == "unavailable":
                return httpx.Response(503)
            value = response(req)
            data = json.loads(value.content)
            if case == "hostile":
                data["message"]["tool_calls"] = [{"name": "shell", "arguments": "private"}]
            else:
                data["model"] = "unapproved"
            return httpx.Response(200, json=data)
        return response(req)

    runner, database, catalog, _ = prepare(tmp_path, handler=handler)
    result = runner.run(ready(), RunSignal(1), rules=rules())
    assert result.status == "partial" and result.ranking is not None

    sample = ReviewRepository(database).read()
    expected = rank_products(
        request(), catalog, rules(), now=NOW, review_evidence=ReviewScoringEvidence(sample=sample)
    )
    assert [s.numeric_fields() for s in result.ranking.ranked] == [
        s.numeric_fields() for s in expected.ranked
    ]
    assert result.coverage.analyzed == 0


def test_sensitive_values_never_enter_durable_events_or_tracing(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "synthetic-not-a-real-key")
    runner, database, _, _ = prepare(tmp_path)
    result = runner.run(
        ready(exclusions=("PRIVATE_EXCLUSION_90881",), budget_inr="913.29"),
        RunSignal(1),
        rules=rules(),
    )
    assert result.ranking is None or not result.ranking.eligibility.excluded
    with sqlite3.connect(database) as con:
        content = "\n".join(con.iterdump())
    for private in ("PRIVATE_EXCLUSION_90881", "913.29", "91329"):
        assert private not in content and private not in caplog.text
    assert "checkpoint" not in content and "raw_state" not in content
    assert "PRIVATE_EXCLUSION_90881" not in repr(result)


def test_obsolete_result_clears_on_correction_and_cannot_replace_new_result(tmp_path):
    runner, _, _, _ = prepare(tmp_path)
    signal = RunSignal(1)
    old = runner.run(ready(), signal, rules=rules())
    assert signal.result == old
    signal.supersede(2)
    assert signal.result is None
    with pytest.raises(Exception, match="superseded"):
        signal.publish(old)


def test_twenty_nested_model_calls_is_a_hard_ceiling(tmp_path):
    dispatched = []

    def handler(req):
        if req.url.path == "/api/chat":
            dispatched.append(req)
        return response(req)

    runner, _, _, _ = prepare(tmp_path, count=5, review_count=60, length=1000, handler=handler)
    result = runner.run(ready(), RunSignal(1), rules=rules())
    assert len(dispatched) == result.counts.model_calls == 20
    assert result.status == "failed" and result.error == "limit" and result.ranking is None


@pytest.mark.parametrize("stage", ["IntakeCandidate", "ReviewCandidate", "ExplanationCandidate"])
@pytest.mark.parametrize("terminal", [False, True])
def test_usage_storage_failure_stops_dispatch_or_discards_output(
    tmp_path, monkeypatch, stage, terminal
):
    from repositories.model_usage import UsageStorageError

    original = ModelUsageRepository.save
    role = {
        "IntakeCandidate": ROLES[0],
        "ReviewCandidate": ROLES[2],
        "ExplanationCandidate": ROLES[4],
    }[stage]

    def failing(self, event):
        if event.role == role and ((event.outcome != "started") == terminal):
            raise UsageStorageError("fixed test failure")
        original(self, event)

    monkeypatch.setattr(ModelUsageRepository, "save", failing)
    runner, _, _, _ = prepare(tmp_path)
    result = runner.run(IntakeView(text="sunscreen oily INR 800"), RunSignal(1), rules=rules())
    assert result.status == "failed" and result.error == "accounting_unavailable"
    assert result.ranking is result.explanation is None


def test_audit_unavailable_prevents_all_work(tmp_path, monkeypatch):
    from repositories.model_usage import UsageStorageError

    def fail(self, event):
        raise UsageStorageError("fixed test failure")

    monkeypatch.setattr(ControllerEventRepository, "save", fail)
    runner, _, _, _ = prepare(tmp_path)
    result = runner.run(ready(), RunSignal(1), rules=rules())
    assert result.status == "failed" and result.error == "accounting_unavailable"
    assert result.counts.model_calls == result.counts.tool_calls == 0


def test_personal_hard_gate_cannot_be_retried_into_review_or_recommendation(tmp_path):
    runner, _, _, _ = prepare(
        tmp_path, handler=lambda req: pytest.fail("Excluded product dispatched")
    )
    result = runner.run(ready(exclusions=("water",)), RunSignal(1), rules=rules())
    assert result.status == "empty" and not result.ranking.ranked
    assert result.coverage.eligible == result.counts.model_calls == 0


def test_late_review_response_hits_per_step_timeout_without_overrunning_run(tmp_path):
    clock = [0.0]

    def handler(req):
        if (
            req.url.path == "/api/chat"
            and json.loads(req.content)["format"]["title"] == "ReviewCandidate"
        ):
            clock[0] = 46
        return response(req)

    runner, database, _, _ = prepare(tmp_path, handler=handler, clock=lambda: clock[0])
    result = runner.run(ready(), RunSignal(1), rules=rules())
    assert result.status == "partial" and result.coverage.analyzed == 0
    review = [a for a in ModelUsageRepository(database).read(result.run_id) if a.role == ROLES[2]]
    assert len(review) == 1 and review[0].outcome == "timeout"
