"""US-100 A/B executes both cold creation and warm reuse on identical review IDs."""

import json
from pathlib import Path

import httpx
import pytest

from repositories.catalog import migrate
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.settings import Settings
from services.review_evaluation import compare_review_cache, reduction_percent

ROOT = Path(__file__).resolve().parents[1]


def test_reduction_unknown_zero_negative_and_complete():
    assert reduction_percent(None, 10) is None
    assert reduction_percent(0, 0) is None
    assert reduction_percent(100, None) is None
    assert reduction_percent(100, 120) == "-20"
    assert reduction_percent(100, 80) == "20"


@pytest.mark.parametrize("repair_creation", [False, True])
def test_ab_counts_creation_and_repairs_before_reporting_savings(tmp_path, repair_creation):
    data = json.loads((ROOT / "data/evaluation/explanations-v1.json").read_text())
    review = ReviewScoringEvidence.model_validate(data["reviews"])
    calls = []

    def response(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "synthetic", "digest": "v1"}]})
        calls.append(request)
        if repair_creation and len(calls) == 3:
            return httpx.Response(
                200,
                json={
                    "done": True,
                    "model": "synthetic",
                    "prompt_eval_count": 100,
                    "eval_count": 20,
                    "message": {"content": "{}"},
                },
            )
        return httpx.Response(
            200,
            json={
                "done": True,
                "model": "synthetic",
                "done_reason": "stop",
                "prompt_eval_count": 100,
                "eval_count": 20,
                "message": {"content": review.candidates[0].model_dump_json()},
            },
        )

    database = tmp_path / "usage.db"
    migrate(database)
    result = compare_review_cache(
        review.sample,
        review.sample.reviews[0].product_id,
        Settings(ollama_model="synthetic", database_path=database),
        transport=httpx.MockTransport(response),
    )
    assert result["checks_passed"]
    assert len(calls) == (4 if repair_creation else 3)
    assert result["A"]["totals"]["model_calls"] == 2
    assert result["B"]["totals"]["model_calls"] == (2 if repair_creation else 1)
    assert result["B"]["phases"][0]["cache_hits"] == 0
    assert result["B"]["phases"][1]["cache_hits"] == 1
    assert result["input_token_reduction_percent"] == ("0" if repair_creation else "50")
    assert result["target_met"] is (not repair_creation)
    assert result["critical_findings_preserved"] and result["identical_review_ids"]


def test_equal_incomplete_findings_do_not_satisfy_frozen_critical_findings(tmp_path):
    data = json.loads((ROOT / "data/evaluation/explanations-v1.json").read_text())
    review = ReviewScoringEvidence.model_validate(data["reviews"])

    def response(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "synthetic", "digest": "v1"}]})
        output = {
            "findings": [
                {
                    **f.model_dump(mode="json"),
                    "positive_aspects": [],
                    "negative_aspects": [],
                    "sentiment": "unknown",
                }
                for f in review.candidates[0].findings
            ]
        }
        return httpx.Response(
            200,
            json={
                "done": True,
                "model": "synthetic",
                "prompt_eval_count": 100,
                "eval_count": 20,
                "message": {"content": json.dumps(output)},
            },
        )

    database = tmp_path / "usage.db"
    migrate(database)
    report = compare_review_cache(
        review.sample,
        "synthetic-50ml",
        Settings(ollama_model="synthetic", database_path=database),
        transport=httpx.MockTransport(response),
        expected_candidates=review.candidates,
    )
    assert not report["checks_passed"] and not report["critical_findings_preserved"]
