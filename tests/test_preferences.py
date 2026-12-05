"""US-094 synthetic preferences and temporary real SQLite; no personal profiles."""

import sqlite3

import pytest
from pydantic import ValidationError

from repositories.catalog import CatalogRepository, connection, migrate
from repositories.preferences import PreferenceRepository
from schemas.preferences import SavedPreferences
from services.preferences import PreferenceMemory


def payload(finish="matte"):
    return dict(
        preferred_currency="INR",
        preferred_purchase_country="India",
        preferred_product_finish=finish,
    )


def memory(tmp_path):
    path = tmp_path / "advisor.db"
    migrate(path)
    return path, PreferenceMemory(PreferenceRepository(path))


def save(service, value=None):
    value = payload() if value is None else value
    service.set_enabled(True)
    service.review_preferences(value)
    action = service.record_user_save()
    return service.save_preferences(value, action=action)


def test_ac1_authorized_save_survives_reopen_is_idempotent_and_preserves_catalog(tmp_path):
    from test_catalog_contracts import catalog

    from schemas.catalog import CatalogEnvelope

    path, service = memory(tmp_path)
    evidence = CatalogEnvelope.model_validate(catalog())
    CatalogRepository(path).save(evidence)
    assert service.get_preferences().status == "absent"
    assert save(service).status == "saved"
    assert save(service).status == "saved"
    reopened = PreferenceMemory(PreferenceRepository(path))
    assert reopened.get_preferences().preferences == SavedPreferences(**payload())
    with connection(path, readonly=True) as con:
        assert con.execute("SELECT count(*) FROM local_preferences").fetchone() == (1,)
        assert [r[1] for r in con.execute("PRAGMA table_info(local_preferences)")] == [
            "profile_id",
            "preferred_currency",
            "preferred_purchase_country",
            "preferred_product_finish",
        ]
    assert CatalogRepository(path).read() == evidence


@pytest.mark.parametrize(
    "bad",
    [
        {**payload(), "exclusions": ["PRIVATE-EXCLUSION"]},
        {**payload(), "medical": "PRIVATE-MEDICAL"},
        {**payload(), "consent": True},
        {**payload(), "preferred_currency": "USD"},
        {**payload(), "preferred_purchase_country": "US"},
        payload("PRIVATE-MEDICAL"),
        payload(True),
        payload(None),
        {},
        [],
        "PRIVATE-CHAT",
    ],
)
def test_ac1_rejects_unsupported_sensitive_or_malformed_payloads(tmp_path, bad):
    path, service = memory(tmp_path)
    service.set_enabled(True)
    assert service.review_preferences(bad).status == "rejected"
    assert service.save_preferences(bad, action={"consent": True}).status == "rejected"
    assert service.get_preferences().status == "absent"
    assert b"PRIVATE-" not in path.read_bytes()
    with pytest.raises(ValidationError):
        SavedPreferences.model_validate(bad)


def test_ac2_enabled_alone_claimed_consent_and_cross_session_cannot_save(tmp_path):
    path, service = memory(tmp_path)
    assert not service.enabled
    assert service.record_user_save() is None
    service.set_enabled(True)
    assert service.get_preferences().status == "absent"
    assert service.save_preferences(payload(), action={"user_save": True}).status == "rejected"
    service.review_preferences(payload())
    action = service.record_user_save()
    other = PreferenceMemory(PreferenceRepository(path))
    other.set_enabled(True)
    other.review_preferences(payload())
    assert other.save_preferences(payload(), action=action).status == "rejected"
    assert service.save_preferences(payload(), action=action).status == "saved"
    assert service.save_preferences(payload(), action=action).status == "rejected"


@pytest.mark.parametrize("invalidate", ["edit", "invalid_edit", "clear", "disable", "new_action"])
def test_ac2_reviewed_action_is_bound_to_values_and_invalidated(tmp_path, invalidate):
    _, service = memory(tmp_path)
    service.set_enabled(True)
    service.review_preferences(payload())
    action = service.record_user_save()
    if invalidate == "edit":
        service.review_preferences(payload("dewy"))
    elif invalidate == "invalid_edit":
        service.review_preferences({**payload(), "budget": 123})
    elif invalidate == "clear":
        service.clear_session()
    elif invalidate == "disable":
        service.set_enabled(False)
    else:
        service.record_user_save()
    assert service.save_preferences(payload(), action=action).status == "rejected"
    assert service.get_preferences().status == "absent"


def test_ac2_altered_payload_consumes_action_without_changing_reviewed_values(tmp_path):
    _, service = memory(tmp_path)
    service.set_enabled(True)
    service.review_preferences(payload())
    action = service.record_user_save()
    assert service.save_preferences(payload("dewy"), action=action).status == "rejected"
    assert service.save_preferences(payload(), action=action).status == "rejected"
    assert service.get_preferences().status == "absent"


def test_ac3_failed_write_preserves_previous_and_consumes_authority(tmp_path):
    path, service = memory(tmp_path)
    assert save(service).status == "saved"
    with connection(path) as con:
        con.execute(
            "CREATE TRIGGER fail_pref AFTER UPDATE ON local_preferences "
            "BEGIN SELECT RAISE(ABORT, 'PRIVATE-SQL-ERROR'); END"
        )
    service.review_preferences(payload("dewy"))
    action = service.record_user_save()
    result = service.save_preferences(payload("dewy"), action=action)
    assert result.status == "unavailable"
    assert "PRIVATE-" not in repr(result)
    assert service.get_preferences().preferences == SavedPreferences(**payload())
    assert service.save_preferences(payload("dewy"), action=action).status == "rejected"


def test_ac3_missing_storage_is_not_created_and_errors_are_sanitized(tmp_path):
    path = tmp_path / "PRIVATE-PATH.db"
    service = PreferenceMemory(PreferenceRepository(path))
    assert service.get_preferences().status == "unavailable"
    assert save(service).status == "unavailable"
    assert not path.exists()
    assert "PRIVATE-" not in repr(service.get_preferences())


def test_ac3_corrupt_values_are_ignored_with_explanation(tmp_path):
    path, service = memory(tmp_path)
    save(service)
    with connection(path) as con:
        con.execute("PRAGMA ignore_check_constraints=ON")
        con.execute("UPDATE local_preferences SET preferred_product_finish='PRIVATE-CORRUPT'")
    result = service.get_preferences()
    assert result.status == "invalid"
    assert result.preferences is None
    assert "ignored" in result.message.lower()
    assert "PRIVATE-" not in repr(result)


@pytest.mark.parametrize("disable", [False, True])
def test_ac4_delete_disable_prevents_restart_recovery_and_revokes_action(tmp_path, disable):
    from test_catalog_contracts import catalog

    from schemas.catalog import CatalogEnvelope

    path, service = memory(tmp_path)
    original = CatalogEnvelope.model_validate(catalog())
    CatalogRepository(path).save(original)
    save(service)
    service.review_preferences(payload("dewy"))
    action = service.record_user_save()
    result = service.set_enabled(False) if disable else service.delete_preferences()
    assert result.status == "deleted"
    assert not service.enabled
    assert service.save_preferences(payload("dewy"), action=action).status == "rejected"
    assert PreferenceMemory(PreferenceRepository(path)).get_preferences().status == "absent"
    assert service.delete_preferences().status == "deleted"
    assert CatalogRepository(path).read() == original
    with connection(path, readonly=True) as con:
        assert con.execute("SELECT count(*) FROM local_preferences").fetchone() == (0,)


def test_ac4_backup_omits_preferences_and_restore_cannot_recover_them(tmp_path):
    from repositories.catalog import restore

    path, service = memory(tmp_path)
    save(service)
    backup = CatalogRepository(path).backup()
    assert PreferenceMemory(PreferenceRepository(backup)).get_preferences().status == "absent"
    # The active profile is unaffected by creating the catalog-only backup.
    assert service.get_preferences().status == "saved"
    service.delete_preferences()
    destination = tmp_path / "restored.db"
    restore(backup, destination)
    assert PreferenceMemory(PreferenceRepository(destination)).get_preferences().status == "absent"


def test_ac2_all_five_roles_deny_preference_operations():
    from schemas.controller import ROLES, RunLimits
    from services.run_control import RunContext, RunSignal, RunStopped

    for role in ROLES:
        ctx = RunContext(RunSignal(1), 1, RunLimits())
        grant = None
        for stage in ROLES:
            grant = ctx.enter(stage)
            if stage == role:
                break
        for capability in ("save_preferences", "get_preferences", "delete_preferences"):
            with pytest.raises(RunStopped, match="capability"):
                ctx.reserve_tool(grant, capability)


@pytest.mark.parametrize("finish", ["matte", "natural", "dewy"])
def test_ac1_all_documented_finishes_and_forged_models(tmp_path, finish):
    path, service = memory(tmp_path)
    assert save(service, payload(finish)).status == "saved"
    forged = SavedPreferences(**payload()).model_copy(update={"exclusions": ["PRIVATE-FORGED"]})
    assert service.review_preferences(forged).status == "rejected"
    forged = SavedPreferences.model_construct(**payload("PRIVATE-FINISH"))
    assert service.review_preferences(forged).status == "rejected"
    # The repository's internal primitive independently validates, even after UI validation.
    from repositories.preferences import PreferenceStorageError

    with pytest.raises(PreferenceStorageError):
        PreferenceRepository(path)._save_reviewed(forged)
    assert service.get_preferences().preferences == SavedPreferences(**payload(finish))


@pytest.mark.parametrize(
    "values",
    [
        (2, "INR", "India", "matte"),
        (1, "USD", "India", "matte"),
        (1, "INR", "US", "matte"),
        (1, "INR", "India", "PRIVATE-FINISH"),
        (1, "INR", "India", None),
    ],
)
def test_ac1_native_sql_rejects_unsupported_records(tmp_path, values):
    path, _ = memory(tmp_path)
    with connection(path) as con, pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO local_preferences VALUES (?, ?, ?, ?)", values)


def test_ac3_v8_upgrade_failure_backup_retry_preserves_all_evidence(tmp_path, monkeypatch):
    from test_controller import ready
    from test_controller_integration import prepare
    from test_personal_exclusions import rules

    import repositories.catalog as storage
    from services.run_control import RunSignal

    runner, path, original, _ = prepare(tmp_path)
    runner.run(ready(), RunSignal(1), rules=rules())
    with connection(path) as con:
        con.execute("DROP TABLE local_preferences")
        con.execute("PRAGMA user_version=8")
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        before = {t: con.execute(f"SELECT * FROM {t}").fetchall() for t in tables}
    assert PreferenceMemory(PreferenceRepository(path)).get_preferences().status == "unavailable"
    migrations = storage.MIGRATIONS
    with monkeypatch.context() as patch:
        patch.setattr(storage, "MIGRATIONS", (*migrations[:-1], (*migrations[-1], "INVALID SQL")))
        with pytest.raises(storage.CatalogStorageError):
            migrate(path)
    with connection(path, readonly=True) as con:
        assert con.execute("PRAGMA user_version").fetchone() == (8,)
        assert not con.execute(
            "SELECT name FROM sqlite_master WHERE name='local_preferences'"
        ).fetchall()
        assert {t: con.execute(f"SELECT * FROM {t}").fetchall() for t in tables} == before
    backups = list(path.parent.glob(f"{path.name}.backups/v8-*.db"))
    assert len(backups) == 1
    with connection(backups[0], readonly=True) as con:
        assert {t: con.execute(f"SELECT * FROM {t}").fetchall() for t in tables} == before
    assert migrate(path) is not None
    assert migrate(path) is None
    assert CatalogRepository(path).read() == original
    with connection(path, readonly=True) as con:
        assert {t: con.execute(f"SELECT * FROM {t}").fetchall() for t in tables} == before
    assert PreferenceMemory(PreferenceRepository(path)).get_preferences().status == "absent"


def test_ac3_failed_deletion_is_truthful_and_preserves_profile(tmp_path):
    path, service = memory(tmp_path)
    save(service)
    with connection(path) as con:
        con.execute(
            "CREATE TRIGGER fail_delete BEFORE DELETE ON local_preferences "
            "BEGIN SELECT RAISE(ABORT, 'PRIVATE-FAILURE'); END"
        )
    result = service.set_enabled(False)
    assert result.status == "unavailable"
    assert "deleted" not in result.message.lower()
    assert service.get_preferences().status == "saved"
    assert not service.enabled
    assert service.record_user_save() is None
    with connection(path) as con:
        con.execute("DROP TRIGGER fail_delete")
    assert service.delete_preferences().status == "deleted"
    assert PreferenceMemory(PreferenceRepository(path)).get_preferences().status == "absent"


def test_ac4_clear_revokes_authority_without_deleting_saved_values(tmp_path):
    path, service = memory(tmp_path)
    save(service)
    service.review_preferences(payload("dewy"))
    action = service.record_user_save()
    service.clear_session()
    assert service.save_preferences(payload("dewy"), action=action).status == "rejected"
    assert PreferenceMemory(
        PreferenceRepository(path)
    ).get_preferences().preferences == SavedPreferences(**payload())


def test_ac4_rejected_sensitive_sentinels_do_not_enter_stores_logs_or_exports(tmp_path, caplog):
    path, service = memory(tmp_path)
    save(service)
    for field in ("budget", "exclusions", "allergies", "medical", "conversation", "role_payload"):
        value = {**payload(), field: "PRIVATE-REJECTED-123456789"}
        assert service.review_preferences(value).status == "rejected"
        assert service.save_preferences(value, action={"consent": True}).status == "rejected"
    CatalogRepository(path).backup()
    service.delete_preferences()
    assert "PRIVATE-REJECTED" not in caplog.text
    for item in tmp_path.rglob("*"):
        if item.is_file():
            assert b"PRIVATE-REJECTED" not in item.read_bytes()
    assert not (tmp_path / "logs").exists()
    assert not (tmp_path / "exports").exists()


def test_ac4_backups_omit_values_even_when_later_upgrade_fails(tmp_path, monkeypatch):
    import repositories.catalog as storage

    path, service = memory(tmp_path)
    save(service)
    with monkeypatch.context() as patch:
        patch.setattr(storage, "SCHEMA_VERSION", storage.SCHEMA_VERSION + 1)
        patch.setattr(storage, "MIGRATIONS", (*storage.MIGRATIONS, ("INVALID SQL",)))
        with pytest.raises(storage.CatalogStorageError):
            migrate(path)
    assert service.get_preferences().status == "saved"
    for backup in path.parent.glob(f"{path.name}.backups/*.db"):
        assert PreferenceMemory(PreferenceRepository(backup)).get_preferences().status == "absent"


def test_ac3_raw_corrupt_database_is_unavailable_without_mutation(tmp_path):
    path = tmp_path / "corrupt.db"
    path.write_bytes(b"PRIVATE-CORRUPT-DATABASE")
    before = path.read_bytes()
    service = PreferenceMemory(PreferenceRepository(path))
    assert service.get_preferences().status == "unavailable"
    assert save(service).status == "unavailable"
    assert service.delete_preferences().status == "unavailable"
    assert path.read_bytes() == before


def test_ac1_sensitive_payload_cannot_use_an_otherwise_valid_save_action(tmp_path):
    path, service = memory(tmp_path)
    service.set_enabled(True)
    service.review_preferences(payload())
    action = service.record_user_save()
    assert (
        service.save_preferences(
            {**payload(), "medical": "PRIVATE-REJECTED-SAVE"}, action=action
        ).status
        == "rejected"
    )
    assert service.save_preferences(payload(), action=action).status == "rejected"
    assert service.get_preferences().status == "absent"
    assert b"PRIVATE-REJECTED" not in path.read_bytes()
