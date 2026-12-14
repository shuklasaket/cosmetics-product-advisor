"""Synthetic evidence for US-013 AC-3/AC-4, never a genuine seed catalog."""

from copy import deepcopy
from datetime import UTC
from decimal import Decimal

import pytest
from pydantic import ValidationError

from schemas.catalog import CatalogEnvelope

STAMP = "2026-10-19T10:00:00Z"


def observation(field: str, value: object, *, source: str = "maker", suffix: str = "") -> dict:
    return {
        "evidence_id": f"e-{field}{suffix}",
        "product_id": "synthetic-50ml",
        "source_id": source,
        "field_name": field,
        "value": value,
        "source_reference": "https://example.test/facts",
        "retrieved_at": STAMP,
        "verified_at": STAMP,
        "content_version": "sha256:synthetic",
        "snapshot_id": "snapshot-1",
        "validation_status": "verified",
        **({"country": "India", "currency": "INR"} if field == "price_paise" else {}),
    }


def select(field: str, ids: list[str] | None = None, status: str = "selected") -> dict:
    return {
        "product_id": "synthetic-50ml",
        "field_name": field,
        "status": status,
        "evidence_ids": ids or [f"e-{field}"],
        "policy_version": "explicit-selection-v1",
    }


def source(source_id: str) -> dict:
    return {
        "source_id": source_id,
        "source_type": "document",
        "source_reference": "document:synthetic-permission-record",
        "access_conditions": "Synthetic test only",
        "reuse_conditions": "Synthetic test only",
        "permission_reference": "document:synthetic-terms",
        "attribution": "Synthetic fixture",
        "last_checked": STAMP,
        "enabled": True,
    }


def catalog() -> dict:
    identity = {
        "brand": "Synthetic Brand",
        "name": "Synthetic Screen",
        "category": "sunscreen",
        "variant": "formulation-a-50ml",
        "pack_size": "50 ml",
    }
    facts = {
        **identity,
        "availability": ["India"],
        "price_paise": 80_000,
        "skin_type_claims": ["oily"],
        "rating": {"score": "4.2", "scale_min": "0", "scale_max": "5"},
        "review_count": 12,
        "ingredient_declaration": "Synthetic A, B",
        "ingredient_completeness": "complete",
        "sponsorship": "unknown",
    }
    observations = [
        observation(
            k, v, source="retailer" if k in ("price_paise", "rating", "review_count") else "maker"
        )
        for k, v in facts.items()
    ]
    return {
        "contract_version": "catalog-v1",
        "sources": [source("maker"), source("retailer")],
        "products": [{"product_id": "synthetic-50ml", **identity}],
        "observations": observations,
        "resolutions": [select(k) for k in facts],
    }


def test_round_trip_preserves_field_sources_and_typed_values() -> None:
    value = CatalogEnvelope.model_validate(catalog())
    assert CatalogEnvelope.model_validate_json(value.model_dump_json()) == value
    by_field = {o.field_name: o for o in value.observations}
    assert by_field["price_paise"].value == 80_000
    assert by_field["price_paise"].source_id == "retailer"
    assert by_field["ingredient_declaration"].source_id == "maker"
    assert by_field["rating"].value.score == Decimal("4.2")
    assert all(o.verified_at.tzinfo == UTC for o in value.observations)


def test_missing_optional_facts_remain_unknown_without_synthetic_defaults() -> None:
    data = catalog()
    required = {"brand", "name", "category", "variant"}
    data["products"][0]["pack_size"] = None
    data["observations"] = [o for o in data["observations"] if o["field_name"] in required]
    data["resolutions"] = [r for r in data["resolutions"] if r["field_name"] in required]
    value = CatalogEnvelope.model_validate(data)
    assert value.products[0].pack_size is None
    assert len(value.resolutions) == 4


@pytest.mark.parametrize(
    "field",
    [
        "price_paise",
        "availability",
        "skin_type_claims",
        "rating",
        "review_count",
        "ingredient_declaration",
        "ingredient_completeness",
        "sponsorship",
        "pack_size",
    ],
)
def test_explicit_null_observations_are_unknown(field: str) -> None:
    data = catalog()
    next(o for o in data["observations"] if o["field_name"] == field)["value"] = None
    if field == "pack_size":
        data["products"][0]["pack_size"] = None
    CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("price_paise", True),
        ("price_paise", "80000"),
        ("price_paise", 80000.1),
        ("price_paise", -1),
        ("review_count", -1),
        ("review_count", True),
        ("availability", "India"),
        ("availability", [""]),
        ("skin_type_claims", ["other"]),
        ("ingredient_declaration", ""),
        ("ingredient_completeness", "safe"),
        ("sponsorship", False),
        ("sponsorship", "sponsored"),
        ("rating", {"score": "4.2"}),
        ("rating", {"score": "6", "scale_min": "0", "scale_max": "5"}),
        ("rating", {"score": "NaN", "scale_min": "0", "scale_max": "5"}),
        ("rating", {"score": True, "scale_min": 0, "scale_max": 5}),
        ("rating", {"score": 0, "scale_min": 5, "scale_max": 5}),
    ],
)
def test_invalid_fact_types_units_and_ranges_fail(field: str, bad: object) -> None:
    data = catalog()
    next(o for o in data["observations"] if o["field_name"] == field)["value"] = bad
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize("part", ["products", "sources", "observations", "resolutions"])
def test_duplicate_ids_or_resolution_keys_are_rejected(part: str) -> None:
    data = catalog()
    data[part].append(deepcopy(data[part][0]))
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize("missing", ["brand", "name", "category", "variant"])
def test_missing_identity_or_identity_provenance_is_rejected(missing: str) -> None:
    data = catalog()
    data["products"][0].pop(missing)
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)
    data = catalog()
    data["resolutions"] = [r for r in data["resolutions"] if r["field_name"] != missing]
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize(
    "field",
    [
        "source_id",
        "source_reference",
        "retrieved_at",
        "verified_at",
        "content_version",
        "snapshot_id",
    ],
)
def test_missing_observation_provenance_is_rejected(field: str) -> None:
    data = catalog()
    data["observations"][0].pop(field)
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)


@pytest.mark.parametrize(
    "field",
    [
        "source_reference",
        "access_conditions",
        "reuse_conditions",
        "permission_reference",
        "attribution",
        "last_checked",
    ],
)
def test_missing_source_permission_metadata_is_rejected(field: str) -> None:
    data = catalog()
    data["sources"][0].pop(field)
    with pytest.raises(ValidationError):
        CatalogEnvelope.model_validate(data)
