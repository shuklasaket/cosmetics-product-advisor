"""US-109 synthetic verification link selection and publication boundaries."""

import pytest
from pydantic import ValidationError
from test_personal_exclusions import rules
from test_ranking_eligibility import NOW, request
from test_ranking_scores import snapshot

from schemas.catalog import CatalogEnvelope
from schemas.controller import ControllerResult
from services.ranking_scores import rank_products
from services.withheld_products import verification_product_links


@pytest.mark.parametrize("reference", ["https://maker.test/product", "document:synthetic-facts"])
def test_verification_uses_stable_bounded_same_source_policy(reference):
    data = snapshot(7, ingredient_declaration=None).model_dump()
    for source in data["sources"]:
        source["source_type"] = "manufacturer" if source["source_id"] == "maker" else "retailer"
    for observation in data["observations"]:
        observation["source_reference"] = (
            reference
            if observation["source_id"] == "maker"
            else "https://aaa-retailer.test/product"
        )
    value = CatalogEnvelope.model_validate(data)
    ranking = rank_products(request(), value, rules(), now=NOW)
    rows = verification_product_links(value, tuple(reversed(ranking.eligibility.candidates)))
    assert [r.product_id for r in rows] == [
        c.product_id for c in ranking.eligibility.verification_required[:5]
    ]
    expected = reference if reference.startswith("https:") else "https://aaa-retailer.test/product"
    assert all(row.url == expected for row in rows)
    assert not ranking.ranked and not ranking.eligibility.excluded
    for observation in data["observations"]:
        observation["source_reference"] = "document:synthetic-facts"
    assert all(
        row.url is None
        for row in verification_product_links(
            CatalogEnvelope.model_validate(data), ranking.eligibility.candidates
        )
    )
    for facts in ({}, {"price_paise": 80_001}):
        other = snapshot(**facts)
        result = rank_products(request(), other, rules(), now=NOW)
        assert verification_product_links(other, result.eligibility.candidates) == ()


def test_verification_publication_rejects_unrelated_excess_and_failed_rows():
    value = snapshot(ingredient_declaration=None)
    ranking = rank_products(request(), value, rules(), now=NOW)
    rows = verification_product_links(value, ranking.eligibility.verification_required)
    published = ControllerResult(
        run_id="synthetic",
        request_version=1,
        status="empty",
        ranking=ranking,
        verification_products=rows,
    )
    assert published.verification_products == rows
    for updates in (
        {"status": "failed", "ranking": None},
        {"status": "cancelled", "ranking": None},
        {"status": "awaiting_input", "ranking": None},
        {"verification_products": (rows[0].model_copy(update={"product_id": "unrelated"}),)},
        {"verification_products": rows * 6},
        {"withheld_products": rows},
    ):
        with pytest.raises(ValidationError):
            ControllerResult.model_validate({**published.model_dump(), **updates})
