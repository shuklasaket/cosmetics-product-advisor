"""US-075 real temporary SQLite boundaries with synthetic private sentinels."""

from pathlib import Path

import pytest
from test_ranking_scores import rank, snapshot

from repositories import catalog as storage
from repositories.catalog import (
    CatalogRepository,
    CatalogStorageError,
    connection,
    migrate,
    restore,
)
from repositories.ranking_audit import RankingAuditError, RankingAuditRepository


def payloads(path):
    with connection(path, readonly=True) as con:
        return [row[0] for row in con.execute("SELECT payload FROM ranking_audits")]


def test_migration_adds_separate_audit_table_and_is_repeatable(tmp_path: Path):
    path = tmp_path / "catalog.db"
    migrate(path)
    with connection(path, readonly=True) as con:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master")}
    assert "ranking_audits" in tables
    assert migrate(path) is None


def test_audit_is_allowlisted_deduplicated_and_rejects_full_results(tmp_path, caplog):
    import json

    from test_ranking_eligibility import request

    path = tmp_path / "catalog.db"
    migrate(path)
    CatalogRepository(path).save(snapshot())
    result = rank(req=request(exclusions=("PRIVATE_SENTINEL",)))
    audit = result.audit_artifact()
    repo = RankingAuditRepository(path)
    repo.save(audit)
    repo.save(audit)
    assert len(payloads(path)) == 1
    value = json.loads(payloads(path)[0])
    assert set(value) == {
        "role",
        "contract_version",
        "catalog_version",
        "review_version",
        "rule_set_id",
        "rule_set_version",
        "rule_set_fingerprint",
        "eligibility_policy_version",
        "policy",
        "scores",
    }
    for forbidden in (
        "budget",
        "skin_type",
        "exclusions",
        "preferences",
        "input_fingerprint",
        "reason_codes",
    ):
        assert forbidden not in payloads(path)[0]
    with pytest.raises(RankingAuditError):
        repo.save(result)
    assert len(payloads(path)) == 1
    repo.save(rank().audit_artifact())
    assert set(json.loads(payloads(path)[1])["scores"][0]) == {
        "product_id",
        "suitability",
        "review",
        "ingredient",
        "affordability",
        "total",
    }
    assert "PRIVATE_SENTINEL" not in path.read_bytes().decode(errors="ignore") + caplog.text


def test_write_failure_is_sanitized_and_retains_catalog(tmp_path, caplog):
    path = tmp_path / "catalog.db"
    migrate(path)
    original = snapshot()
    CatalogRepository(path).save(original)
    with connection(path) as con:
        con.execute(
            "CREATE TRIGGER fail_audit BEFORE INSERT ON ranking_audits "
            "BEGIN SELECT RAISE(ABORT, 'PRIVATE_SENTINEL'); END"
        )
    with pytest.raises(RankingAuditError) as caught:
        RankingAuditRepository(path).save(rank().audit_artifact())
    assert "PRIVATE_SENTINEL" not in str(caught.value) + caplog.text
    assert not payloads(path)
    assert CatalogRepository(path).read() == original


def old_database(path, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(storage, "SCHEMA_VERSION", 6)
        patch.setattr(storage, "MIGRATIONS", storage.MIGRATIONS[:6])
        migrate(path)
        CatalogRepository(path).save(snapshot())


def test_upgrade_backs_up_v6_and_restores_without_losing_evidence(tmp_path, monkeypatch):
    path = tmp_path / "catalog.db"
    old_database(path, monkeypatch)
    with pytest.raises(RankingAuditError):
        RankingAuditRepository(path).save(rank().audit_artifact())
    backup = migrate(path)
    assert backup and backup.exists()
    assert CatalogRepository(path).read() == snapshot()
    assert migrate(path) is None
    # Upgrade a copy of the backup before using the current-version restore API.
    import shutil

    recovery = tmp_path / "recovery.db"
    shutil.copy2(backup, recovery)
    migrate(recovery)
    destination = tmp_path / "restored.db"
    restore(recovery, destination)
    assert CatalogRepository(destination).read() == snapshot()
    assert payloads(destination) == []


def test_failed_upgrade_rolls_back_schema_and_preserves_backup(tmp_path, monkeypatch):
    path = tmp_path / "catalog.db"
    old_database(path, monkeypatch)
    broken = (*storage.MIGRATIONS[:-1], (*storage.MIGRATIONS[-1], "INVALID SQL"))
    with monkeypatch.context() as patch:
        patch.setattr(storage, "MIGRATIONS", broken)
        with pytest.raises(CatalogStorageError):
            migrate(path)
    with connection(path, readonly=True) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 6
        assert not con.execute(
            "SELECT name FROM sqlite_master WHERE name='ranking_audits'"
        ).fetchall()
    assert list(path.parent.glob("catalog.db.backups/v6-*.db"))
    migrate(path)
    assert CatalogRepository(path).read() == snapshot()


def test_historical_audits_remain_readable_alongside_v3(tmp_path):
    from schemas.ranking_scores import RankingAudit

    path = tmp_path / "catalog.db"
    migrate(path)
    repo = RankingAuditRepository(path)
    current = rank().audit_artifact()
    old = current.model_dump()
    old["policy"]["version"] = "ranking-proposed-v1"
    old["policy"]["optional_freshness_days"] = 30
    old["eligibility_policy_version"] = "hard-eligibility-v1"
    historical = RankingAudit.model_validate(old)
    old_v2 = historical.model_dump()
    old_v2["policy"]["version"] = "ranking-proposed-v2"
    old_v2["policy"]["optional_freshness_days"] = 90
    repo.save(historical)
    repo.save(RankingAudit.model_validate(old_v2))
    repo.save(current)
    stored = [RankingAudit.model_validate_json(p) for p in payloads(path)]
    assert {item.policy.version for item in stored} == {
        "ranking-proposed-v1",
        "ranking-proposed-v2",
        "ranking-reviews-v3",
    }
    assert current.policy.optional_freshness_days == 90
