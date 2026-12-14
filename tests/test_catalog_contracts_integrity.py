"""Regression cases split by responsibility; shared fixtures retain one definition."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from test_catalog_contracts import catalog as catalog
from test_catalog_contracts import observation as observation
from test_catalog_contracts import source as source

from schemas.catalog import CatalogEnvelope


@pytest.mark.parametrize(
    "change",
    [
        "source",
        "product",
        "evidence",
        "field",
        "disabled",
        "unverified",
        "identity-value",
        "cross-variant",
    ],
)
def test_invalid_cross_record_links_are_rejected(change: str) -> None:
    data = catalog()
    if change == "source":
        data["observations"][0]["source_id"] = "missing"
    if change == "product":
        data["observations"][0]["product_id"] = "missing"
    if change == "evidence":
        data["resolutions"][0]["evidence_ids"] = ["missing"]
    if change == "field":
        data["resolutions"][0]["evidence_ids"] = ["e-name"]
    if change == "disabled":
        data["sources"][0]["enabled"] = False
    if change == "unverified":
        data["observations"][0]["validation_status"] = "unverified"
    if change == "identity-value":
        data["observations"][0]["value"] = "Other brand"
    if change == "cross-variant":
        product = deepcopy(data["products"][0])
        product["product_id"] = "synthetic-100ml"
        product["variant"] = "formulation-a-100ml"
        data["products"].append(product)
        data["observations"][0]["product_id"] = "synthetic-100ml"
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


def test_conflicting_observations_need_explicit_resolution() -> None:
    data = catalog()
    data["observations"].append(observation("price_paise", 90_000, suffix="-other"))
    resolution = next(r for r in data["resolutions"] if r["field_name"] == "price_paise")
    resolution["evidence_ids"] = ["e-price_paise", "e-price_paise-other"]
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)
    resolution["status"] = "unresolved"
    value = CatalogEnvelope.model_validate(data)
    assert (
        next(r for r in value.resolutions if r.field_name == "price_paise").status == "unresolved"
    )
    assert len([o for o in value.observations if o.field_name == "price_paise"]) == 2
    resolution["status"] = "selected"
    resolution["evidence_ids"] = ["e-price_paise-other"]
    CatalogEnvelope.model_validate(data)  # explicit selection; both observations retained


@pytest.mark.parametrize("field", ["source_id", "snapshot_id"])
def test_rating_and_count_need_the_same_source_snapshot(field: str) -> None:
    data = catalog()
    next(o for o in data["observations"] if o["field_name"] == "review_count")[field] = (
        "maker" if field == "source_id" else "other-snapshot"
    )
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize("timestamp", ["2026-10-19T10:00:00", 1_000_000, True])
def test_naive_or_numeric_timestamps_are_rejected(timestamp: object) -> None:
    data = catalog()
    data["observations"][0]["retrieved_at"] = timestamp
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


def test_offsets_normalize_to_utc_and_chronology_is_validated() -> None:
    data = catalog()
    data["observations"][0]["retrieved_at"] = datetime(
        2026, 10, 19, 15, 30, tzinfo=timezone(timedelta(hours=5.5))
    )
    value = CatalogEnvelope.model_validate(data)
    assert value.observations[0].retrieved_at == datetime(2026, 10, 19, 10, tzinfo=UTC)
    data["observations"][0]["verified_at"] = "2026-10-18T10:00:00Z"
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize(
    "mutation",
    [
        "wrong-version",
        "personal",
        "ambiguous-variant",
        "no-resolution",
        "price-currency",
        "unsafe-reference",
        "empty-selection",
    ],
)
def test_unsupported_or_ambiguous_envelopes_are_rejected(mutation: str) -> None:
    data = catalog()
    if mutation == "wrong-version":
        data["contract_version"] = "catalog-v2"
    if mutation == "personal":
        data["budget_inr"] = "800"
    if mutation == "ambiguous-variant":
        product = deepcopy(data["products"][0])
        product["product_id"] = "another-id"
        data["products"].append(product)
    if mutation == "no-resolution":
        data["resolutions"].pop()
    if mutation == "price-currency":
        next(o for o in data["observations"] if o["field_name"] == "price_paise")["currency"] = None
    if mutation == "unsafe-reference":
        data["observations"][0]["source_reference"] = "javascript:bad"
    if mutation == "empty-selection":
        data["resolutions"][0]["evidence_ids"] = []
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize("status", ["yes", "no", "unknown"])
def test_all_sponsorship_states_are_preserved(status: str) -> None:
    data = catalog()
    next(o for o in data["observations"] if o["field_name"] == "sponsorship")["value"] = status
    value = CatalogEnvelope.model_validate(data)
    assert value.resolved_value("synthetic-50ml", "sponsorship") == status


def test_unresolved_evidence_never_becomes_a_canonical_value() -> None:
    data = catalog()
    next(r for r in data["resolutions"] if r["field_name"] == "price_paise")["status"] = (
        "unresolved"
    )
    value = CatalogEnvelope.model_validate(data)
    assert value.resolved_value("synthetic-50ml", "price_paise") is None
    assert value.resolved_value("missing-product", "rating") is None
    assert value.resolved_value("synthetic-50ml", "pack_size") == "50 ml"


def test_distinct_pack_cannot_reuse_product_identity() -> None:
    data = catalog()
    product = deepcopy(data["products"][0])
    product.update(variant="formulation-a-100ml", pack_size="100 ml")
    data["products"].append(product)
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


def test_equal_selected_values_can_share_support_but_conflicts_remain_in_history() -> None:
    data = catalog()
    data["observations"].append(observation("price_paise", 80_000, suffix="-same"))
    next(r for r in data["resolutions"] if r["field_name"] == "price_paise")["evidence_ids"].append(
        "e-price_paise-same"
    )
    value = CatalogEnvelope.model_validate(data)
    assert value.resolved_value("synthetic-50ml", "price_paise") == 80_000


def test_disabled_unreferenced_source_is_not_assumed_approved() -> None:
    data = catalog()
    disabled = source("not-in-use")
    disabled["enabled"] = False
    data["sources"].append(disabled)
    assert CatalogEnvelope.model_validate(data).sources[-1].enabled is False


def test_schema_errors_do_not_expose_unrecognized_keys_or_payloads() -> None:
    data = catalog()
    data["observations"][0]["synthetic-private-key"] = "synthetic-private-value"
    with pytest.raises(ValidationError) as caught:
        CatalogEnvelope.model_validate(data)
    messages = CatalogEnvelope.validation_messages(caught.value)
    assert messages == ("observations: Remove unsupported fields.",)


def test_unknown_pack_size_cannot_hide_a_second_id_for_the_same_variant() -> None:
    data = catalog()
    second_id = "synthetic-duplicate-variant"
    product = deepcopy(data["products"][0])
    product.update(product_id=second_id, pack_size=None)
    data["products"].append(product)
    for original in list(data["observations"]):
        if original["field_name"] == "pack_size":
            continue
        other = deepcopy(original)
        other.update(product_id=second_id, evidence_id="other-" + original["evidence_id"])
        data["observations"].append(other)
    for original in list(data["resolutions"]):
        if original["field_name"] == "pack_size":
            continue
        other = deepcopy(original)
        other.update(
            product_id=second_id, evidence_ids=["other-" + e for e in original["evidence_ids"]]
        )
        data["resolutions"].append(other)
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)
