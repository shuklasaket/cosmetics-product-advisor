"""Durable pre-dispatch reservations and terminal redacted model attempt events."""

import json
import sqlite3
from pathlib import Path

from repositories.catalog import SCHEMA_VERSION, CatalogStorageError, _version, connection
from schemas.explanation_generation import ExplanationAttempt
from schemas.intake import IntakeAttempt
from schemas.review_analysis import ModelAttempt

type UsageAttempt = ModelAttempt | ExplanationAttempt | IntakeAttempt


def parse_attempt(raw: str) -> UsageAttempt:
    data = json.loads(raw)
    if isinstance(data, dict) and data.get("role") == "explanation-and-citation":
        return ExplanationAttempt.model_validate(data)
    if isinstance(data, dict) and data.get("role") == "intake-and-clarification":
        return IntakeAttempt.model_validate(data)
    return ModelAttempt.model_validate(data)


class UsageStorageError(Exception):
    """Sanitized usage-store failure. Dispatch must stop if accounting is unavailable."""


class ModelUsageRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, event: UsageAttempt) -> None:
        value = parse_attempt(event.model_dump_json())
        try:
            with connection(self.path) as con:
                if _version(con) != SCHEMA_VERSION:
                    raise UsageStorageError("Upgrade the database before running local analysis.")
                con.execute(
                    "INSERT INTO model_attempts(attempt_id, payload) VALUES (?, ?) "
                    "ON CONFLICT(attempt_id) DO UPDATE SET payload=excluded.payload",
                    (value.attempt_id, value.model_dump_json()),
                )
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise UsageStorageError(
                "Usage recording unavailable. Local analysis stopped."
            ) from None

    def read(self, run_id: str) -> tuple[UsageAttempt, ...]:
        try:
            with connection(self.path, readonly=True) as con:
                return tuple(
                    parse_attempt(row[0])
                    for row in con.execute(
                        "SELECT payload FROM model_attempts "
                        "WHERE json_extract(payload, '$.run_id') "
                        "= ? ORDER BY rowid",
                        (run_id,),
                    )
                )
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise UsageStorageError(
                "Usage history unavailable. Keep the database for recovery."
            ) from None

    def recent_runs(self) -> tuple[str, ...]:
        """Bounded identifiers only, including controller runs that made no model calls."""
        from pydantic import TypeAdapter

        from schemas.common import Identifier

        try:
            with connection(self.path, readonly=True) as con:
                rows = con.execute(
                    "SELECT run_id, MAX(position) FROM ("
                    "SELECT json_extract(payload, '$.run_id') AS run_id, rowid AS position "
                    "FROM model_attempts UNION ALL "
                    "SELECT json_extract(payload, '$.run_id'), rowid FROM controller_events"
                    ") GROUP BY run_id ORDER BY MAX(position) DESC, run_id LIMIT 50"
                )
                adapter = TypeAdapter(Identifier)
                return tuple(adapter.validate_python(row[0]) for row in rows)
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise UsageStorageError("Usage history unavailable. Check database recovery.") from None
