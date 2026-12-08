"""Synthetic US-073 hard-policy vectors, never consumer evidence."""

from datetime import UTC, datetime

import pytest
from test_catalog_contracts import catalog
from test_personal_exclusions import rules

from schemas.catalog import CatalogEnvelope
from schemas.requirements import UserRequirements
from services.ranking_eligibility import evaluate_eligibility

NOW = datetime(2026, 10, 19, 12, tzinfo=UTC)


def request(**changes: object) -> UserRequirements:
    return UserRequirements.model_validate(
        {"category": "sunscreen", "skin_type": "oily", "budget_inr": "800", **changes}
    )


def evidence(**facts: object) -> CatalogEnvelope:
    data = catalog()
    for item in data["observations"]:
        if item["field_name"] in facts:
            item["value"] = facts[item["field_name"]]
    return CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize(
    ("price", "budget", "eligible"),
    [(79_999, "800", True), (80_000, "800", True), (80_001, "800", False), (0, "0", True)],
)
def test_inclusive_exact_budget(price: int, budget: str, eligible: bool) -> None:
    result = evaluate_eligibility(
        request(budget_inr=budget), evidence(price_paise=price), rules(), now=NOW
    )
    assert bool(result.eligible) is eligible
    assert len(result.candidates) == 1
    if not eligible:
        assert result.excluded[0].reason_codes == ("over_budget",)


@pytest.mark.parametrize(
    ("facts", "reason"),
    [
        ({"availability": []}, "not_available_in_india"),
        ({"availability": None}, "unknown_availability"),
        ({"price_paise": None}, "unknown_price"),
        ({"ingredient_declaration": None}, "incomplete_ingredient_evidence"),
        ({"ingredient_completeness": "partial"}, "incomplete_ingredient_evidence"),
    ],
)
def test_missing_and_negative_facts_withhold(facts: dict, reason: str) -> None:
    result = evaluate_eligibility(request(), evidence(**facts), rules(), now=NOW)
    assert not result.eligible
    assert reason in result.candidates[0].reason_codes


def test_category_and_personal_checks_are_not_invented() -> None:
    result = evaluate_eligibility(request(category="moisturiser"), evidence(), rules(), now=NOW)
    assert result.excluded[0].reason_codes == ("category_mismatch",)
    exact = evaluate_eligibility(request(exclusions=("synthetic a",)), evidence(), rules(), now=NOW)
    assert "personal_exclusion_match" in exact.excluded[0].reason_codes
    ambiguous = evaluate_eligibility(request(exclusions=("gentle",)), evidence(), rules(), now=NOW)
    assert ambiguous.excluded == ()
    assert ambiguous.verification_required[0].reason_codes == ("personal_clarification_required",)
    assert ambiguous.candidates[0].personal.findings[0].matched_declarations == ()
    alias = evaluate_eligibility(
        request(exclusions=("Hexachlorophene",)),
        evidence(ingredient_declaration="Water, Hexachlorophene USP"),
        rules(),
        now=NOW,
    )
    assert set(alias.excluded[0].reason_codes) == {
        "personal_exclusion_match",
        "prohibited_ingredient",
    }


def test_restriction_conditions_and_mismatched_screening_are_checked() -> None:
    from test_ingredient_screening_completion import rule_set

    from services.ingredient_screening import screening_input_from_catalog
    from services.ranking_eligibility import EligibilityInputError

    value = evidence(ingredient_declaration="Water, Synthetic B")
    base = screening_input_from_catalog(value, "synthetic-50ml")
    for changes, expected in [
        ({}, "requires_verification"),
        ({"failed_conditions": ("leave_on",)}, "excluded"),
        ({"conditions": ("leave_on",)}, "eligible"),
    ]:
        result = evaluate_eligibility(
            request(),
            value,
            rule_set(),
            now=NOW,
            screening_inputs=(base.model_copy(update=changes),),
        )
        assert result.candidates[0].status == expected
    for changes in (
        {"product_id": "other"},
        {"declaration": "Water"},
        {"evidence_version": "wrong"},
    ):
        with pytest.raises(EligibilityInputError, match="Invalid eligibility inputs"):
            evaluate_eligibility(
                request(),
                value,
                rule_set(),
                now=NOW,
                screening_inputs=(base.model_copy(update=changes),),
            )


@pytest.mark.parametrize("field", ["price_paise", "availability"])
def test_ninety_day_boundary_and_future_evidence(field: str) -> None:
    from datetime import timedelta

    for offset, reason in [
        (timedelta(days=0), None),
        (timedelta(days=90), None),
        (
            timedelta(days=90, microseconds=1),
            f"stale_{'price' if field == 'price_paise' else field}",
        ),
        (timedelta(seconds=-1), "future_critical_evidence"),
    ]:
        data = catalog()
        for item in data["observations"]:
            if item["field_name"] == field:
                item["retrieved_at"] = item["verified_at"] = (NOW - offset).isoformat()
        result = evaluate_eligibility(
            request(), CatalogEnvelope.model_validate(data), rules(), now=NOW
        )
        if reason:
            assert reason in result.verification_required[0].reason_codes
        else:
            assert result.eligible


@pytest.mark.parametrize(
    "field", ["price_paise", "availability", "ingredient_declaration", "ingredient_completeness"]
)
def test_unresolved_and_unverified_critical_evidence_cannot_use_precedence(field: str) -> None:
    data = catalog()
    for source in data["sources"]:
        source["source_type"] = "retailer" if source["source_id"] == "retailer" else "manufacturer"
    for resolution in data["resolutions"]:
        if resolution["field_name"] == field:
            resolution["status"] = "unresolved"
    for item in data["observations"]:
        if item["field_name"] == field:
            item["validation_status"] = "unverified"
    result = evaluate_eligibility(request(), CatalogEnvelope.model_validate(data), rules(), now=NOW)
    assert not result.eligible
    assert "unverified_critical_evidence" in result.verification_required[0].reason_codes


def test_complete_partitions_reproducibility_and_source_immutability() -> None:
    from copy import deepcopy

    from pydantic import ValidationError

    data = catalog()
    other = deepcopy(data)
    other["products"][0]["product_id"] = "second-product"
    other["products"][0]["variant"] = "second-variant"
    for item in other["observations"]:
        item["product_id"] = "second-product"
        item["evidence_id"] += "-second"
        if item["field_name"] == "variant":
            item["value"] = "second-variant"
        if item["field_name"] == "price_paise":
            item["value"] = 90_000
    for item in other["resolutions"]:
        item["product_id"] = "second-product"
        item["evidence_ids"] = [value + "-second" for value in item["evidence_ids"]]
    for key in ("products", "observations", "resolutions"):
        data[key].extend(other[key])
    value, req, rule_set = CatalogEnvelope.model_validate(data), request(), rules()
    before = (value.model_dump_json(), req.model_dump_json(), rule_set.model_dump_json())
    result = evaluate_eligibility(req, value, rule_set, now=NOW)
    assert len(result.eligible) == len(result.excluded) == 1
    assert not result.verification_required
    assert (
        result.model_dump_json()
        == evaluate_eligibility(req, value, rule_set, now=NOW).model_dump_json()
    )
    assert before == (value.model_dump_json(), req.model_dump_json(), rule_set.model_dump_json())
    with pytest.raises(ValidationError):
        result.candidates[0].status = "eligible"
    assert (
        evaluate_eligibility(
            req,
            CatalogEnvelope.model_validate(
                catalog() | {"products": [], "observations": [], "resolutions": []}
            ),
            rule_set,
            now=NOW,
        ).candidates
        == ()
    )


def test_invalid_constructed_nested_inputs_raise_only_fixed_diagnostics(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from services.ranking_eligibility import EligibilityInputError

    value = evidence()
    private = "PRIVATE_SENTINEL_DO_NOT_LOG"
    tampered = value.model_copy(
        update={
            "observations": (
                value.observations[0].model_copy(update={"product_id": private}),
                *value.observations[1:],
            )
        }
    )
    bad_request = request().model_copy(update={"country": private})
    for req, snap, rule_set, time in [
        (request(), tampered, rules(), NOW),
        (bad_request, value, rules(), NOW),
        (request(), value, rules().model_copy(update={"version": ""}), NOW),
        (request(), value, rules(), NOW.replace(tzinfo=None)),
    ]:
        with pytest.raises(EligibilityInputError) as error:
            evaluate_eligibility(req, snap, rule_set, now=time)
        assert str(error.value) == "Invalid eligibility inputs; reload validated snapshots."
        assert error.value.__suppress_context__
    assert private not in caplog.text


def test_sponsorship_does_not_change_partitions_and_stale_ingredients_remain_evidence() -> None:
    from datetime import timedelta

    for sponsorship in ("yes", "no", "unknown", None):
        value = evidence(sponsorship=sponsorship)
        result = evaluate_eligibility(request(), value, rules(), now=NOW)
        assert result.eligible[0].reason_codes == ()
    data = catalog()
    for item in data["observations"]:
        if item["field_name"].startswith("ingredient_"):
            item["retrieved_at"] = item["verified_at"] = (NOW - timedelta(days=31)).isoformat()
    assert evaluate_eligibility(
        request(), CatalogEnvelope.model_validate(data), rules(), now=NOW
    ).eligible


def test_scoring_consumer_rejects_forged_or_stale_handoff() -> None:
    from services.ranking_eligibility import EligibilityInputError, validate_eligibility_result

    req, value, rule_set = request(), evidence(price_paise=90_000), rules()
    result = evaluate_eligibility(req, value, rule_set, now=NOW)
    assert validate_eligibility_result(result, req, value, rule_set, now=NOW) == result
    forged = result.model_copy(update={"candidates": ()})
    for handoff, current_req, current_value in [
        (forged, req, value),
        (result, request(budget_inr="1000"), value),
        (result, req, evidence(price_paise=0)),
    ]:
        with pytest.raises(EligibilityInputError, match="Invalid eligibility handoff"):
            validate_eligibility_result(handoff, current_req, current_value, rule_set, now=NOW)
