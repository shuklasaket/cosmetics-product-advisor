"""Regression cases split by responsibility; shared fixtures retain one definition."""

import json
from pathlib import Path

import pytest
from test_catalog_contracts import catalog
from test_catalog_import import write_batch as write_batch

from repositories.catalog import CatalogRepository, migrate
from services import catalog_import as importer


@pytest.mark.parametrize("table", ["products", "sources", "observations", "resolutions"])
def test_duplicate_batch_rows_are_rejected_even_when_identical(tmp_path: Path, table: str) -> None:
    data = catalog()
    data[table].append(dict(data[table][0]))
    database = tmp_path / "catalog.db"
    migrate(database)
    report = importer.import_catalog(write_batch(tmp_path, data), database)
    assert report.status == "rejected"
    assert "duplicate" in str(report).lower()
    assert not CatalogRepository(database).read().products
    assert report.rejected == sum(len(data[t]) for t in importer.MODELS)


@pytest.mark.parametrize(
    "table,field",
    [("products", "name"), ("sources", "attribution"), ("observations", "content_version")],
)
def test_import_cannot_rewrite_immutable_ids(tmp_path: Path, table: str, field: str) -> None:
    database = tmp_path / "catalog.db"
    migrate(database)
    importer.import_catalog(write_batch(tmp_path), database)
    original = CatalogRepository(database).read()
    data = catalog()
    data[table][0][field] = "changed"
    # Keep identity evidence consistent so this case reaches the cross-import policy.
    if table == "products":
        next(o for o in data["observations"] if o["field_name"] == "name")["value"] = "changed"
    report = importer.import_catalog(write_batch(tmp_path, data), database, update_resolutions=True)
    assert report.status == "rejected"
    assert "immutable" in str(report)
    assert CatalogRepository(database).read() == original


def test_subset_batch_appends_without_removing_existing_products(tmp_path: Path) -> None:
    database = tmp_path / "catalog.db"
    migrate(database)
    importer.import_catalog(write_batch(tmp_path), database)
    original = CatalogRepository(database).read()
    data = catalog()
    data["products"][0].update(
        product_id="synthetic-100ml", variant="formulation-a-100ml", pack_size="100 ml"
    )
    for item in data["observations"]:
        item["product_id"] = "synthetic-100ml"
        item["evidence_id"] += "-100"
        if item["field_name"] == "variant":
            item["value"] = "formulation-a-100ml"
        elif item["field_name"] == "pack_size":
            item["value"] = "100 ml"
    for item in data["resolutions"]:
        item["product_id"] = "synthetic-100ml"
        item["evidence_ids"] = [eid + "-100" for eid in item["evidence_ids"]]
    report = importer.import_catalog(write_batch(tmp_path, data), database)
    assert report.committed
    assert report.unchanged == 2  # Reuse both registered sources.
    stored = CatalogRepository(database).read()
    assert len(stored.products) == 2
    assert all(o in stored.observations for o in original.observations)


def test_second_id_for_existing_variant_is_rejected_after_merge(tmp_path: Path) -> None:
    database = tmp_path / "catalog.db"
    migrate(database)
    importer.import_catalog(write_batch(tmp_path), database)
    original = CatalogRepository(database).read()
    data = catalog()
    data["products"][0]["product_id"] = "second-id"
    for item in data["observations"]:
        item["product_id"] = "second-id"
        item["evidence_id"] += "-second"
    for item in data["resolutions"]:
        item["product_id"] = "second-id"
        item["evidence_ids"] = [eid + "-second" for eid in item["evidence_ids"]]
    report = importer.import_catalog(write_batch(tmp_path, data), database)
    assert report.status == "rejected"
    assert "variant" in str(report)
    assert CatalogRepository(database).read() == original


@pytest.mark.parametrize(
    "mutation", ["disabled", "permission", "unknown", "unverified", "snapshot"]
)
def test_source_permission_and_evidence_links_are_required(tmp_path: Path, mutation: str) -> None:
    data = catalog()
    if mutation == "disabled":
        data["sources"][0]["enabled"] = False
    elif mutation == "permission":
        data["sources"][0]["permission_reference"] = ""
    elif mutation == "unknown":
        data["observations"][0]["source_id"] = "missing"
    elif mutation == "unverified":
        data["observations"][0]["validation_status"] = "unverified"
    else:
        next(o for o in data["observations"] if o["field_name"] == "rating")["snapshot_id"] = (
            "incompatible"
        )
    database = tmp_path / "catalog.db"
    migrate(database)
    report = importer.import_catalog(write_batch(tmp_path, data), database)
    assert report.status == "rejected"
    assert not CatalogRepository(database).read().observations


def test_limits_encoding_shapes_and_unknown_fields_do_not_leak(tmp_path: Path, monkeypatch) -> None:
    database = tmp_path / "absent.db"
    batch = tmp_path / "private-sentinel.json"
    monkeypatch.setattr(importer, "MAX_INPUT_BYTES", 32)
    batch.write_bytes(b" " * 33)
    assert not importer.import_catalog(batch, database).rows_known
    batch.write_bytes(b"\xff")
    assert importer.import_catalog(batch, database).status == "failed"
    for payload in [[], None, {}, {"private-sentinel": 1}, {"contract_version": "catalog-v2"}]:
        batch.write_text(json.dumps(payload), encoding="utf-8")
        report = importer.import_catalog(batch, database)
        assert not report.committed
        assert "private-sentinel" not in str(report)
    assert not database.exists()


def test_cli_configuration_and_argument_failures_are_sanitized(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from scripts import import_catalog as command

    assert command.main(["private-sentinel", "--private-sentinel"]) == 1
    assert "private-sentinel" not in capsys.readouterr().out
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", "")
    assert command.main(["private-sentinel"]) == 1
    output = capsys.readouterr()
    assert "private-sentinel" not in output.out + output.err
    assert json.loads(output.out)["issues"][0]["row"] == "configuration"


def test_cli_uses_settings_database_path(tmp_path: Path, monkeypatch, capsys) -> None:
    from scripts import import_catalog as command

    database = tmp_path / "configured.db"
    migrate(database)
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(database))
    assert command.main([str(write_batch(tmp_path))]) == 0
    assert json.loads(capsys.readouterr().out)["committed"]
    assert len(CatalogRepository(database).read().products) == 1


def test_json_numeric_ratings_keep_exact_decimal_text(tmp_path: Path) -> None:
    from decimal import Decimal

    data = catalog()
    next(o for o in data["observations"] if o["field_name"] == "rating")["value"] = {
        "score": "EXACT_NUMBER",
        "scale_min": "0",
        "scale_max": "5",
    }
    batch = write_batch(tmp_path, data)
    batch.write_text(
        batch.read_text().replace('"EXACT_NUMBER"', "4.123456789012345678901"), encoding="utf-8"
    )
    database = tmp_path / "catalog.db"
    migrate(database)
    assert importer.import_catalog(batch, database).committed
    rating = CatalogRepository(database).read().resolved_value("synthetic-50ml", "rating")
    assert rating.score == Decimal("4.123456789012345678901")


def test_module_command_from_separate_process(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    database = tmp_path / "catalog.db"
    migrate(database)
    batch = write_batch(tmp_path)
    environment = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    result = subprocess.run(
        [sys.executable, "-m", "scripts.import_catalog", str(batch), "--database", str(database)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout)["committed"]
    assert not result.stderr


def test_extreme_json_number_is_a_sanitized_failure(tmp_path: Path) -> None:
    batch = tmp_path / "private-sentinel.json"
    batch.write_text("1e999999999999999999999", encoding="utf-8")
    report = importer.import_catalog(batch, tmp_path / "missing.db")
    assert report.status == "failed"
    assert not report.rows_known
    assert "private-sentinel" not in str(report)


def test_cli_unreadable_configuration_is_sanitized(tmp_path: Path, monkeypatch, capsys) -> None:
    from scripts import import_catalog as command

    def unreadable_settings():
        raise OSError("private-sentinel")

    monkeypatch.setattr(command, "Settings", unreadable_settings)
    assert command.main([str(write_batch(tmp_path))]) == 1
    output = capsys.readouterr()
    assert "private-sentinel" not in output.out + output.err
    assert json.loads(output.out)["issues"][0]["row"] == "configuration"
