"""Only allowlisted controller events cross this persistence boundary."""

import sqlite3
from pathlib import Path

from repositories.catalog import SCHEMA_VERSION, CatalogStorageError, _version, connection
from repositories.model_usage import UsageStorageError
from schemas.controller import ControllerEvent


class ControllerEventRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, event: ControllerEvent) -> None:
        value = ControllerEvent.model_validate_json(event.model_dump_json())
        try:
            with connection(self.path) as con:
                if _version(con) != SCHEMA_VERSION:
                    raise ValueError("Upgrade required.")
                con.execute(
                    "INSERT INTO controller_events(event_id,payload) VALUES (?,?)",
                    (value.event_id, value.model_dump_json()),
                )
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise UsageStorageError("Controller accounting unavailable.") from None

    def read(self, run_id: str) -> tuple[ControllerEvent, ...]:
        try:
            with connection(self.path, readonly=True) as con:
                return tuple(
                    ControllerEvent.model_validate_json(row[0])
                    for row in con.execute(
                        "SELECT payload FROM controller_events WHERE "
                        "json_extract(payload, '$.run_id')=? ORDER BY rowid",
                        (run_id,),
                    )
                )
        except (sqlite3.Error, OSError, ValueError, CatalogStorageError):
            raise UsageStorageError("Controller history unavailable.") from None
