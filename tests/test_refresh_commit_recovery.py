"""Regression cases split by responsibility; shared fixtures retain one definition."""

from pathlib import Path

import httpx
from test_catalog_contracts import catalog
from test_refresh_commit import STAMP as STAMP
from test_refresh_commit import approved_source as approved_source
from test_refresh_commit import lookup as lookup
from test_refresh_commit import mapping as mapping
from test_refresh_commit import seeded as seeded

from repositories.refresh import RefreshRepository
from repositories.source_registry import SourceRegistryRepository
from schemas.catalog import CatalogEnvelope
from schemas.refresh import (
    RefreshLookup,
    RefreshResult,
    RetrievedField,
)
from services.catalog_policy import evaluate_catalog
from services.open_beauty_facts import OpenBeautyFactsClient


def test_failed_refresh_records_outcome_without_advancing_fact_dates(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    failed = RefreshLookup(
        refresh=RefreshResult(
            status="unavailable",
            source_id="open-beauty-facts",
            external_id="8901234567890",
            product_id="synthetic-50ml",
            evidence_ids=(),
            cache_state="miss",
            attempts=3,
            started_at=STAMP,
            completed_at=STAMP,
            error_code="timeout",
        ),
        fields=(),
        observations=(),
    )
    first = RefreshRepository(path).commit(failed)
    second = RefreshRepository(path).commit(failed)
    assert first.status == "committed"
    assert second.status == "unchanged"
    assert catalog_repo.read() == before
    outcomes = RefreshRepository(path).outcomes("synthetic-50ml")
    assert len(outcomes) == 1
    assert outcomes[0].refresh.error_code == "timeout"


def test_missing_mapping_and_incomplete_identity_require_review(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    assert RefreshRepository(path).commit(lookup()).status == "review_required"
    incomplete = lookup().model_copy(
        update={
            "refresh": lookup().refresh.model_copy(
                update={"status": "partial", "error_code": "incomplete_payload"}
            ),
            "fields": tuple(item for item in lookup().fields if item.field_name != "pack_size"),
            "observations": tuple(
                item for item in lookup().observations if item.field_name != "pack_size"
            ),
        }
    )
    incomplete = incomplete.model_copy(
        update={
            "refresh": incomplete.refresh.model_copy(
                update={"evidence_ids": tuple(item.evidence_id for item in incomplete.observations)}
            )
        }
    )
    assert RefreshRepository(path).commit(incomplete, mapping()).status == "review_required"
    assert catalog_repo.read() == before


def test_v2_upgrade_keeps_catalog_registry_and_backup(tmp_path: Path, monkeypatch) -> None:
    from repositories import catalog as storage

    path = tmp_path / "upgrade.db"
    with monkeypatch.context() as patch:
        patch.setattr(storage, "SCHEMA_VERSION", 2)
        storage.migrate(path)
        original = CatalogEnvelope.model_validate(catalog())
        storage.CatalogRepository(path).save(original)
        with storage.connection(path) as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                "INSERT INTO approved_sources(payload) VALUES (?)",
                (approved_source().model_dump_json(),),
            )
            con.execute("COMMIT")
    backup = storage.migrate(path)
    assert backup is not None
    with storage.connection(backup, readonly=True) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 2
        assert con.execute("SELECT count(*) FROM approved_sources").fetchone()[0] == 1
    assert storage.CatalogRepository(path).read() == original
    assert SourceRegistryRepository(path).read().sources == (approved_source(),)
    assert RefreshRepository(path).outcomes("synthetic-50ml") == ()


def test_source_reference_must_match_reviewed_external_id(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    candidate = lookup()
    other = candidate.observations[0].model_copy(
        update={
            "source_reference": "https://world.openbeautyfacts.org/api/v3/product/0000000000000.json"
        }
    )
    candidate = candidate.model_copy(update={"observations": (other, *candidate.observations[1:])})
    assert RefreshRepository(path).commit(candidate, mapping()).status == "rejected"
    assert catalog_repo.read() == before


def test_duplicate_field_candidates_are_rejected(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    candidate = lookup()
    duplicate = candidate.observations[0].model_copy(update={"evidence_id": "obf-brand-2"})
    candidate = candidate.model_copy(
        update={
            "observations": (*candidate.observations, duplicate),
            "fields": (
                *candidate.fields,
                RetrievedField(
                    field_name="brand", status="returned", evidence_id=duplicate.evidence_id
                ),
            ),
            "refresh": candidate.refresh.model_copy(
                update={"evidence_ids": (*candidate.refresh.evidence_ids, duplicate.evidence_id)}
            ),
        }
    )
    assert RefreshRepository(path).commit(candidate, mapping()).status == "rejected"
    assert catalog_repo.read() == before


def test_wrong_external_id_namespace_is_rejected(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    registry = SourceRegistryRepository(path).read()
    SourceRegistryRepository(path).replace(
        registry.model_copy(
            update={
                "sources": (
                    registry.sources[0].model_copy(
                        update={"external_id_namespace": "different-namespace"}
                    ),
                )
            }
        )
    )
    assert RefreshRepository(path).commit(lookup(), mapping()).status == "rejected"
    assert catalog_repo.read() == before


def test_invalid_outcome_cannot_reference_uncommitted_candidates(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    candidate = lookup()
    candidate = candidate.model_copy(
        update={
            "refresh": candidate.refresh.model_copy(
                update={"status": "invalid", "error_code": "invalid_payload"}
            )
        }
    )
    assert RefreshRepository(path).commit(candidate).status == "rejected"
    assert catalog_repo.read() == before
    assert RefreshRepository(path).outcomes("synthetic-50ml") == ()


def test_unverified_identity_conflict_withholds_qualification_but_keeps_selected_fact(
    tmp_path: Path,
) -> None:
    path, catalog_repo = seeded(tmp_path)
    candidate = lookup()
    renamed = candidate.observations[1].model_copy(update={"value": "Different label"})
    candidate = candidate.model_copy(
        update={
            "observations": (
                candidate.observations[0],
                renamed,
                *candidate.observations[2:],
            )
        }
    )
    assert (
        RefreshRepository(path).commit(candidate, mapping(source_name="Different label")).status
        == "committed"
    )
    current = catalog_repo.read()
    assert current.resolved_value("synthetic-50ml", "name") == "Synthetic Screen"
    qualification = evaluate_catalog(current, now=STAMP).qualification("synthetic-50ml")
    assert not qualification.qualified
    assert "unresolved_identity" in qualification.reason_codes


def test_adapter_to_repository_cached_replay_reuses_evidence(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    calls = 0

    def respond(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "status": "success",
                "product": {
                    "brands": "Synthetic Brand",
                    "product_name": "Synthetic Screen",
                    "quantity": "50 ml",
                    "ingredients_text_en": "Synthetic A, B",
                },
            },
        )

    client = OpenBeautyFactsClient(
        approved_source(),
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
        now=lambda: STAMP,
    )
    first = client.lookup(product_id="synthetic-50ml", external_id="8901234567890")
    assert RefreshRepository(path).commit(first, mapping()).status == "committed"
    count = len(catalog_repo.read().observations)
    cached = client.lookup(product_id="synthetic-50ml", external_id="8901234567890")
    assert cached.refresh.status == "cached"
    assert RefreshRepository(path).commit(cached, mapping()).evidence_added == 0
    assert len(catalog_repo.read().observations) == count
    assert calls == 1
