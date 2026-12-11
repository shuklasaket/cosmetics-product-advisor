"""US-132: transactional maintained review imports; synthetic fixtures only."""

import json
from datetime import date

from test_ranking_scores import PID, review_evidence, snapshot

from repositories.catalog import CatalogRepository, migrate
from repositories.reviews import ReviewRepository
from services.review_import import import_review_sample


def setup(tmp_path):
    database = tmp_path / "advisor.db"
    migrate(database)
    catalog = snapshot(2)
    CatalogRepository(database).save(catalog)
    initial = review_evidence(5).sample
    ReviewRepository(database).replace(initial)
    second = catalog.products[1]
    incoming = initial.model_copy(
        update={
            "sample_id": "second-product",
            "collection_date": date(2026, 10, 20),
            "reviews": tuple(
                r.model_copy(
                    update={
                        "review_id": r.review_id + "-second",
                        "product_id": second.product_id,
                        "variant_id": second.product_id,
                        "variant_label": second.variant,
                    }
                )
                for r in initial.reviews
            ),
            "source_aggregates": tuple(
                a.model_copy(update={"product_id": second.product_id})
                for a in initial.source_aggregates
            ),
        }
    )
    path = tmp_path / "incoming.json"
    path.write_text(incoming.model_dump_json())
    return database, catalog, path


def test_approved_merge_preserves_other_products_and_is_repeatable(tmp_path):
    database, catalog, path = setup(tmp_path)
    report = import_review_sample(
        path,
        database,
        catalog,
        mode="merge",
        approved_sources=("synthetic-source",),
        permission_reference="Private synthetic test",
    )
    assert report.status == "committed"
    stored = ReviewRepository(database).read()
    assert len(stored.reviews) == 10
    assert len({r.product_id for r in stored.reviews}) == 2
    dates = {a.product_id: a.collected_on for a in stored.source_aggregates}
    assert dates[PID] < dates[PID + "-1"]
    repeat = import_review_sample(
        path,
        database,
        catalog,
        mode="merge",
        approved_sources=("synthetic-source",),
        permission_reference="Private synthetic test",
    )
    assert repeat.status == "unchanged"


def test_preview_and_unapproved_or_conflicting_imports_preserve_current_sample(tmp_path):
    database, catalog, path = setup(tmp_path)
    before = ReviewRepository(database).read()
    assert import_review_sample(path, database, catalog, mode="merge").status == "rejected"
    preview = import_review_sample(
        path,
        database,
        catalog,
        mode="merge",
        dry_run=True,
        approved_sources=("synthetic-source",),
        permission_reference="Private synthetic test",
    )
    assert preview.status == "preview"
    assert ReviewRepository(database).read() == before

    data = json.loads(path.read_text())
    data["reviews"][0]["review_id"] = before.reviews[0].review_id
    path.write_text(json.dumps(data))
    rejected = import_review_sample(
        path,
        database,
        catalog,
        mode="merge",
        approved_sources=("synthetic-source",),
        permission_reference="Private synthetic test",
    )
    assert rejected.status == "failed"
    assert ReviewRepository(database).read() == before


def test_refresh_replaces_only_approved_product_source_and_preserves_dates(tmp_path):
    database, catalog, path = setup(tmp_path)
    options = {
        "approved_sources": ("synthetic-source",),
        "permission_reference": "Private synthetic test",
    }
    assert import_review_sample(path, database, catalog, mode="merge", **options).committed
    incoming = json.loads(path.read_text())
    incoming["collection_date"] = "2026-10-21"
    incoming["reviews"] = incoming["reviews"][:2]
    path.write_text(json.dumps(incoming))
    report = import_review_sample(path, database, catalog, mode="refresh", **options)
    assert report.committed
    stored = ReviewRepository(database).read()
    assert len(stored.reviews) == 7
    assert len([r for r in stored.reviews if r.product_id == PID]) == 5
    dates = {a.product_id: a.collected_on for a in stored.source_aggregates}
    assert dates[PID] == date(2026, 10, 19)
    assert dates[PID + "-1"] == date(2026, 10, 21)
