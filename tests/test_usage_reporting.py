"""US-099: measured, partial, reserved, cached and redacted report boundaries."""

import json

import pytest

from schemas.review_analysis import ModelAttempt
from services.usage_reporting import aggregate_usage, build_run_report


def attempt(identity="a", **updates):
    return ModelAttempt(
        attempt_id=identity,
        run_id="run",
        product_id="product",
        sample_id="sample",
        batch_index=0,
        model="synthetic",
        started_at="2026-12-05T12:00:00Z",
        duration_ms=12,
        outcome="candidate",
        dispatch_status="dispatched",
        input_tokens=10,
        output_tokens=5,
        token_provenance="measured",
    ).model_copy(update=updates)


def test_complete_zero_partial_and_failed_usage_never_invent_unknown_tokens():
    report = aggregate_usage((attempt(), attempt("b", input_tokens=0, output_tokens=0)))
    assert report.model_calls == 2 and report.input_tokens == 10 and report.output_tokens == 5
    assert report.complete and report.duration_ms == 24
    partial = aggregate_usage((attempt(), attempt("b", outcome="timeout", input_tokens=None)))
    assert partial.input_tokens is None and partial.known_input_tokens == 10
    assert partial.output_tokens == 10 and not partial.complete
    assert aggregate_usage(()).input_tokens == 0


def test_reservations_denials_and_duplicate_updates_are_not_extra_model_calls():
    reserved = attempt(
        "b",
        outcome="started",
        dispatch_status="reserved",
        input_tokens=None,
        output_tokens=None,
        token_provenance="unknown",
    )
    report = aggregate_usage((attempt(), reserved))
    assert report.model_calls == 1 and report.pending_attempts == 1 and not report.complete
    denied = reserved.model_copy(
        update={"outcome": "unavailable", "dispatch_status": "not_dispatched"}
    )
    report = aggregate_usage((attempt(), denied))
    assert report.model_calls == 1 and report.denied_attempts == 1 and report.complete
    with pytest.raises(ValueError):
        aggregate_usage((attempt(), attempt()))


def test_report_groups_versions_and_refuses_foreign_run_or_private_fields():
    report = build_run_report("run", (attempt(),))
    assert report.totals.local_api_cost_usd == "0" and report.totals.device_cost == "unmeasured"
    assert report.groups[0].role == "review-evidence"
    assert report.groups[0].activity == "review-extraction"
    assert report.terminal_outcome == "unknown" and report.selected_product_ids is None
    exported = report.model_dump_json()
    for forbidden in ('"payload"', '"sample_id"', '"exclusions"', '"budget_inr"', '"text"'):
        assert forbidden not in exported
    assert json.loads(exported)["attempts"][0]["outcome"] == "candidate"
    with pytest.raises(ValueError):
        build_run_report("different", (attempt(),))


def test_recent_runs_reads_actual_stores_in_order_and_sanitizes_failure(tmp_path):
    import sqlite3

    from repositories.catalog import migrate
    from repositories.model_usage import ModelUsageRepository, UsageStorageError

    database = tmp_path / "usage.db"
    migrate(database)
    repository = ModelUsageRepository(database)
    repository.save(attempt())
    repository.save(attempt("b", run_id="other"))
    assert repository.recent_runs() == ("other", "run")
    with sqlite3.connect(database) as con:
        con.execute("UPDATE model_attempts SET payload='{}'")
    with pytest.raises(UsageStorageError, match="history unavailable"):
        repository.recent_runs()


def test_current_report_exports_selected_versions_but_no_private_matching_details(tmp_path):
    from test_controller import ready
    from test_controller_integration import prepare
    from test_personal_exclusions import rules

    from repositories.model_usage import ModelUsageRepository
    from services.run_control import RunSignal

    runner, database, _, _ = prepare(tmp_path)
    result = runner.run(
        ready(exclusions=("PRIVATE_EXCLUSION_90881",), budget_inr="913.29"),
        RunSignal(1),
        rules=rules(),
    )
    events = ModelUsageRepository(database).read(result.run_id)
    report = build_run_report(result.run_id, events, result=result)
    assert report.terminal_outcome == result.status
    assert report.counts.model_calls == report.totals.model_calls
    assert all(
        s not in report.model_dump_json() for s in ("PRIVATE_EXCLUSION_90881", "913.29", "91329")
    )
    if result.ranking:
        assert report.selected_product_ids == tuple(s.product_id for s in result.ranking.shortlist)
        assert report.catalog_version and report.rule_version and report.policy_version


def test_missing_terminal_attempt_cannot_present_complete_run_totals(tmp_path):
    from test_controller import ready
    from test_controller_integration import prepare
    from test_personal_exclusions import rules

    from repositories.model_usage import ModelUsageRepository
    from services.run_control import RunSignal

    runner, database, _, _ = prepare(tmp_path)
    result = runner.run(ready(), RunSignal(1), rules=rules())
    events = ModelUsageRepository(database).read(result.run_id)
    assert events
    report = build_run_report(result.run_id, events[:-1], result=result)
    assert not report.totals.complete
    assert report.totals.input_tokens is report.totals.output_tokens is None


def test_historical_controller_counts_detect_missing_attempts_and_cache_group(tmp_path):
    from test_controller import ready
    from test_controller_integration import prepare
    from test_personal_exclusions import rules

    from repositories.model_usage import ModelUsageRepository
    from services.run_control import RunSignal

    runner, database, _, _ = prepare(tmp_path)
    first = runner.run(ready(), RunSignal(1), rules=rules())
    historical = build_run_report(first.run_id, (), events=first.events)
    assert not historical.totals.complete and historical.totals.input_tokens is None
    second = runner.run(ready(), RunSignal(1), rules=rules())
    report = build_run_report(
        second.run_id, ModelUsageRepository(database).read(second.run_id), result=second
    )
    cache = [g for g in report.groups if g.cache_status == "validated-cache"]
    assert len(cache) == 1 and cache[0].totals.model_calls == 0
    assert cache[0].cached_products == second.coverage.cached_products == 1
    assert cache[0].model is None
