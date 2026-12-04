"""US-088 paired synthetic graph/structured replay and trust boundaries."""

import json

import httpx
import pytest
from test_personal_exclusions import rules
from test_ranking_eligibility import NOW, request
from test_ranking_scores import snapshot

from repositories.catalog import CatalogRepository, migrate
from schemas.controller import ROLES, IntakeView, RunLimits
from schemas.intake import IntakeDraft, IntakeResult, IntakeSession
from schemas.settings import Settings
from services.ranking_scores import rank_products
from services.recommendation_controller import RecommendationController
from services.run_control import RunSignal


def ready(**changes):
    req = request(**changes)
    return IntakeView(
        result=IntakeResult(
            session=IntakeSession(
                request_version=1,
                draft=IntakeDraft(**req.model_dump(exclude={"country", "currency"})),
            ),
            status="ready",
            requirements=req,
        )
    )


def controller(tmp_path, handler=None, **kwargs):
    database = tmp_path / "controller.db"
    migrate(database)
    CatalogRepository(database).save(snapshot())
    transport = httpx.MockTransport(handler or (lambda r: pytest.fail("unexpected model call")))
    return RecommendationController(
        Settings(database_path=database),
        transport=transport,
        now=lambda: NOW,
        **kwargs,
    ), database


def test_fixed_chain_matches_structured_missing_reviews(tmp_path):
    runner, _ = controller(tmp_path)
    signal = RunSignal(1)
    result = runner.run(ready(), signal, rules=rules())
    assert result.status == "partial"  # Missing reviews/model remain explicit.
    assert [e.role for e in result.events if e.stage == "started"] == list(ROLES)
    expected = rank_products(request(), snapshot(), rules(), now=NOW)
    assert result.ranking == expected
    assert result.coverage.eligible == result.coverage.unanalyzed == 1
    assert result.counts.model_calls == 0
    assert result.explanation.status == "fallback"
    assert signal.result == result


@pytest.mark.parametrize("case", ["empty", "excluded", "no-budget", "no-source"])
def test_empty_and_unavailable_paths_preserve_policy(tmp_path, case):
    runner, database = controller(tmp_path)
    value = snapshot(0) if case == "empty" else snapshot()
    if case == "empty":
        database.unlink()
        migrate(database)
    CatalogRepository(database).save(value)
    view = (
        ready(exclusions=("water",))
        if case == "excluded"
        else (ready(budget_inr="0") if case == "no-budget" else ready())
    )
    if case == "no-source":
        database.unlink()
    result = runner.run(view, RunSignal(1), rules=rules())
    if case == "no-source":
        assert result.status == "failed" and result.ranking is None
    else:
        expected = rank_products(view.result.requirements, value, rules(), now=NOW)
        assert result.ranking == expected
        assert result.status == "empty"


def test_clarification_stops_before_catalog(tmp_path):
    runner, _ = controller(tmp_path)
    result = runner.run(
        IntakeView(
            result=IntakeResult(
                session=IntakeSession(request_version=1),
                status="awaiting_input",
                questions=("category", "skin_type", "budget_inr"),
            )
        ),
        RunSignal(1),
        rules=rules(),
    )
    assert result.status == "awaiting_input"
    assert [e.role for e in result.events if e.stage == "started"] == [ROLES[0]]
    assert result.counts.tool_calls == 0


def test_limit_stops_work_without_unvalidated_recommendations(tmp_path):
    runner, _ = controller(tmp_path)
    result = runner.run(ready(), RunSignal(1), rules=rules(), limits=RunLimits(tools=0))
    assert result.status == "failed" and result.error == "limit"
    assert result.ranking is None and result.counts.tool_calls == 0


def test_model_output_cannot_add_tools_or_delegation(tmp_path):
    runner, database = controller(
        tmp_path,
        lambda req: httpx.Response(
            200,
            json={
                "done": True,
                "message": {"content": json.dumps({"tools": ["shell"]})},
            },
        ),
    )
    runner = RecommendationController(
        Settings(database_path=database, ollama_model="qwen3:4b"),
        transport=runner.transport,
        now=lambda: NOW,
    )
    result = runner.run(IntakeView(text="sunscreen oily INR 800"), RunSignal(1), rules=rules())
    assert result.status == "failed" and result.ranking is None
    assert result.counts.model_calls == 2  # one controller-authorized repair
    assert result.counts.tool_calls == 0


def test_constructed_invalid_intake_never_dispatches(tmp_path):
    runner, _ = controller(tmp_path)
    view = ready()
    forged = view.model_copy(
        update={
            "result": view.result.model_copy(
                update={
                    "requirements": request(budget_inr="0"),
                }
            )
        }
    )
    result = runner.run(forged, RunSignal(1), rules=rules())
    assert result.status == "failed" and result.error == "invalid_handoff"
    assert result.counts.tool_calls == result.counts.model_calls == 0


def test_corrupt_nested_view_is_sanitized_before_version_access(tmp_path, caplog):
    runner, _ = controller(tmp_path)
    forged = IntakeView.model_construct(result={"session": "PRIVATE_SENTINEL"})
    result = runner.run(forged, RunSignal(1), rules=rules())
    assert result.status == "failed" and result.error == "invalid_handoff"
    assert result.counts.tool_calls == result.counts.model_calls == 0
    assert result.events[-1].error == "invalid_handoff"
    assert "PRIVATE_SENTINEL" not in caplog.text


def test_limit_after_validated_ranking_returns_only_that_partial_result(tmp_path):
    runner, _ = controller(tmp_path)
    result = runner.run(ready(), RunSignal(1), rules=rules(), limits=RunLimits(tools=2))
    assert result.status == "partial" and result.error == "limit"
    assert result.ranking == rank_products(request(), snapshot(), rules(), now=NOW)
    assert result.explanation is None and result.counts.tool_calls == 2
