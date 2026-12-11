"""Audit every catalog product against a unique customer-review collection target."""

import argparse
import json
from pathlib import Path

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.settings import Settings
from services.customer_reviews import coverage_rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--minimum", type=int, default=5)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.minimum <= 60:
        parser.error("minimum must be between 1 and 60 unique customer reviews")
    database = args.database or Settings().database_path
    try:
        catalog = CatalogRepository(database).read()
        sample = ReviewRepository(database).read()
        rows = coverage_rows(
            catalog, ReviewScoringEvidence(sample=sample) if sample else None, args.minimum
        )
    except (CatalogStorageError, ReviewStorageError, ValueError):
        print(json.dumps({"status": "unavailable", "message": "Check catalog/review recovery."}))
        return 1
    ready = sum(row["Coverage"] == "Ready" for row in rows)
    # This command is offline; do not misreport uninspected model caches as zero analysis.
    for row in rows:
        row["Analyzed"] = None
    print(
        json.dumps(
            {
                "catalog_products": len(rows),
                "ready_products": ready,
                "minimum_unique_reviews": args.minimum,
                "analysis_checked": False,
                "products": rows,
            },
            indent=2,
        )
    )
    return 1 if args.require_complete and ready < len(rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
