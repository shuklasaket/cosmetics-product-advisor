"""Explicit real-source journey; never turns historical imports into live evidence."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.refresh import RefreshRepository
from services.manual_refresh import ManualRefreshService, RefreshUnavailableError


def verify_refresh_journey(database: Path) -> dict[str, Any]:
    """Exercise five distinct reviewed products, preserving selections and old evidence.

    The caller explicitly authorizes network access. Use a disposable catalog copy:
    this runs the same public-ID-only service as the operator button and saves outcomes.
    Reports retain public outcome metadata, never raw responses or candidate values.
    """
    products: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "status": "failed",
        "executed_at": datetime.now(UTC).isoformat(),
        "evidence_kind": "actual manual-refresh service execution",
        "products": products,
    }
    repository = RefreshRepository(database)
    service = ManualRefreshService(database)
    try:
        before = CatalogRepository(database).read()
        targets = [p.product_id for p in before.products if repository.mappings(p.product_id)]
        if len(targets) != 5:
            report["failure"] = "exactly five distinct reviewed product targets are required"
            return report
        # Validate every target before dispatching any request.
        for product_id in targets:
            service.target(product_id)
        for product_id in targets:
            fetched = service.refresh(product_id)
            cached = service.refresh(product_id)
            outcomes = {o.outcome_id: o for o in repository.outcomes(product_id)}
            stored = outcomes.get(fetched.commit.outcome_id or "")
            warm = outcomes.get(cached.commit.outcome_id or "")
            observations = CatalogRepository(database).read().observations
            by_id = {o.evidence_id: o for o in observations}
            ids = fetched.refresh.evidence_ids
            provenance = bool(ids) and all(
                eid in by_id
                and by_id[eid].source_id == fetched.refresh.source_id
                and by_id[eid].product_id == product_id
                and by_id[eid].retrieved_at == fetched.refresh.retrieved_at
                and by_id[eid].validation_status == "unverified"
                for eid in ids
            )
            cache_dates = (
                bool(ids)
                and cached.refresh.evidence_ids == ids
                and (cached.refresh.retrieved_at is None)
            )
            accepted = (
                stored is not None
                and warm is not None
                and stored.decision == warm.decision == "accepted"
                and stored.fields == fetched.fields
                and warm.fields == cached.fields
            )
            passed = (
                fetched.refresh.status == "fetched"
                and cached.refresh.status == "cached"
                and 1 <= fetched.refresh.attempts <= 3
                and cached.refresh.attempts == 0
                and len(fetched.fields) == 4
                and all(field.status == "returned" for field in fetched.fields)
                and accepted
                and provenance
                and cache_dates
            )
            products.append(
                {
                    "product_id": product_id,
                    "source_id": fetched.refresh.source_id,
                    "external_id": fetched.refresh.external_id,
                    "fetch_status": fetched.refresh.status,
                    "fetch_attempts": fetched.refresh.attempts,
                    "fetch_completed_at": fetched.refresh.completed_at.isoformat(),
                    "retrieved_at": fetched.refresh.retrieved_at.isoformat()
                    if fetched.refresh.retrieved_at
                    else None,
                    "cache_status": cached.refresh.status,
                    "cache_attempts": cached.refresh.attempts,
                    "fetch_storage": fetched.commit.status,
                    "cache_storage": cached.commit.status,
                    "error_code": fetched.refresh.error_code,
                    "fields": {f.field_name: f.status for f in fetched.fields},
                    "evidence_ids": list(ids),
                    "outcome_ids": [fetched.commit.outcome_id, cached.commit.outcome_id],
                    "provenance_complete": provenance,
                    "cache_preserves_dates": cache_dates,
                    "passed": passed,
                }
            )
        after = CatalogRepository(database).read()
        preserved = (
            before.products == after.products
            and before.sources == after.sources
            and before.resolutions == after.resolutions
            and before.observations == after.observations[: len(before.observations)]
        )
        report["last_valid_preserved"] = preserved
        report["status"] = (
            "passed" if preserved and all(p["passed"] for p in products) else "failed"
        )
    except (CatalogStorageError, RefreshUnavailableError, ValueError, OSError):
        report["failure"] = "review catalog, approved source, exact mappings and storage"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="disposable, already loaded catalog copy")
    parser.add_argument(
        "--live-source",
        action="store_true",
        required=True,
        help="explicitly run bounded requests against the approved source",
    )
    arguments = parser.parse_args()
    report = verify_refresh_journey(arguments.database)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
