"""Regression cases split by responsibility; shared fixtures retain one definition."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_app import APP, submit_default_search
from test_refresh_commit import lookup, mapping, seeded
from test_refresh_ui import expired_catalog_clock as expired_catalog_clock
from test_refresh_ui import install_http as install_http
from test_refresh_ui import mapped_page as mapped_page
from test_refresh_ui import operator_view_enabled as operator_view_enabled
from test_refresh_ui import response_product as response_product

from repositories.refresh import RefreshRepository


def test_operator_status_shows_counts_and_recovery_without_search_inputs(
    tmp_path: Path, monkeypatch, expired_catalog_clock, operator_view_enabled
) -> None:
    page = mapped_page(tmp_path, monkeypatch)
    page.toggle(key="show_operator_status").set_value(True).run()
    assert not page.exception
    text = "\n".join(item.value for item in page.text)
    assert "Product ID: synthetic-50ml" in text
    assert "Stale facts: 13" in text
    assert "Conflicting facts: 0" in text
    assert any("Review stale" in item.value for item in page.info)


def test_stale_cache_failure_keeps_evidence_dates(tmp_path: Path, monkeypatch) -> None:
    from datetime import timedelta

    import httpx
    from test_open_beauty_facts import Clock

    from repositories.catalog import CatalogRepository

    clock = Clock()
    fail = False

    def handler(_):
        if fail:
            raise httpx.ReadTimeout("REMOTE-SECRET-SENTINEL")
        return httpx.Response(200, json=response_product())

    install_http(monkeypatch, handler, clock.now)
    page = mapped_page(tmp_path, monkeypatch)
    page.button(key="refresh_synthetic-50ml").click().run()
    before = CatalogRepository(tmp_path / "synthetic.db").read()
    fail = True
    clock.value += timedelta(days=31)
    page.button(key="refresh_synthetic-50ml").click().run()
    assert not page.exception
    assert "Last refresh: stale" in [item.value for item in page.text]
    assert any("timeout" in item.value for item in page.warning)
    assert CatalogRepository(tmp_path / "synthetic.db").read() == before


def test_stored_review_required_outcome_exposes_field_statuses_after_restart(
    tmp_path: Path, monkeypatch
) -> None:
    path, _ = seeded(tmp_path)
    candidate = lookup()
    candidate = candidate.model_copy(
        update={
            "refresh": candidate.refresh.model_copy(
                update={
                    "status": "partial",
                    "error_code": "incomplete_payload",
                    "evidence_ids": tuple(
                        item.evidence_id
                        for item in candidate.observations
                        if item.field_name != "ingredient_declaration"
                    ),
                }
            ),
            "fields": tuple(
                item for item in candidate.fields if item.field_name != "ingredient_declaration"
            )
            + (candidate.fields[-1].model_copy(update={"status": "missing", "evidence_id": None}),),
            "observations": tuple(
                item
                for item in candidate.observations
                if item.field_name != "ingredient_declaration"
            ),
        }
    )
    assert RefreshRepository(path).commit(candidate, mapping()).status == "review_required"

    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(path))
    page = AppTest.from_file(str(APP)).run()
    submit_default_search(page)
    page.session_state["selected_product_id"] = "synthetic-50ml"
    page.run()

    assert not page.exception
    text = "\n".join(item.value for item in page.text)
    assert "Last refresh: partial" in text
    assert "ingredient_declaration: missing" in text


def test_storage_failure_is_not_presented_as_saved_success(tmp_path: Path, monkeypatch) -> None:
    import httpx

    from repositories.refresh import RefreshCommitReport

    install_http(monkeypatch, lambda _: httpx.Response(200, json=response_product()))
    page = mapped_page(tmp_path, monkeypatch)
    monkeypatch.setattr(
        RefreshRepository,
        "commit",
        lambda *args: RefreshCommitReport("failed", reason_code="storage_failed"),
    )
    page.button(key="refresh_synthetic-50ml").click().run()
    assert not page.exception
    assert "Last refresh: fetched" in [item.value for item in page.text]
    assert any(
        "storage_failed" in item.value and "not saved" in item.value for item in page.warning
    )
    assert len(RefreshRepository(tmp_path / "synthetic.db").outcomes("synthetic-50ml")) == 1


def test_revoked_source_disables_action_and_service_rechecks_authorization(
    tmp_path: Path, monkeypatch
) -> None:
    from repositories.source_registry import SourceRegistryRepository
    from schemas.refresh import SourceRegistry
    from services.manual_refresh import ManualRefreshService, RefreshUnavailableError

    page = mapped_page(tmp_path, monkeypatch)
    path = tmp_path / "synthetic.db"
    service = ManualRefreshService(path)
    service.target("synthetic-50ml")
    registry = SourceRegistryRepository(path)
    registry.replace(
        SourceRegistry(
            version="approved-sources-v1",
            sources=tuple(s.model_copy(update={"enabled": False}) for s in registry.read().sources),
        )
    )
    with pytest.raises(RefreshUnavailableError, match="approve"):
        service.refresh("synthetic-50ml")
    page.run()
    assert not page.exception
    assert page.button(key="refresh_synthetic-50ml").disabled
    assert len(RefreshRepository(path).outcomes("synthetic-50ml")) == 1


def test_no_mapping_keeps_catalog_read_only(tmp_path: Path, monkeypatch) -> None:
    path, _ = seeded(tmp_path)
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(path))
    page = AppTest.from_file(str(APP)).run()
    submit_default_search(page)
    page.session_state["selected_product_id"] = "synthetic-50ml"
    page.run()
    assert not page.exception
    assert page.button(key="refresh_synthetic-50ml").disabled
    assert any("mapping outside" in item.value for item in page.info)


def test_operator_unavailable_storage_is_safe_and_does_not_create_database(
    operator_view_enabled,
) -> None:
    page = AppTest.from_file(str(APP)).run()
    page.toggle(key="show_operator_status").set_value(True).run()
    assert not page.exception
    assert any("Catalog unavailable" in item.value for item in page.warning)
    assert not Path("database/advisor.db").exists()


def test_operator_reports_errors_and_excludes_private_session_fields(
    tmp_path: Path, monkeypatch, operator_view_enabled
) -> None:
    import httpx

    install_http(monkeypatch, lambda _: httpx.Response(429, headers={"Retry-After": "60"}))
    page = mapped_page(tmp_path, monkeypatch)
    page.session_state["private_test_input"] = "USER-SECRET-SENTINEL"
    page.button(key="refresh_synthetic-50ml").click().run()
    page.toggle(key="show_operator_status").set_value(True).run()
    operator = page.container(key="operator_status")
    visible = "\n".join(
        item.value for kind in ("text", "warning", "info", "caption") for item in operator.get(kind)
    )
    assert not page.exception
    assert "rate_limited" in visible
    assert "Product ID: synthetic-50ml" in visible
    assert "USER-SECRET-SENTINEL" not in visible
    assert b"USER-SECRET-SENTINEL" not in (tmp_path / "synthetic.db").read_bytes()


def test_non_barcode_mapping_stays_read_only(tmp_path: Path, monkeypatch) -> None:
    """The mapping contract accepts identifiers; the OBF UI needs a barcode."""
    from schemas.refresh import RefreshLookup

    path, _ = seeded(tmp_path)
    data = lookup().model_dump(mode="json")
    data["refresh"]["external_id"] = "not-a-barcode"
    for observation in data["observations"]:
        observation["source_reference"] = observation["source_reference"].replace(
            "8901234567890", "not-a-barcode"
        )
    report = RefreshRepository(path).commit(
        RefreshLookup.model_validate(data), mapping(external_id="not-a-barcode")
    )
    assert report.status == "committed"
    monkeypatch.setenv("ADVISOR_DATABASE_PATH", str(path))
    page = AppTest.from_file(str(APP)).run()
    submit_default_search(page)
    page.session_state["selected_product_id"] = "synthetic-50ml"
    page.run()
    assert not page.exception
    assert page.button(key="refresh_synthetic-50ml").disabled
