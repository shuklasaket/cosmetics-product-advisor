"""Durable pre-dispatch reservations and terminal redacted model attempt events."""

import sqlite3
from pathlib import Path

from repositories.catalog import SCHEMA_VERSION, _version, connection
from schemas.review_analysis import ModelAttempt


class UsageStorageError(Exception):
    """Sanitized usage-store failure. Dispatch must stop if accounting is unavailable."""


class ModelUsageRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, event: ModelAttempt) -> None:
        value = ModelAttempt.model_validate_json(event.model_dump_json())
        try:
            with connection(self.path) as con:
                if _version(con) != SCHEMA_VERSION:
                    raise UsageStorageError("Upgrade the database before running local analysis.")
                con.execute(
                    "INSERT INTO model_attempts(attempt_id, payload) VALUES (?, ?) "
                    "ON CONFLICT(attempt_id) DO UPDATE SET payload=excluded.payload",
                    (value.attempt_id, value.model_dump_json()),
                )
        except (sqlite3.Error, OSError, ValueError):
            raise UsageStorageError(
                "Usage recording unavailable. Local analysis stopped."
            ) from None

    def read(self, run_id: str) -> tuple[ModelAttempt, ...]:
        try:
            with connection(self.path, readonly=True) as con:
                return tuple(
                    ModelAttempt.model_validate_json(row[0])
                    for row in con.execute(
                        "SELECT payload FROM model_attempts "
                        "WHERE json_extract(payload, '$.run_id') "
                        "= ? ORDER BY rowid",
                        (run_id,),
                    )
                )
        except (sqlite3.Error, OSError, ValueError):
            raise UsageStorageError(
                "Usage history unavailable. Keep the database for recovery."
            ) from None
