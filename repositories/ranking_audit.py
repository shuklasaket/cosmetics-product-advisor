"""Content-addressed public score/version artifacts; no request/result storage API."""

import sqlite3
from hashlib import sha256
from pathlib import Path

from repositories.catalog import SCHEMA_VERSION, CatalogStorageError, _version, connection
from schemas.ranking_scores import RankingAudit


class RankingAuditError(Exception):
    """Payload-free diagnostics; failed runs must not publish an older success."""


class RankingAuditRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, artifact: RankingAudit) -> None:
        try:
            # Reject full results/requests and forged copies, including unknown nested fields.
            value = RankingAudit.model_validate_json(artifact.model_dump_json())
            payload = value.model_dump_json()
            identity = sha256(payload.encode()).hexdigest()
            with connection(self.path) as con:
                if _version(con) != SCHEMA_VERSION:
                    raise ValueError("Upgrade required")
                con.execute(
                    "INSERT INTO ranking_audits(artifact_id, payload) VALUES (?, ?) "
                    "ON CONFLICT(artifact_id) DO NOTHING",
                    (identity, payload),
                )
        except (sqlite3.Error, OSError, ValueError, AttributeError, CatalogStorageError):
            raise RankingAuditError(
                "Ranking audit unavailable. Check database migration or recovery and try again."
            ) from None
