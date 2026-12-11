"""Transactional storage for the current local review sample."""

import json
import sqlite3
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from repositories.catalog import SCHEMA_VERSION, _version, connection
from schemas.catalog import Product
from schemas.reviews import ReviewSample


def combine_samples(
    current: ReviewSample | None, incoming: ReviewSample, mode: str
) -> ReviewSample:
    """Combine under the writer transaction; retain per-source collection dates."""
    if current is None or mode == "replace":
        return incoming
    if incoming.collection_date < current.collection_date:
        raise ValueError("Older refresh requires explicit source review.")
    touched = {(a.product_id, a.source_id) for a in incoming.source_aggregates}
    old_aggregates = {
        (a.product_id, a.source_id): a.model_copy(
            update={"collected_on": a.collected_on or current.collection_date}
        )
        for a in current.source_aggregates
    }
    records = {
        r.review_id: r
        for r in current.reviews
        if mode != "refresh" or (r.product_id, r.source_id) not in touched
    }
    # Even refresh cannot silently repurpose a stable source review identity.
    all_prior = {r.review_id: r for r in current.reviews}
    for record in incoming.reviews:
        if record.review_id in all_prior and all_prior[record.review_id] != record:
            raise ValueError("Stable review content conflict.")
        records[record.review_id] = record
    for aggregate in incoming.source_aggregates:
        key = (aggregate.product_id, aggregate.source_id)
        previous = old_aggregates.get(key)
        if mode == "merge" and previous and previous.source_reference != aggregate.source_reference:
            raise ValueError("Changed source snapshot needs explicit refresh.")
        old_aggregates[key] = aggregate.model_copy(
            update={
                "collected_on": min(
                    previous.collected_on or current.collection_date,
                    aggregate.collected_on or incoming.collection_date,
                )
                if mode == "merge" and previous
                else aggregate.collected_on or incoming.collection_date
            }
        )
    return ReviewSample.model_validate(
        {
            **incoming.model_dump(),
            "sample_id": current.sample_id,
            "source_aggregates": tuple(old_aggregates[k] for k in sorted(old_aggregates)),
            "reviews": tuple(records[k] for k in sorted(records)),
        }
    )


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

    def replace(
        self,
        sample: ReviewSample,
        *,
        mode: Literal["replace", "merge", "refresh"] = "replace",
        dry_run: bool = False,
    ) -> bool:
        """Commit a validated sample; return False when it matches the stored sample."""
        try:
            if mode not in {"replace", "merge", "refresh"}:
                raise ValueError("Unsupported review import mode.")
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
                current = _read_sample(con)
                value = combine_samples(current, value, mode)
                if any(a.product_id not in variants for a in value.source_aggregates):
                    raise ValueError("Unknown source product variant.")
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
                if current == value:
                    con.execute("COMMIT")
                    return False
                if dry_run:
                    con.execute("ROLLBACK")
                    return True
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
