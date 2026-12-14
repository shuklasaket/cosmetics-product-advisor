"""US-015: synthetic local files and temporary real SQLite, never genuine seed data."""

import json
from pathlib import Path

import pytest
from test_catalog_contracts import catalog

from repositories.catalog import CatalogRepository, migrate
from schemas.catalog import CatalogEnvelope
from services import catalog_import as importer


def write_batch(tmp_path: Path, data: dict | None = None) -> Path:
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(catalog() if data is None else data), encoding="utf-8")
    return path


def test_import_preserves_field_provenance_and_unknowns(tmp_path: Path) -> None:
    data = catalog()
    data["observations"] = [o for o in data["observations"] if o["field_name"] != "sponsorship"]
    data["resolutions"] = [r for r in data["resolutions"] if r["field_name"] != "sponsorship"]
    batch = write_batch(tmp_path, data)
    database = tmp_path / "catalog.db"
    migrate(database)
    report = importer.import_catalog(batch, database)
    assert report.committed
    assert report.accepted == sum(
        len(data[t]) for t in ("products", "sources", "observations", "resolutions")
    )
    assert report.rejected == 0
    assert not report.issues
    stored = CatalogRepository(database).read()
    assert stored == CatalogEnvelope.model_validate(data)
    by_field = {o.field_name: o for o in stored.observations}
    assert by_field["price_paise"].source_id == "retailer"
    assert by_field["ingredient_declaration"].source_id == "maker"
    assert stored.resolved_value("synthetic-50ml", "sponsorship") is None


def test_invalid_rows_reject_whole_batch_with_safe_row_identifiers(tmp_path: Path) -> None:
    data = catalog()
    del data["products"][0]["name"]
    del data["sources"][0]["reuse_conditions"]
    data["observations"][0]["source_id"] = "unknown-source"
    next(o for o in data["observations"] if o["field_name"] == "price_paise")["value"] = -1
    database = tmp_path / "catalog.db"
    migrate(database)
    before = CatalogRepository(database).read()
    report = importer.import_catalog(write_batch(tmp_path, data), database)
    assert report.status == "rejected"
    assert report.accepted == 0
    assert report.rejected == sum(
        len(data[t]) for t in ("products", "sources", "observations", "resolutions")
    )
    assert not report.committed
    messages = {issue.row: issue.message for issue in report.issues}
    assert "name" in messages["products:1"]
    assert "reuse_conditions" in messages["sources:1"]
    assert "source" in messages["observations:1"]
    assert len(messages) == report.rejected
    assert CatalogRepository(database).read() == before
    rendered = str(report)
    assert "unknown-source" not in rendered
    assert "Synthetic Screen" not in rendered


def test_reimport_is_reported_unchanged_without_writing(tmp_path: Path) -> None:
    database = tmp_path / "catalog.db"
    migrate(database)
    batch = write_batch(tmp_path)
    assert importer.import_catalog(batch, database).committed
    before = database.read_bytes()
    report = importer.import_catalog(batch, database)
    assert report.status == "unchanged"
    assert not report.committed
    assert report.accepted == report.unchanged > 0
    assert report.updated_resolutions == 0
    assert database.read_bytes() == before


def test_resolution_update_requires_explicit_flag_and_retains_history(tmp_path: Path) -> None:
    from test_catalog_contracts import observation, select

    database = tmp_path / "catalog.db"
    migrate(database)
    batch = write_batch(tmp_path)
    importer.import_catalog(batch, database)
    original = CatalogRepository(database).read()
    data = catalog()
    data["observations"].append(
        observation("price_paise", 90_000, source="retailer", suffix="-new")
    )
    data["resolutions"] = [r for r in data["resolutions"] if r["field_name"] != "price_paise"]
    data["resolutions"].append(
        select("price_paise", ["e-price_paise", "e-price_paise-new"], "unresolved")
    )
    batch = write_batch(tmp_path, data)
    report = importer.import_catalog(batch, database)
    assert report.status == "rejected"
    assert "--update-resolutions" in str(report)
    assert CatalogRepository(database).read() == original
    report = importer.import_catalog(batch, database, update_resolutions=True)
    assert report.committed
    assert report.updated_resolutions == 1
    assert report.unresolved == 1
    stored = CatalogRepository(database).read()
    assert len(stored.observations) == len(original.observations) + 1
    assert stored.resolved_value("synthetic-50ml", "price_paise") is None
    # Default replay of the old batch must not silently restore an obsolete selection.
    report = importer.import_catalog(write_batch(tmp_path), database)
    assert report.status == "rejected"
    assert CatalogRepository(database).read() == stored


@pytest.mark.parametrize(
    "contents",
    [
        '{"private-sentinel":',
        '{"contract_version":"catalog-v1","contract_version":"catalog-v1"}',
        "NaN",
        "\ufeff{}",
    ],
)
def test_malformed_json_is_sanitized_and_preserves_database(tmp_path: Path, contents: str) -> None:
    database = tmp_path / "catalog.db"
    migrate(database)
    CatalogRepository(database).save(CatalogEnvelope.model_validate(catalog()))
    before = database.read_bytes()
    batch = tmp_path / "private-sentinel.json"
    batch.write_text(contents, encoding="utf-8")
    report = importer.import_catalog(batch, database)
    assert report.status == "failed"
    assert not report.committed
    assert not report.rows_known
    assert "private-sentinel" not in str(report)
    assert database.read_bytes() == before


def test_missing_input_and_database_fail_without_creating_storage(tmp_path: Path) -> None:
    database = tmp_path / "missing.db"
    report = importer.import_catalog(tmp_path / "private-sentinel.json", database)
    assert report.status == "failed"
    assert not database.exists()
    report = importer.import_catalog(write_batch(tmp_path), database)
    assert report.status == "failed"
    assert not report.committed
    assert report.rejected > 0
    assert not database.exists()


def test_injected_write_failure_keeps_last_valid_catalog(tmp_path: Path) -> None:
    from test_catalog_contracts import observation

    database = tmp_path / "catalog.db"
    migrate(database)
    importer.import_catalog(write_batch(tmp_path), database)
    original = CatalogRepository(database).read()
    from repositories.catalog import connection

    with connection(database) as con:
        con.execute(
            "CREATE TRIGGER fail_resolution BEFORE INSERT ON resolutions "
            "BEGIN SELECT RAISE(ABORT, 'private-sentinel'); END"
        )
    data = catalog()
    data["observations"].append(observation("price_paise", 1, source="retailer", suffix="-new"))
    report = importer.import_catalog(write_batch(tmp_path, data), database)
    assert report.status == "failed"
    assert not report.committed
    assert "private-sentinel" not in str(report)
    assert CatalogRepository(database).read() == original


def test_concurrent_import_does_not_overwrite_newer_resolution(tmp_path: Path, monkeypatch) -> None:
    from test_catalog_contracts import select

    database = tmp_path / "catalog.db"
    migrate(database)
    importer.import_catalog(write_batch(tmp_path), database)
    data = catalog()
    next(r for r in data["resolutions"] if r["field_name"] == "review_count")["status"] = (
        "unresolved"
    )
    newer = CatalogEnvelope.model_validate(data)
    save = CatalogRepository.save

    def competing_save(self, value, *, expected=None):
        save(self, newer)
        save(self, value, expected=expected)

    monkeypatch.setattr(CatalogRepository, "save", competing_save)
    incoming = catalog()
    incoming["resolutions"] = [
        r for r in incoming["resolutions"] if r["field_name"] != "price_paise"
    ]
    incoming["resolutions"].append(select("price_paise", status="unresolved"))
    report = importer.import_catalog(
        write_batch(tmp_path, incoming), database, update_resolutions=True
    )
    assert report.status == "failed"
    assert not report.committed
    assert CatalogRepository(database).read() == newer


def test_cli_prints_only_sanitized_json_and_exit_status(tmp_path: Path, capsys) -> None:
    from scripts import import_catalog as command

    database = tmp_path / "catalog.db"
    migrate(database)
    batch = write_batch(tmp_path)
    assert command.main([str(batch), "--database", str(database)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["committed"]
    assert summary["status"] == "committed"
    assert "Synthetic" not in json.dumps(summary)
    assert command.main([str(batch), "--database", str(database)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "unchanged"
    batch.write_text("private-sentinel", encoding="utf-8")
    assert command.main([str(batch), "--database", str(database)]) == 1
    output = capsys.readouterr()
    assert "private-sentinel" not in output.out + output.err
    assert json.loads(output.out)["committed"] is False
