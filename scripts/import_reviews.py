"""Import one complete local reviews-v1 JSON sample into the catalog database."""

import argparse
import json
from pathlib import Path

from repositories.catalog import CatalogRepository, CatalogStorageError, migrate
from schemas.settings import Settings
from services.review_import import import_review_sample


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sample",
        nargs="?",
        type=Path,
        default=Path("data/local/reviews-v1.json"),
        help="local review sample JSON (default: data/local/reviews-v1.json)",
    )
    parser.add_argument("--database", type=Path, help="catalog SQLite database")
    arguments = parser.parse_args()
    database = arguments.database or Settings().database_path
    try:
        migrate(database)
        catalog = CatalogRepository(database).read()
    except (CatalogStorageError, OSError):
        print(
            json.dumps({"status": "failed", "issues": ["Catalog unavailable; import was not run."]})
        )
        return 1
    report = import_review_sample(arguments.sample, database, catalog)
    print(report.model_dump_json(indent=2))
    return 0 if report.status in {"committed", "unchanged"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
