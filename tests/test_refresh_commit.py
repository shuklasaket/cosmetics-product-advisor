"""US-039: synthetic refresh candidates and temporary SQLite only."""

from datetime import UTC, datetime
from pathlib import Path

from test_catalog_contracts import catalog, source

from repositories.catalog import CatalogRepository, migrate
from repositories.refresh import RefreshRepository
from repositories.source_registry import SourceRegistryRepository
from schemas.catalog import CatalogEnvelope, FactObservation
from schemas.refresh import (
    ApprovedSource,
    RefreshLookup,
    RefreshResult,
    RetrievedField,
    ReviewedVariantMapping,
    SourceRegistry,
)

STAMP = datetime(2026, 10, 20, 10, tzinfo=UTC)


def approved_source() -> ApprovedSource:
    return ApprovedSource(
        source_id="open-beauty-facts",
        source_type="dataset",
        endpoints=("https://world.openbeautyfacts.org/api/v3/product/",),
        redirect_origins=(),
        access_conditions="Synthetic fixture",
        reuse_conditions="Synthetic fixture",
        permission_reference="document:synthetic-permission",
        attribution="Synthetic fixture",
        checked_on="2026-10-20",
        enabled=True,
        external_id_namespace="open-beauty-facts-barcode",
    )


def seeded(tmp_path: Path) -> tuple[Path, CatalogRepository]:
    path = tmp_path / "synthetic.db"
    migrate(path)
    data = catalog()
    data["sources"].append(dict(source("open-beauty-facts"), source_type="dataset"))
    repo = CatalogRepository(path)
    repo.save(CatalogEnvelope.model_validate(data))
    SourceRegistryRepository(path).replace(
        SourceRegistry(
            version="approved-sources-v1",
            sources=(approved_source(),),
        )
    )
    return path, repo


def lookup(*, ingredient: str = "Synthetic A, B") -> RefreshLookup:
    values = {
        "brand": "Synthetic Brand",
        "name": "Synthetic Screen",
        "pack_size": "50 ml",
        "ingredient_declaration": ingredient,
    }
    observations = tuple(
        FactObservation(
            evidence_id=f"obf-{field}-1",
            product_id="synthetic-50ml",
            source_id="open-beauty-facts",
            field_name=field,
            value=value,
            source_reference="https://world.openbeautyfacts.org/api/v3/product/8901234567890.json",
            retrieved_at=STAMP,
            verified_at=STAMP,
            content_version=f"sha256:synthetic-{field}-{value}",
            snapshot_id="synthetic-snapshot",
            validation_status="unverified",
        )
        for field, value in values.items()
    )
    return RefreshLookup(
        refresh=RefreshResult(
            status="fetched",
            source_id="open-beauty-facts",
            external_id="8901234567890",
            product_id="synthetic-50ml",
            evidence_ids=tuple(item.evidence_id for item in observations),
            cache_state="miss",
            attempts=1,
            started_at=STAMP,
            retrieved_at=STAMP,
            completed_at=STAMP,
        ),
        fields=tuple(
            RetrievedField(
                field_name=item.field_name, status="returned", evidence_id=item.evidence_id
            )
            for item in observations
        ),
        observations=observations,
    )


def mapping(**changes: object) -> ReviewedVariantMapping:
    data: dict[str, object] = {
        "source_id": "open-beauty-facts",
        "external_id": "8901234567890",
        "product_id": "synthetic-50ml",
        "catalog_brand": "Synthetic Brand",
        "catalog_name": "Synthetic Screen",
        "catalog_variant": "formulation-a-50ml",
        "catalog_pack_size": "50 ml",
        "source_brand": "Synthetic Brand",
        "source_name": "Synthetic Screen",
        "source_pack_size": "50 ml",
        "source_ingredient_declaration": "Synthetic A, B",
        "review_reference": "document:synthetic-review",
        "reviewed_at": STAMP,
    }
    data.update(changes)
    return ReviewedVariantMapping.model_validate(data)


def test_reviewed_mapping_commits_history_and_outcome_atomically(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    result = RefreshRepository(path).commit(lookup(), mapping())
    assert result.status == "committed"
    after = catalog_repo.read()
    assert len(after.observations) == len(before.observations) + 4
    assert after.resolved_value("synthetic-50ml", "ingredient_declaration") == "Synthetic A, B"
    assert all(item.validation_status == "unverified" for item in after.observations[-4:])
    assert len(RefreshRepository(path).outcomes("synthetic-50ml")) == 1
    assert RefreshRepository(path).mappings("synthetic-50ml")[0].mapping == mapping()


def test_uncertain_mapping_retains_rejected_outcome_without_catalog_mutation(
    tmp_path: Path,
) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    result = RefreshRepository(path).commit(lookup(), mapping(source_pack_size="100 ml"))
    assert result.status == "review_required"
    assert result.outcome_id is not None
    assert catalog_repo.read() == before
    outcomes = RefreshRepository(path).outcomes("synthetic-50ml")
    assert len(outcomes) == 1
    assert outcomes[0].decision == "failed"
    assert outcomes[0].mapping_id is None
    assert outcomes[0].fields == lookup().fields


def test_identical_replay_adds_no_duplicate_evidence_or_outcome(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    first = RefreshRepository(path).commit(lookup(), mapping())
    after_first = catalog_repo.read()
    second = RefreshRepository(path).commit(lookup(), mapping())
    assert first.status == "committed"
    assert second.status == "unchanged"
    assert catalog_repo.read() == after_first
    assert len(RefreshRepository(path).outcomes("synthetic-50ml")) == 1


def test_formula_change_requires_new_review_and_preserves_last_valid(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    result = RefreshRepository(path).commit(lookup(ingredient="Different formula"), mapping())
    assert result.status == "review_required"
    assert catalog_repo.read() == before


def test_disabled_source_cannot_commit_candidate_evidence(tmp_path: Path) -> None:
    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    SourceRegistryRepository(path).replace(
        SourceRegistry(version="approved-sources-v1", sources=())
    )
    result = RefreshRepository(path).commit(lookup(), mapping())
    assert result.status == "rejected"
    assert catalog_repo.read() == before
    assert RefreshRepository(path).outcomes("synthetic-50ml") == ()


def test_storage_failure_rolls_back_mapping_evidence_and_outcome(tmp_path: Path) -> None:
    from repositories.catalog import connection

    path, catalog_repo = seeded(tmp_path)
    before = catalog_repo.read()
    with connection(path) as con:
        con.execute(
            "CREATE TRIGGER fail_outcome BEFORE INSERT ON refresh_outcomes "
            "BEGIN SELECT RAISE(ABORT, 'private-sentinel'); END"
        )
    result = RefreshRepository(path).commit(lookup(), mapping())
    assert result.status == "failed"
    assert "private-sentinel" not in str(result)
    assert catalog_repo.read() == before
    assert RefreshRepository(path).outcomes("synthetic-50ml") == ()
    with connection(path, readonly=True) as con:
        assert con.execute("SELECT count(*) FROM variant_mappings").fetchone()[0] == 0
