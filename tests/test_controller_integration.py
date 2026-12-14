"""Synthetic nested dispatch, cache, failure, cancellation and privacy evidence."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import httpx
import pytest
from pydantic import ValidationError
from test_controller import ready
from test_personal_exclusions import rules
from test_ranking_eligibility import NOW, request
from test_ranking_scores import snapshot
from test_review_analysis import reviews

from repositories.catalog import CatalogRepository, migrate
from repositories.controller_events import ControllerEventRepository
from repositories.model_usage import ModelUsageRepository
from repositories.reviews import ReviewRepository
from schemas.controller import ROLES, IntakeView, RunLimits
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.review_analysis import ReviewCandidate, ReviewFinding
from schemas.reviews import ReviewSample
from schemas.settings import Settings
from services.ranking_scores import rank_products
from services.recommendation_controller import RecommendationController, _Execution
from services.run_control import RunSignal


def response(req):
    if req.url.path == "/api/tags":
        return httpx.Response(
            200, json={"models": [{"name": "qwen3:4b", "digest": "synthetic-v1"}]}
        )
    body = json.loads(req.content)
    assert req.url.path == "/api/chat" and "tools" not in body
    title = body["format"]["title"]
    if title == "IntakeCandidate":
        result = {"category": "sunscreen", "skin_type": "oily", "budget_inr": "INR 800"}
    else:
        data = json.loads(body["messages"][1]["content"])
        if title == "ReviewCandidate":
            result = {
                "findings": [
                    {
                        "review_id": r["review_id"],
                        "sentiment": "unknown",
                        "positive_aspects": [],
                        "negative_aspects": [],
                        "explicit_skin_types": r["explicit_skin_types"],
                    }
                    for r in data
                ]
            }
        else:
            result = {
                "products": [
                    {"product_id": p["facts"]["product_id"], "option_ids": []}
                    for p in data["products"]
                ]
            }
    return httpx.Response(
        200,
        json={
            "done": True,
            "done_reason": "stop",
            "model": "qwen3:4b",
            "prompt_eval_count": 100,
            "eval_count": 30,
            "message": {"content": json.dumps(result)},
        },
    )


def prepare(tmp_path, *, count=1, review_count=2, length=30, handler=response, **kwargs):
    database = tmp_path / "controller.db"
    migrate(database)
    catalog = snapshot(count)
    CatalogRepository(database).save(catalog)
    base = reviews(review_count, length).model_dump(mode="json")
    source, rows = base["source_aggregates"][0], base["reviews"]
    base["source_aggregates"] = [{**source, "product_id": p.product_id} for p in catalog.products]
    base["reviews"] = [
        {
            **r,
            "review_id": f"{p.product_id}-{r['review_id']}",
            "product_id": p.product_id,
            "variant_id": p.product_id,
            "variant_label": p.variant,
            "text": r["text"]
            if length < 100
            else f"Synthetic record {i}: " + chr(0x400 + i) * length,
        }
        for p in catalog.products
        for i, r in enumerate(rows)
    ]
    sample = ReviewSample.model_validate(base)
    ReviewRepository(database).replace(sample)
    runner = RecommendationController(
        Settings(database_path=database, ollama_model="qwen3:4b", explanation_context_tokens=32768),
        transport=httpx.MockTransport(handler),
        now=lambda: NOW,
        **kwargs,
    )
    return runner, database, catalog, sample


def test_five_roles_nested_usage_parity_and_minimum_views(tmp_path, monkeypatch):
    seen = []
    original = _Execution.invocation

    def inspect(self, grant, payload):
        invocation = original(self, grant, payload)
        seen.append(invocation)
        with pytest.raises(ValidationError):
            invocation.payload = None
        assert not any(callable(v) for v in invocation.payload.__dict__.values())
        return invocation

    monkeypatch.setattr(_Execution, "invocation", inspect)
    runner, database, catalog, sample = prepare(tmp_path)
    result = runner.run(
        IntakeView(text="sunscreen for oily skin INR 800"), RunSignal(1), rules=rules()
    )
    assert result.status == "completed"
    assert [i.role for i in seen] == list(ROLES)
    review_view = seen[2].payload.model_dump_json()
    assert "budget" not in review_view and "exclusions" not in review_view
    assert set(type(seen[1].payload).model_fields) == {"filters"}
    assert set(type(seen[4].payload).model_fields) == {"manifest"}
    attempts = ModelUsageRepository(database).read(result.run_id)
    assert len(attempts) == result.counts.model_calls == 3
    assert {a.role for a in attempts} == {ROLES[0], ROLES[2], ROLES[4]}
    assert all(a.dispatch_status == "dispatched" for a in attempts)
    assert result.events == ControllerEventRepository(database).read(result.run_id)
    assert result.coverage.analyzed == result.coverage.fresh_products == 1
    assert result.coverage.analyzed_reviews == 2
    # Replay the identical supported review evidence through the structured service.
    candidates = ReviewCandidate(
        findings=tuple(
            ReviewFinding(
                review_id=r.review_id,
                sentiment="unknown",
                positive_aspects=(),
                negative_aspects=(),
                explicit_skin_types=r.explicit_skin_types,
            )
            for r in sample.reviews
        )
    )
    expected = rank_products(
        request(),
        catalog,
        rules(),
        now=NOW,
        review_evidence=ReviewScoringEvidence(sample=sample, candidates=(candidates,)),
    )
    assert result.ranking == expected


def test_stable_five_fresh_cap_ranks_all_and_reuses_cache_beyond_cap(tmp_path):
    fresh_ids = []
    tags = []

    def handler(req):
        if req.url.path == "/api/tags":
            tags.append(req)
        else:
            body = json.loads(req.content)
            if body["format"]["title"] == "ReviewCandidate":
                data = json.loads(body["messages"][1]["content"])
                fresh_ids.append(data[0]["review_id"].rsplit("-r-", 1)[0])
        return response(req)

    runner, _, catalog, _ = prepare(tmp_path, count=7, handler=handler)
    first = runner.run(ready(), RunSignal(1), rules=rules())
    assert first.status == "partial" and len(first.ranking.ranked) == 7
    assert fresh_ids == sorted(p.product_id for p in catalog.products)[:5]
    assert first.coverage.analyzed == first.coverage.fresh_products == 5
    assert first.coverage.unanalyzed == 2 and first.coverage.unprocessed_reviews == 4
    fresh_ids.clear()
    second = runner.run(ready(), RunSignal(1), rules=rules())
    assert second.status == "completed"
    assert second.coverage.analyzed == 7 and second.coverage.cached_products == 5
    assert second.coverage.fresh_products == 2 and len(fresh_ids) == 2
    third = runner.run(ready(), RunSignal(1), rules=rules(), limits=RunLimits(fresh_products=0))
    assert third.coverage.analyzed == third.coverage.cached_products == 7
    assert third.counts.model_calls == 1  # explanation only; cache hits invent no usage
    assert third.coverage.fresh_products == 0 and len(tags) == 3


@pytest.mark.parametrize("stage", ["IntakeCandidate", "ReviewCandidate", "ExplanationCandidate"])
@pytest.mark.parametrize("action", ["cancel", "supersede"])
def test_late_output_from_each_model_stage_cannot_publish(tmp_path, stage, action):
    signal = RunSignal(1)
    calls = []

    def handler(req):
        if req.url.path == "/api/chat":
            title = json.loads(req.content)["format"]["title"]
            calls.append(title)
            if title == stage:
                signal.cancel() if action == "cancel" else signal.supersede(2)
        return response(req)

    runner, database, _, _ = prepare(tmp_path, handler=handler)
    result = runner.run(IntakeView(text="sunscreen oily INR 800"), signal, rules=rules())
    assert (
        result.status == "cancelled"
        and result.ranking is result.explanation is result.intake is None
    )
    assert result.error == ("cancelled" if action == "cancel" else "superseded")
    assert calls[-1] == stage and signal.result is None
    assert ControllerEventRepository(database).read(result.run_id)[-1].stage == "stopped"


def test_cancellation_is_independent_of_blocked_transport(tmp_path):
    entered, release = Event(), Event()
    signal = RunSignal(1)

    def handler(req):
        entered.set()
        assert release.wait(5)
        return response(req)

    runner, _, _, _ = prepare(tmp_path, handler=handler)
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(
            runner.run, IntakeView(text="sunscreen oily INR 800"), signal, rules=rules()
        )
        assert entered.wait(5)
        signal.cancel()
        assert signal.result is None
        release.set()
        assert pending.result(timeout=5).status == "cancelled"
