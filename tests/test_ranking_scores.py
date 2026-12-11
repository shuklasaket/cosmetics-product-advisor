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
from services.ranking_scores import RankingInputError, rank_products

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


def test_malformed_review_handoff_has_sanitized_diagnostics(caplog):
    valid = review_evidence()
    invalid = valid.model_copy(
        update={
            "candidates": (
                valid.candidates[0].model_copy(
                    update={
                        "findings": (
                            valid.candidates[0]
                            .findings[0]
                            .model_copy(update={"positive_aspects": ("PRIVATE_SENTINEL",)}),
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(RankingInputError) as caught:
        rank(review_evidence=invalid)
    assert str(caught.value) == "Invalid ranking inputs; reload validated snapshots."
    assert "PRIVATE_SENTINEL" not in caplog.text


def test_category_average_uses_compatible_category_peers_independent_of_eligibility():
    value = snapshot(3)
    observations = []
    for o in value.observations:
        if o.product_id == PID + "-1" and o.field_name == "rating":
            o = o.model_copy(update={"value": {"score": "1", "scale_min": "1", "scale_max": "5"}})
        if o.product_id == PID + "-1" and o.field_name == "price_paise":
            o = o.model_copy(update={"value": 90_000})
        if o.product_id == PID + "-2" and o.field_name == "category":
            o = o.model_copy(update={"value": "moisturiser"})
        observations.append(o)
    value = value.model_copy(
        update={
            "observations": tuple(observations),
            "products": tuple(
                p.model_copy(update={"category": "moisturiser"})
                if p.product_id == PID + "-2"
                else p
                for p in value.products
            ),
        }
    )
    score = rank(value, review_evidence=review_evidence()).ranked[0]
    assert score.review_details.category_mean == 3
    assert score.review_details.peer_product_ids == (PID, PID + "-1")
    assert score.review_details.adjusted_rating == 4
    assert score.review == Decimal("37.5")
    assert score.total == Decimal("66.25")


def test_source_reference_mismatch_is_not_combined_and_invalid_snapshot_rejected():
    value = snapshot()

    def changed(field, update):
        return value.model_copy(
            update={
                "observations": tuple(
                    o.model_copy(update=update) if o.field_name == field else o
                    for o in value.observations
                )
            }
        )

    score = rank(
        changed("review_count", {"source_reference": "https://example.test/other"}),
        review_evidence=review_evidence(),
    ).ranked[0]
    assert score.review > 0
    assert score.review_details.rating_evidence_ids == ()
    assert score.review_details.basis == "sample_ratings"
    for field, update in [
        ("review_count", {"source_id": "maker"}),
        ("review_count", {"snapshot_id": "other"}),
        ("rating", {"value": {"score": "NaN", "scale_min": "1", "scale_max": "5"}}),
    ]:
        with pytest.raises(RankingInputError):
            rank(changed(field, update), review_evidence=review_evidence())


def test_recomputation_across_request_evidence_rule_and_time_changes():
    from services.ranking_eligibility import evaluate_eligibility

    req, value, review = request(), snapshot(), review_evidence()
    baseline = rank(value, req, review_evidence=review)
    changed_review = review.model_copy(
        update={"sample": review.sample.model_copy(update={"sample_id": "next-evidence"})}
    )
    next_reviews = rank(value, req, review_evidence=changed_review)
    assert next_reviews.review_version != baseline.review_version
    assert next_reviews.input_fingerprint != baseline.input_fingerprint
    changed_catalog = value.model_copy(
        update={
            "observations": tuple(
                o.model_copy(update={"content_version": "next"}) for o in value.observations
            )
        }
    )
    assert rank(changed_catalog).catalog_version != baseline.catalog_version
    next_rules = rank_products(req, value, rules().model_copy(update={"version": "v2"}), now=NOW)
    assert next_rules.input_fingerprint != baseline.input_fingerprint
    assert next_rules.audit_artifact().rule_set_version == "v2"
    assert rank_products(req, value, rules(), now=NOW + timedelta(days=91)).ranked == ()
    old = evaluate_eligibility(req, value, rules(), now=NOW)
    assert rank(value, req, eligibility=old).ranked
    for handoff, current_request in [
        (old.model_copy(update={"candidates": ()}), req),
        (old, request(exclusions=("synthetic a",))),
    ]:
        with pytest.raises(RankingInputError):
            rank(value, current_request, eligibility=handoff)


def test_policy_version_and_parameters_cannot_change_silently():
    from schemas.ranking_scores import ScoringPolicy

    for changes in (
        {"version": "ranking-v999"},
        {"precision": 2},
        {"weights": (Decimal(1), Decimal(0), Decimal(0), Decimal(0))},
    ):
        with pytest.raises(RankingInputError):
            rank(policy=ScoringPolicy().model_copy(update=changes))
    serialized = rank().policy.model_dump(mode="json")
    assert serialized["weights"] == ["0.35", "0.30", "0.20", "0.15"]
    assert serialized["confidence_factors"] == ["0.5", "0.75", "1"]


@pytest.mark.parametrize(
    "mutation", ["variant", "duplicate", "future", "unknown-review", "unverified-version"]
)
def test_mismatched_review_evidence_is_rejected(mutation):
    value = review_evidence()
    if mutation == "variant":
        value = value.model_copy(
            update={
                "sample": value.sample.model_copy(
                    update={
                        "reviews": tuple(
                            r.model_copy(update={"variant_label": "different-variant"})
                            for r in value.sample.reviews
                        )
                    }
                )
            }
        )
    if mutation == "duplicate":
        value = value.model_copy(update={"candidates": value.candidates * 2})
    if mutation == "future":
        value = value.model_copy(
            update={
                "sample": value.sample.model_copy(
                    update={"collection_date": (NOW + timedelta(days=1)).date()}
                )
            }
        )
    if mutation == "unknown-review":
        finding = value.candidates[0].findings[0].model_copy(update={"review_id": "missing-review"})
        value = value.model_copy(update={"candidates": (ReviewCandidate(findings=(finding,)),)})
    if mutation == "unverified-version":
        value = value.model_copy(update={"validation_version": "unknown-v9"})
    with pytest.raises(RankingInputError):
        rank(review_evidence=value)


def test_unrounded_order_keeps_sub_display_precision_differences():
    value = snapshot(2, price_paise=1)
    value = value.model_copy(
        update={
            "observations": tuple(
                o.model_copy(update={"value": 2})
                if o.product_id == PID and o.field_name == "price_paise"
                else o
                for o in value.observations
            )
        }
    )
    result = rank(value, request(budget_inr="1000000"))
    assert result.ranked[0].product_id == PID + "-1"
    assert result.ranked[0].total > result.ranked[1].total
    assert round(result.ranked[0].total, 2) == round(result.ranked[1].total, 2)


def test_no_support_is_zero_and_both_optional_attributes_count_once():
    result = rank(
        snapshot(skin_type_claims=None),
        request(skin_type="dry", preferences={"texture": "lightweight", "finish": "lightweight"}),
        review_evidence=review_evidence(skin="oily"),
    )
    with localcontext() as ctx:
        ctx.prec = 50
        assert result.ranked[0].suitability == Decimal(200) / 3
    assert rank(snapshot(skin_type_claims=None)).ranked[0].suitability == 0


def test_ambient_traps_do_not_change_repeating_scores():
    value = snapshot(price_paise=3)
    req = request(budget_inr="0.07", preferences={"texture": "lightweight", "finish": "matte"})
    baseline = rank(value, req, review_evidence=review_evidence())
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        actual = rank(value, req, review_evidence=review_evidence())
    assert actual.model_dump_json() == baseline.model_dump_json()


def test_negative_or_unknown_review_skin_metadata_does_not_invent_positive_support():
    value = review_evidence()
    record = value.sample.reviews[0].model_copy(update={"text": "It is sticky. My skin is oily."})
    finding = (
        value.candidates[0]
        .findings[0]
        .model_copy(
            update={
                "sentiment": "negative",
                "positive_aspects": (),
                "negative_aspects": ("sticky",),
            }
        )
    )
    value = value.model_copy(
        update={
            "sample": value.sample.model_copy(update={"reviews": (record,)}),
            "candidates": (ReviewCandidate(findings=(finding,)),),
        }
    )
    assert rank(snapshot(skin_type_claims=None), review_evidence=value).ranked[0].suitability == 0


@pytest.mark.parametrize(
    "age, current",
    [
        (timedelta(0), True),
        (timedelta(days=90), True),
        (timedelta(days=90, microseconds=1), False),
        (timedelta(microseconds=-1), False),
    ],
)
def test_optional_scoring_evidence_uses_inclusive_ninety_day_window(age, current):
    value = snapshot()
    value = value.model_copy(
        update={
            "observations": tuple(
                o.model_copy(update={"retrieved_at": NOW - age, "verified_at": NOW - age})
                if o.field_name in {"skin_type_claims", "rating", "review_count"}
                else o
                for o in value.observations
            )
        }
    )
    score = rank(value, review_evidence=review_evidence(skin="dry")).ranked[0]
    assert (score.suitability > 0) is current
    assert bool(score.review_details.rating_evidence_ids) is current
    assert score.review_details.basis == ("source_aggregate" if current else "sample_ratings")


def test_historical_policy_cannot_label_new_ninety_day_results():
    from schemas.ranking_scores import ScoringPolicy

    historical = ScoringPolicy(version="ranking-proposed-v1", optional_freshness_days=30)
    with pytest.raises(RankingInputError, match="Invalid ranking inputs"):
        rank(policy=historical)
