"""US-074 synthetic arithmetic/evidence vectors; never genuine consumer evidence."""

from copy import deepcopy
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal, Inexact, localcontext

import pytest
from test_catalog_contracts import catalog
from test_personal_exclusions import rules
from test_ranking_eligibility import NOW, request
from test_review_analysis import reviews

from schemas.catalog import CatalogEnvelope
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.review_analysis import ReviewCandidate
from services.ranking_scores import rank_products

PID = "synthetic-50ml"


def snapshot(count=1, **facts):
    data = catalog()
    for item in data["observations"]:
        if item["field_name"] == "rating":
            item["value"] = {"score": "5", "scale_min": "1", "scale_max": "5"}
        if item["field_name"] == "review_count":
            item["value"] = 50
        if item["field_name"] in facts:
            item["value"] = facts[item["field_name"]]
    base = deepcopy(data)
    for key in ("products", "observations", "resolutions"):
        data[key] = []
    for index in range(count):
        suffix = "" if not index else f"-{index}"
        product = deepcopy(base["products"][0])
        product["product_id"] += suffix
        product["variant"] += suffix
        data["products"].append(product)
        for original in base["observations"]:
            item = deepcopy(original)
            item["product_id"] += suffix
            item["evidence_id"] += suffix
            if item["field_name"] == "variant":
                item["value"] += suffix
            data["observations"].append(item)
        for original in base["resolutions"]:
            item = deepcopy(original)
            item["product_id"] += suffix
            item["evidence_ids"] = [e + suffix for e in item["evidence_ids"]]
            data["resolutions"].append(item)
    return CatalogEnvelope.model_validate(data)


def review_evidence(count=1, *, duplicate=False, skin="oily", positive=("lightweight",)):
    sample = reviews(count, 2)
    sample = sample.model_copy(
        update={
            "reviews": tuple(
                r.model_copy(
                    update={
                        "text": f"It is lightweight. Sample number {index}.",
                        "explicit_skin_types": (skin,),
                    }
                )
                for index, r in enumerate(sample.reviews)
            )
        }
    )
    if duplicate:
        sample = sample.model_copy(
            update={
                "reviews": (
                    *sample.reviews,
                    sample.reviews[0].model_copy(update={"review_id": "duplicate"}),
                )
            }
        )
    candidates = tuple(
        ReviewCandidate.model_validate(
            {
                "findings": [
                    {
                        "review_id": r.review_id,
                        "sentiment": "positive",
                        "positive_aspects": positive,
                        "negative_aspects": [],
                        "explicit_skin_types": [skin],
                    }
                    for r in sample.reviews[i : i + 20]
                ]
            }
        )
        for i in range(0, len(sample.reviews), 20)
    )
    return ReviewScoringEvidence(sample=sample, candidates=candidates)


def rank(value=None, req=None, **kwargs):
    return rank_products(
        req or request(), value if value is not None else snapshot(), rules(), now=NOW, **kwargs
    )


def test_exact_components_and_unsupported_preferences():
    result = rank(
        snapshot(price_paise=40_000),
        request(preferences={"texture": "lightweight", "finish": "matte"}),
        review_evidence=review_evidence(),
    )
    score = result.ranked[0]
    with localcontext() as ctx:
        ctx.prec = 50
        assert score.suitability == Decimal(200) / 3
        assert score.review == Decimal(50)
        assert score.ingredient == Decimal(100)
        assert score.affordability == Decimal(50)
        assert score.total == (
            Decimal(".35") * score.suitability
            + Decimal(".30") * 50
            + Decimal(".20") * 100
            + Decimal(".15") * 50
        )
    assert {s.origin for s in score.support} == {"catalog_claim", "review"}
    assert all(s.reference_ids for s in score.support)
    assert result.policy.precision == 50
    assert result.policy.weights == (Decimal(".35"), Decimal(".30"), Decimal(".20"), Decimal(".15"))


@pytest.mark.parametrize("count,factor", [(0, "0"), (9, ".5"), (10, ".75"), (29, ".75"), (30, "1")])
def test_review_confidence_boundaries(count, factor):
    score = rank(review_evidence=review_evidence(count)).ranked[0]
    assert score.review == 100 * Decimal(factor)
    assert score.review_details.analyzed_count == count
    assert score.review_details.category_mean == Decimal(5)
    assert not score.review_details.mean_fallback


def test_repetition_downgrades_once_and_absent_analysis_stays_zero():
    score = rank(review_evidence=review_evidence(30, duplicate=True)).ranked[0]
    assert score.review == 75
    assert score.review_details.repetitive
    assert score.review_details.analyzed_count == 30
    score = rank().ranked[0]
    assert score.review == 0
    assert score.review_details.confidence == "unavailable"


@pytest.mark.parametrize(
    "changes",
    [
        {"review_count": None},
        {"review_count": 0},
        {"rating": None},
        {"rating": {"score": "5", "scale_min": "0", "scale_max": "5"}},
    ],
)
def test_invalid_or_missing_rating_count_is_never_invented(changes):
    score = rank(snapshot(**changes), review_evidence=review_evidence()).ranked[0]
    assert score.review > 0  # v3 uses separately labeled real sample stars.
    assert score.review_details.basis == "sample_ratings"
    assert score.review_details.source_count is None
    assert score.review_details.adjusted_rating is None
    assert score.review_details.mean_fallback
    assert score.review_details.category_mean == 3
    assert score.review_details.rating_evidence_ids == ()


def test_zero_budget_and_ambient_decimal_context_independence():
    value, req = snapshot(price_paise=0), request(budget_inr="0")
    baseline = rank(value, req, review_evidence=review_evidence(10))
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = ROUND_DOWN
        ctx.traps[Inexact] = True
        actual = rank(value, req, review_evidence=review_evidence(10))
    assert actual.model_dump_json() == baseline.model_dump_json()
    assert actual.ranked[0].affordability == 100


@pytest.mark.parametrize("count", [0, 1, 2, 3, 5, 7])
def test_top_five_stable_ties_permutation_and_sponsorship(count):
    value = snapshot(count)
    baseline = rank(value)
    assert len(baseline.shortlist) == min(5, count)
    assert [s.product_id for s in baseline.ranked] == sorted(p.product_id for p in value.products)
    assert (
        rank(value.model_copy(update={"products": tuple(reversed(value.products))})).ranked
        == baseline.ranked
    )
    for sponsorship in ("yes", "no", "unknown", None):
        changed = snapshot(count, sponsorship=sponsorship)
        current = rank(changed)
        assert [s.numeric_fields() for s in current.ranked] == [
            s.numeric_fields() for s in baseline.ranked
        ]


def test_withheld_products_receive_no_score():
    assert rank(snapshot(price_paise=80_001)).ranked == ()
    assert rank(snapshot(ingredient_declaration=None)).ranked == ()
    assert rank(req=request(exclusions=("synthetic a",))).ranked == ()


def test_ingredient_and_optional_evidence_freshness():
    for age, expected in [(0, 100), (90, 100), (91, 50)]:
        value = snapshot()
        value = value.model_copy(
            update={
                "observations": tuple(
                    o.model_copy(
                        update={
                            "retrieved_at": NOW - timedelta(days=age),
                            "verified_at": NOW - timedelta(days=age),
                        }
                    )
                    if o.field_name.startswith("ingredient_")
                    else o
                    for o in value.observations
                )
            }
        )
        assert rank(value).ranked[0].ingredient == expected
    value = snapshot().model_copy(
        update={
            "observations": tuple(
                o.model_copy(
                    update={
                        "retrieved_at": NOW - timedelta(days=91),
                        "verified_at": NOW - timedelta(days=91),
                    }
                )
                if o.field_name in {"skin_type_claims", "rating", "review_count"}
                else o
                for o in snapshot().observations
            )
        }
    )
    score = rank(value, review_evidence=review_evidence(skin="dry")).ranked[0]
    assert score.suitability == 0
    assert score.review_details.rating_evidence_ids == ()
    assert score.review_details.basis == "sample_ratings"


def test_replay_invalidation_immutability_and_audit_allowlist(caplog):
    req, value, reviews_value = request(), snapshot(), review_evidence()
    before = (req.model_dump_json(), value.model_dump_json(), reviews_value.model_dump_json())
    result = rank(value, req, review_evidence=reviews_value)
    assert (
        result.model_dump_json()
        == rank(value, req, review_evidence=reviews_value).model_dump_json()
    )
    assert before == (
        req.model_dump_json(),
        value.model_dump_json(),
        reviews_value.model_dump_json(),
    )
    changed = rank(value, request(skin_type="dry"), review_evidence=reviews_value)
    assert changed.input_fingerprint != result.input_fingerprint
    assert changed.ranked[0].suitability == 0
    audit = result.audit_artifact()
    assert set(audit.model_dump()) == {
        "role",
        "contract_version",
        "catalog_version",
        "review_version",
        "rule_set_id",
        "rule_set_version",
        "rule_set_fingerprint",
        "eligibility_policy_version",
        "policy",
        "scores",
    }
    assert set(audit.scores[0].model_dump()) == {
        "product_id",
        "suitability",
        "review",
        "ingredient",
        "affordability",
        "total",
    }
    for private in (
        "budget",
        "skin_type",
        "preferences",
        "exclusions",
        "input_fingerprint",
        '"support"',
        "oily",
    ):
        assert private not in audit.model_dump_json()
    assert not caplog.text
    with pytest.raises(ValueError):
        result.ranked[0].total = Decimal(0)
