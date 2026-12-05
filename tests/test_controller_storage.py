"""Schema-v8 upgrade/recovery and redacted audit repository boundaries."""

import sqlite3

import pytest
from pydantic import ValidationError
from test_controller import ready
from test_controller_integration import prepare
from test_personal_exclusions import rules

import repositories.catalog as storage
from repositories.controller_events import ControllerEventRepository
from repositories.model_usage import ModelUsageRepository, UsageStorageError
from repositories.reviews import ReviewRepository
from schemas.controller import ControllerEvent
from services.run_control import RunSignal


def test_v7_to_v8_preserves_data_and_recovers_failed_migration(tmp_path, monkeypatch):
    runner, database, catalog, sample = prepare(tmp_path)
    first = runner.run(ready(), RunSignal(1), rules=rules())
    attempts = ModelUsageRepository(database).read(first.run_id)
    with storage.connection(database) as con:
        caches = con.execute("SELECT * FROM review_extractions").fetchall()
        # Recreate an actual v7 layout, including removal of later PRD 08 storage.
        con.execute("DROP TABLE local_preferences")
        con.execute("DROP TABLE controller_events")
        con.execute("PRAGMA user_version = 7")
    migrations = storage.MIGRATIONS
    monkeypatch.setattr(storage, "MIGRATIONS", (*migrations[:-1], (*migrations[-1], "INVALID SQL")))
    with pytest.raises(storage.CatalogStorageError):
        storage.migrate(database)
    with storage.connection(database) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 7
        assert not con.execute(
            "SELECT name FROM sqlite_master WHERE name='controller_events'"
        ).fetchall()
    monkeypatch.setattr(storage, "MIGRATIONS", migrations)
    backup = storage.migrate(database)
    assert backup is not None and backup.exists()
    assert storage.migrate(database) is None
    assert storage.CatalogRepository(database).read() == catalog
    assert ReviewRepository(database).read() == sample
    assert ModelUsageRepository(database).read(first.run_id) == attempts
    assert ControllerEventRepository(database).read(first.run_id) == ()
    with storage.connection(database) as con:
        assert con.execute("SELECT * FROM review_extractions").fetchall() == caches
    assert runner.run(ready(), RunSignal(1), rules=rules()).coverage.cached_products == 1
    with sqlite3.connect(backup) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 7


def test_audit_schema_rejects_raw_payload_and_reopens_allowlist(tmp_path):
    runner, database, _, _ = prepare(tmp_path)
    result = runner.run(ready(), RunSignal(1), rules=rules())
    event = result.events[-1]
    assert ControllerEventRepository(database).read(result.run_id)[-1] == event
    for field in ("payload", "requirements", "budget", "exclusions", "raw_state", "error_text"):
        forged = event.model_copy(update={field: "PRIVATE_SENTINEL"})
        with pytest.raises((ValidationError, UsageStorageError)):
            ControllerEventRepository(database).save(forged)
        with pytest.raises(ValidationError):
            ControllerEvent.model_validate({**event.model_dump(), field: "PRIVATE_SENTINEL"})
    with pytest.raises(ValidationError):
        ControllerEvent.model_validate({**event.model_dump(), "error": "PRIVATE_SENTINEL"})
