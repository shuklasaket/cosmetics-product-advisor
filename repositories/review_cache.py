"""Derived public review extraction only. No shopper/session input API exists here."""

import sqlite3
from pathlib import Path

from repositories.catalog import SCHEMA_VERSION, _version, connection
from schemas.review_analysis import ReviewCandidate
from schemas.reviews import ReviewRecord
from services.review_validation import validate_candidate


class ReviewCacheRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def has_entries(self) -> bool:
        try:
            with connection(self.path, readonly=True) as con:
                return (
                    con.execute("SELECT 1 FROM review_extractions LIMIT 1").fetchone() is not None
                )
        except (sqlite3.Error, OSError, ValueError):
            return False

    def read(self, key: str, batch: tuple[ReviewRecord, ...]) -> ReviewCandidate | None:
        try:
            with connection(self.path, readonly=True) as con:
                row = con.execute(
                    "SELECT payload FROM review_extractions WHERE cache_key=?", (key,)
                ).fetchone()
                if row is not None:
                    return validate_candidate(ReviewCandidate.model_validate_json(row[0]), batch)
        except (sqlite3.Error, OSError, ValueError):
            pass  # Corrupt/incompatible cache is a miss, never accepted as evidence.
        return None

    def save(self, key: str, candidate: ReviewCandidate, batch: tuple[ReviewRecord, ...]) -> bool:
        value = validate_candidate(candidate, batch)
        try:
            with connection(self.path) as con:
                if _version(con) != SCHEMA_VERSION:
                    return False
                con.execute(
                    "INSERT INTO review_extractions(cache_key,payload) VALUES (?,?) "
                    "ON CONFLICT(cache_key) DO UPDATE SET payload=excluded.payload",
                    (key, value.model_dump_json()),
                )
            return True
        except (sqlite3.Error, OSError, ValueError):
            return False  # Validated in-memory results remain useful without cache storage.
