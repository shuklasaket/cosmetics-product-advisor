"""US-132: persisted evidence reuse and full-catalog coverage, synthetic only."""

import httpx
from test_ranking_scores import review_evidence, snapshot
from test_review_analysis import reviews, service, success

from repositories.review_cache import ReviewCacheRepository
from schemas.ranking_scores import ReviewScoringEvidence
from services.customer_reviews import coverage_rows


def test_coverage_audits_every_product_and_does_not_expose_review_text():
    evidence = review_evidence(5, duplicate=True)
    rows = coverage_rows(snapshot(3), evidence)
    assert len(rows) == 3
    assert rows[0]["Unique collected"] == 5
    assert rows[0]["Coverage"] == "Ready"
    assert sum(row["Missing to target"] for row in rows) == 10
    assert "lightweight" not in str(rows)
    assert all(row["Unique collected"] == 0 for row in coverage_rows(snapshot(3), None))


def test_fresh_service_reads_cache_with_current_digest_without_any_inference(tmp_path):
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "qwen3:4b", "digest": "digest-1"}]}
            )
        return success(request)

    runner, database = service(tmp_path, handler)
    runner.cache = ReviewCacheRepository(database)
    first = runner.analyze(reviews(), "synthetic-50ml")
    assert first.candidates
    # No adapter/usage access at all on the persisted-read path after digest resolution.
    cached = runner.cached(reviews(), "synthetic-50ml", digest="digest-1")
    assert cached.candidates == first.candidates
    assert cached.cache_hit_count == 1
    assert cached.attempts == ()
    assert runner.cached(reviews(), "synthetic-50ml", digest="changed-model").candidates == ()
    assert runner.cached(reviews(), "synthetic-50ml", digest=None).candidates == ()
    changed = reviews().model_copy(
        update={
            "reviews": tuple(
                r.model_copy(update={"text": "Changed source evidence."}) for r in reviews().reviews
            )
        }
    )
    assert runner.cached(changed, "synthetic-50ml", digest="digest-1").candidates == ()


def test_collected_coverage_does_not_require_model_analysis():
    value = review_evidence(5)
    rows = coverage_rows(snapshot(), ReviewScoringEvidence(sample=value.sample))
    assert rows[0]["Unique collected"] == 5
    assert rows[0]["Analyzed"] == 0


def test_shared_action_deadline_caps_the_individual_model_timeout(tmp_path):
    timeouts = []

    def handler(request):
        timeouts.append(request.extensions["timeout"]["read"])
        return success(request)

    runner, _ = service(tmp_path, handler)
    runner.clock = lambda: 100.0
    run = runner.analyze(reviews(), "synthetic-50ml", deadline_at=102.0)
    assert run.candidates
    assert timeouts == [2.0]
