"""US-064: synthetic review records and temporary SQLite only."""

import json
from copy import deepcopy
from pathlib import Path

from test_catalog_contracts import catalog

from repositories.catalog import CatalogRepository, migrate
from repositories.reviews import ReviewRepository
from schemas.catalog import CatalogEnvelope
from services.review_import import import_review_sample, stable_review_id


def sample() -> dict:
    return {
        "contract_version": "reviews-v1",
        "sample_id": "synthetic-sample-v1",
        "collection_date": "2026-10-19",
        "source_aggregates": [
            {
                "product_id": "synthetic-50ml",
                "source_id": "synthetic-source",
                "source_reference": "https://example.test/reviews",
                "source_total_count": 4,
            }
        ],
        "reviews": [
            {
                "review_id": "synthetic-review-1",
                "product_id": "synthetic-50ml",
                "variant_id": "synthetic-50ml",
                "variant_label": "formulation-a-50ml",
                "source_id": "synthetic-source",
                "source_reference": "https://example.test/reviews",
                "review_date": "2026-10-01",
                "text": "The synthetic lotion absorbs smoothly and feels light.",
                "rating": {"score": "5", "scale_min": "1", "scale_max": "5"},
                "explicit_skin_types": ["oily"],
            },
            {
                "review_id": "synthetic-review-2",
                "product_id": "synthetic-50ml",
                "variant_id": "synthetic-50ml",
                "variant_label": "formulation-a-50ml",
                "source_id": "synthetic-source",
                "source_reference": "https://example.test/reviews",
                "review_date": "2026-10-02",
                "text": "The texture is light and absorbs smoothly for me.",
                "rating": None,
                "explicit_skin_types": [],
            },
        ],
    }


def setup_database(tmp_path: Path) -> tuple[Path, CatalogEnvelope]:
    database = tmp_path / "catalog.db"
    migrate(database)
    catalog_value = CatalogEnvelope.model_validate(catalog())
    CatalogRepository(database).save(catalog_value)
    return database, catalog_value


def write_sample(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "reviews.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_import_round_trips_provenance_and_strips_reviewer_identifiers(tmp_path: Path) -> None:
    database, catalog_value = setup_database(tmp_path)
    data = sample()
    data["reviews"][0]["reviewer_name"] = "Synthetic Person"

    report = import_review_sample(write_sample(tmp_path, data), database, catalog_value)

    stored = ReviewRepository(database).read()
    assert report.status == "committed"
    assert report.committed
    assert report.collected_count == report.unique_count == 2
    assert report.reviewer_identifier_count_removed == 1
    assert stored is not None
    assert stored.reviews[0].product_id == stored.reviews[0].variant_id == "synthetic-50ml"
    assert stored.reviews[0].source_reference == "https://example.test/reviews"
    assert stored.reviews[0].explicit_skin_types == ("oily",)
    assert "reviewer_name" not in stored.model_dump_json()
    assert "Synthetic Person" not in report.model_dump_json()


def test_exact_duplicate_records_collapse_and_counts_reconcile(tmp_path: Path) -> None:
    database, catalog_value = setup_database(tmp_path)
    data = sample()
    duplicate = deepcopy(data["reviews"][0])
    duplicate["review_id"] = "synthetic-review-copy"
    data["reviews"].append(duplicate)

    report = import_review_sample(write_sample(tmp_path, data), database, catalog_value)

    assert report.status == "committed"
    assert report.collected_count == 3
    assert report.unique_count == 2
    assert report.exact_duplicate_count == 1
    assert report.source_total_count == 4
    assert report.unprocessed_count == 1
    product = report.products[0]
    assert (product.source_total_count, product.collected_count, product.unique_count) == (4, 3, 2)
    assert (product.failed_count, product.unprocessed_count) == (0, 1)
    assert len(ReviewRepository(database).read().reviews) == 2


def test_invalid_mapping_or_provenance_keeps_previous_sample(tmp_path: Path) -> None:
    database, catalog_value = setup_database(tmp_path)
    assert import_review_sample(write_sample(tmp_path, sample()), database, catalog_value).committed
    previous = ReviewRepository(database).read()
    invalid = sample()
    invalid["reviews"][0]["variant_label"] = "other formulation"
    del invalid["reviews"][1]["source_reference"]

    report = import_review_sample(write_sample(tmp_path, invalid), database, catalog_value)

    assert report.status == "rejected"
    assert report.failed_count == 2
    assert any("variant" in issue for issue in report.issues)
    assert any("source_reference" in issue for issue in report.issues)
    assert ReviewRepository(database).read() == previous


def test_invalid_row_without_product_still_counts_as_failed(tmp_path: Path) -> None:
    database, catalog_value = setup_database(tmp_path)
    data = sample()
    data["reviews"].append({"text": "An invalid row with no provenance."})

    report = import_review_sample(write_sample(tmp_path, data), database, catalog_value)

    assert report.status == "rejected"
    assert report.collected_count == 3
    assert report.unique_count == 2
    assert report.failed_count == 1
    assert report.products[0].failed_count == 0


def test_database_write_failure_keeps_previous_sample(tmp_path: Path) -> None:
    from repositories.catalog import connection

    database, catalog_value = setup_database(tmp_path)
    assert import_review_sample(write_sample(tmp_path, sample()), database, catalog_value).committed
    previous = ReviewRepository(database).read()
    with connection(database) as con:
        con.execute(
            "CREATE TRIGGER fail_review_insert BEFORE INSERT ON reviews "
            "BEGIN SELECT RAISE(ABORT, 'injected'); END"
        )
    incoming = sample()
    incoming["sample_id"] = "synthetic-sample-v2"
    incoming["reviews"][0]["text"] = "A replacement review with different text."

    report = import_review_sample(write_sample(tmp_path, incoming), database, catalog_value)

    assert report.status == "failed"
    assert not report.committed
    assert ReviewRepository(database).read() == previous


def test_reused_id_with_changed_content_is_rejected(tmp_path: Path) -> None:
    database, catalog_value = setup_database(tmp_path)
    assert import_review_sample(write_sample(tmp_path, sample()), database, catalog_value).committed
    previous = ReviewRepository(database).read()
    invalid = sample()
    invalid["reviews"][1]["review_id"] = invalid["reviews"][0]["review_id"]

    report = import_review_sample(write_sample(tmp_path, invalid), database, catalog_value)

    assert report.status == "rejected"
    assert any("stable review ID" in issue for issue in report.issues)
    assert ReviewRepository(database).read() == previous


def test_repetitive_text_is_flagged_without_fraud_language(tmp_path: Path) -> None:
    database, catalog_value = setup_database(tmp_path)
    data = sample()
    data["reviews"][0]["text"] = (
        "This synthetic review says the lotion feels smooth and light every day."
    )
    data["reviews"][1]["text"] = (
        "This synthetic review says the lotion feels smooth and light each day."
    )

    report = import_review_sample(write_sample(tmp_path, data), database, catalog_value)

    assert report.status == "committed"
    assert report.near_duplicate_pair_count == 1
    assert "fraud" not in report.model_dump_json().casefold()


def test_stable_review_id_does_not_depend_on_reviewer_identity() -> None:
    assert stable_review_id(
        "https://example.test/reviews", "2026-10-01", "  A review text  "
    ) == stable_review_id("https://example.test/reviews", "2026-10-01", "a review text")
