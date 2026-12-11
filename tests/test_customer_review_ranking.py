"""US-132: synthetic review quality, coverage and hard-constraint vectors."""

from decimal import Decimal

from test_ranking_scores import PID, rank, request, review_evidence, snapshot

from schemas.ranking_scores import ReviewScoringEvidence


def test_sample_stars_score_without_inventing_source_aggregates():
    evidence = review_evidence(5)
    result = rank(snapshot(rating=None, review_count=None), review_evidence=evidence)
    score = result.ranked[0]
    assert score.review == Decimal("37.5")
    assert score.review_details.basis == "sample_ratings"
    assert score.review_details.sample_rating_count == 5
    assert score.review_details.sample_rating_mean == 5
    assert score.review_details.source_count is None
    assert score.review_details.rating_evidence_ids == ()


def test_supported_sentiment_scores_without_stars_and_unknown_stays_zero():
    evidence = review_evidence(5)
    sample = evidence.sample.model_copy(
        update={
            "reviews": tuple(r.model_copy(update={"rating": None}) for r in evidence.sample.reviews)
        }
    )
    evidence = evidence.model_copy(update={"sample": sample})
    score = rank(snapshot(rating=None, review_count=None), review_evidence=evidence).ranked[0]
    assert score.review > 0
    assert score.review_details.basis == "validated_sentiment"
    assert score.review_details.sample_rating_mean is None
    unknown = evidence.model_copy(update={"candidates": ()})
    assert (
        rank(snapshot(rating=None, review_count=None), review_evidence=unknown).ranked[0].review
        == 0
    )


def test_minimum_unique_collected_or_analyzed_filter_never_relaxes_budget():
    evidence = review_evidence(5, duplicate=True)
    req = request(review_filter={"minimum": 5, "basis": "collected"})
    assert len(rank(req=req, review_evidence=evidence).ranked) == 1
    assert rank(req=request(review_filter={"minimum": 6}), review_evidence=evidence).ranked == ()
    assert rank(snapshot(price_paise=80_001), req, review_evidence=evidence).ranked == ()
    raw = ReviewScoringEvidence(sample=evidence.sample)
    assert rank(req=req, review_evidence=raw).ranked
    analyzed = request(review_filter={"minimum": 5, "basis": "analyzed"})
    assert rank(req=analyzed, review_evidence=raw).ranked == ()
    assert rank(req=analyzed, review_evidence=evidence).ranked


def test_best_customer_review_fallback_can_promote_outside_initial_top_five():
    value = snapshot(7, rating=None, review_count=None)
    # Only the otherwise last (less affordable) candidate has real review evidence.
    pid = PID + "-6"
    product = next(p for p in value.products if p.product_id == pid)
    evidence = review_evidence(5)
    evidence = evidence.model_copy(
        update={
            "sample": evidence.sample.model_copy(
                update={
                    "reviews": tuple(
                        r.model_copy(
                            update={
                                "product_id": pid,
                                "variant_id": pid,
                                "variant_label": product.variant,
                                "rating": None,
                            }
                        )
                        for r in evidence.sample.reviews
                    ),
                    "source_aggregates": tuple(
                        a.model_copy(update={"product_id": pid})
                        for a in evidence.sample.source_aggregates
                    ),
                }
            ),
            "candidates": (),
        }
    )
    result = rank(value, review_evidence=evidence)
    assert result.selection_mode == "customer_reviews_fallback"
    assert result.shortlist[0].product_id == pid
    assert result.shortlist[0].review == Decimal(0)  # Coverage cannot invent positivity.
    assert result.shortlist[0].review_details.unique_count == 5
    assert rank(value).selection_mode == "comparative_fit"


def test_sample_quality_ties_are_stable_and_duplicate_text_has_zero_weight():
    evidence = review_evidence(5, duplicate=True)
    first = rank(snapshot(rating=None, review_count=None), review_evidence=evidence).ranked[0]
    assert first.review_details.sample_rating_count == 5
    assert first.review_details.unique_count == 5
    assert first.review_details.sample_rating_review_ids


def test_review_fallback_orders_by_real_quality_and_never_promotes_over_budget():
    from schemas.catalog import Rating

    value = snapshot(8, rating=None, review_count=None)
    reviewed_ids = {PID + "-6", PID + "-7"}
    value = value.model_copy(
        update={
            "observations": tuple(
                o.model_copy(update={"value": None})
                if o.product_id in reviewed_ids and o.field_name == "skin_type_claims"
                else o
                for o in value.observations
            )
        }
    )
    parts = []
    for index, pid in enumerate(sorted(reviewed_ids)):
        original = review_evidence(5).sample
        product = next(p for p in value.products if p.product_id == pid)
        parts.append(
            original.model_copy(
                update={
                    "reviews": tuple(
                        r.model_copy(
                            update={
                                "review_id": r.review_id + f"-p{index}",
                                "product_id": pid,
                                "variant_id": pid,
                                "variant_label": product.variant,
                                "rating": Rating(
                                    score=Decimal(5 if index == 0 else 1),
                                    scale_min=Decimal(1),
                                    scale_max=Decimal(5),
                                ),
                            }
                        )
                        for r in original.reviews
                    ),
                    "source_aggregates": tuple(
                        a.model_copy(update={"product_id": pid}) for a in original.source_aggregates
                    ),
                }
            )
        )
    sample = parts[0].model_copy(
        update={
            "reviews": tuple(r for part in parts for r in part.reviews),
            "source_aggregates": tuple(a for part in parts for a in part.source_aggregates),
        }
    )
    evidence = ReviewScoringEvidence(sample=sample)
    result = rank(value, review_evidence=evidence)
    assert result.selection_mode == "customer_reviews_fallback"
    assert [s.product_id for s in result.shortlist[:2]] == sorted(reviewed_ids)
    assert [s.review for s in result.shortlist[:2]] == [Decimal("37.5"), Decimal("12.5")]
    changed = value.model_copy(
        update={
            "observations": tuple(
                o.model_copy(update={"value": 80_001})
                if o.product_id == PID + "-6" and o.field_name == "price_paise"
                else o
                for o in value.observations
            )
        }
    )
    assert rank(changed, review_evidence=evidence).shortlist[0].product_id == PID + "-7"
    assert PID + "-6" not in {s.product_id for s in rank(changed, review_evidence=evidence).ranked}
