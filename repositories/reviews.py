"""Transactional storage for the current local review sample."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from repositories.catalog import SCHEMA_VERSION, _version, connection
from schemas.catalog import Product
from schemas.reviews import ReviewSample


class ReviewStorageError(Exception):
    """Fixed public diagnostics; never include review text or local paths."""


def _read_sample(con: sqlite3.Connection) -> ReviewSample | None:
    row = con.execute("SELECT payload FROM review_samples ORDER BY rowid DESC LIMIT 1").fetchone()
    if row is None:
        return None
    metadata = json.loads(row[0])
    reviews = [
        json.loads(item[0])
        for item in con.execute(
            "SELECT payload FROM reviews WHERE sample_id = ? ORDER BY review_id",
            (metadata["sample_id"],),
        )
    ]
    for review in reviews:
        review.pop("sample_id", None)
    try:
        return ReviewSample.model_validate({**metadata, "reviews": reviews})
    except ValidationError:
        raise ReviewStorageError(
            "Stored review sample is invalid. Keep the database for recovery."
        ) from None


class ReviewRepository:
    """Replace one complete sample atomically while keeping the previous valid sample on error."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self) -> ReviewSample | None:
        try:
            with connection(self.path, readonly=True) as con:
                con.execute("BEGIN")
                if _version(con) != SCHEMA_VERSION:
                    raise ReviewStorageError("Database upgrade required before reading reviews.")
                return _read_sample(con)
        except (sqlite3.Error, OSError, ValueError):
            raise ReviewStorageError(
                "Review sample unavailable. Check the database or restore backup."
            ) from None

    def replace(self, sample: ReviewSample) -> bool:
        """Commit a validated sample; return False when it matches the stored sample."""
        try:
            # Revalidate instances and their nested records at the persistence boundary.
            value = ReviewSample.model_validate_json(sample.model_dump_json())
            with connection(self.path) as con:
                con.execute("BEGIN IMMEDIATE")
                if _version(con) != SCHEMA_VERSION:
                    raise ReviewStorageError("Database upgrade required before importing reviews.")
                variants: dict[str, Product] = {
                    product.product_id: product
                    for row in con.execute("SELECT payload FROM products")
                    for product in [Product.model_validate_json(row[0])]
                }
                for review in value.reviews:
                    product = variants.get(review.product_id)
                    if (
                        product is None
                        or review.variant_id != product.product_id
                        or review.variant_label != product.variant
                    ):
                        raise ReviewStorageError(
                            "Review product/variant mapping changed. Reload the catalog and retry."
                        )
                current = _read_sample(con)
                if current == value:
                    con.execute("COMMIT")
                    return False
                metadata: dict[str, Any] = value.model_dump(mode="json", exclude={"reviews"})
                con.execute("DELETE FROM review_samples")
                con.execute(
                    "INSERT INTO review_samples(sample_id, payload) VALUES (?, ?)",
                    (value.sample_id, json.dumps(metadata, ensure_ascii=False, sort_keys=True)),
                )
                for review in value.reviews:
                    payload = review.model_dump(mode="json")
                    payload["sample_id"] = value.sample_id
                    con.execute(
                        "INSERT INTO reviews(payload) VALUES (?)",
                        (json.dumps(payload, ensure_ascii=False, sort_keys=True),),
                    )
                con.execute("COMMIT")
                return True
        except ReviewStorageError:
            raise
        except (sqlite3.Error, OSError, ValueError, ValidationError):
            raise ReviewStorageError(
                "Review sample import failed. The previous valid sample was retained."
            ) from None
