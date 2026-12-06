"""US-035: transport fixtures exercise the actual manual refresh and SQLite path."""

import json
from pathlib import Path

import httpx
import pytest
from test_prd02_release_evidence import EVIDENCE, SEED

from repositories.catalog import CatalogRepository, migrate
from repositories.refresh import RefreshRepository
from scripts.import_prd02_release_evidence import import_prd02_release_evidence
from scripts.verify_refresh_journey import verify_refresh_journey
from services.catalog_import import import_catalog
from services.open_beauty_facts import OpenBeautyFactsClient


def prepared(tmp_path: Path, monkeypatch, *, mismatch: bool = False, timeout: bool = False):
    database = tmp_path / "catalog.db"
    migrate(database)
    assert import_catalog(SEED, database).status == "committed"
    assert import_prd02_release_evidence(EVIDENCE, database).status == "committed"
    mappings = json.loads(EVIDENCE.read_text())["mappings"]
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if timeout:
            raise httpx.ReadTimeout("SOURCE-SECRET")
        mapping = next(m for m in mappings if f"/{m['external_id']}.json" in str(request.url))
        return httpx.Response(
            200,
            json={
                "status": "success",
                "product": {
                    "brands": mapping["source_brand"],
                    "product_name": mapping["source_name"],
                    "quantity": mapping["source_pack_size"],
                    "ingredients_text_en": "Changed formulation"
                    if mismatch
                    else mapping["source_ingredient_declaration"],
                    "untrusted": "SOURCE-SECRET",
                },
            },
        )

    monkeypatch.setattr(
        "services.manual_refresh.OpenBeautyFactsClient",
        lambda source: OpenBeautyFactsClient(
            source,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            sleep=lambda _: None,
        ),
    )
    return database, calls


def test_five_distinct_fetch_cache_and_provenance_with_unchanged_selection(tmp_path, monkeypatch):
    database, calls = prepared(tmp_path, monkeypatch)
    before = CatalogRepository(database).read()
    report = verify_refresh_journey(database)
    assert report["status"] == "passed"
    assert len(report["products"]) == 5
    assert len({p["product_id"] for p in report["products"]}) == 5
    assert len(calls) == 5
    assert all(
        p["fetch_status"] == "fetched" and p["cache_status"] == "cached" for p in report["products"]
    )
    assert all(p["fetch_attempts"] == 1 and p["cache_attempts"] == 0 for p in report["products"])
    assert all(p["provenance_complete"] and p["cache_preserves_dates"] for p in report["products"])
    after = CatalogRepository(database).read()
    assert before.resolutions == after.resolutions
    assert after.observations[: len(before.observations)] == before.observations
    assert "SOURCE-SECRET" not in json.dumps(report) + database.read_bytes().decode(errors="ignore")


@pytest.mark.parametrize("kind", ["mismatch", "timeout"])
def test_failed_journey_is_not_accepted_and_keeps_last_valid_facts(tmp_path, monkeypatch, kind):
    database, calls = prepared(tmp_path, monkeypatch, **{kind: True})
    before = CatalogRepository(database).read()
    report = verify_refresh_journey(database)
    assert report["status"] == "failed"
    assert len(report["products"]) == 5
    assert len(calls) == (30 if kind == "timeout" else 5)
    assert CatalogRepository(database).read() == before
    assert not any(p["passed"] for p in report["products"])
    assert all(
        len(RefreshRepository(database).outcomes(p["product_id"])) >= 2 for p in report["products"]
    )
    assert "SOURCE-SECRET" not in json.dumps(report)


def test_missing_history_fails_before_dispatch(tmp_path):
    database = tmp_path / "catalog.db"
    migrate(database)
    assert import_catalog(SEED, database).status == "committed"
    report = verify_refresh_journey(database)
    assert report["status"] == "failed"
    assert report["products"] == []
