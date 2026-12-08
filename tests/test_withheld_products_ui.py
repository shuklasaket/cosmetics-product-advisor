"""US-107 synthetic end-to-end presentation checks; no genuine product claims."""

import pytest
from test_controller_integration import response
from test_conversation_ui import page_with, submit
from test_ranking_ui import find, store

from repositories.catalog import CatalogRepository, migrate
from schemas.catalog import CatalogEnvelope


@pytest.mark.parametrize("mode", ["structured", "conversation"])
@pytest.mark.parametrize("count", [0, 1, 5, 7])
def test_only_five_numbered_brand_name_and_url_rows(tmp_path, monkeypatch, mode, count):
    if mode == "structured":
        store(count, price_paise=80_001)
        page = find()
    else:
        page, worker = page_with(tmp_path, monkeypatch, handler=response, count=count)
        repo = CatalogRepository(worker.settings.database_path)
        data = repo.read().model_dump()
        for observation in data["observations"]:
            if observation["field_name"] == "price_paise":
                observation["value"] = 80_001
        repo.path.unlink()
        migrate(repo.path)
        repo.save(CatalogEnvelope.model_validate(data))
        submit(page, worker, "sunscreen oily INR 800")
    assert not page.exception
    if mode == "structured":
        table = page.table[0].value
        assert list(table.columns) == [
            "Catalog Discovery",
            "Ranked Shortlist",
            "Matching products",
            "Withheld Products",
            "Requires verification",
        ]
        cells = table["Withheld Products"].tolist()
        if count:
            assert len(cells) == min(count, 5)
            assert all(
                cell.startswith(f"{index}\\. Synthetic Brand · Synthetic Screen")
                and "https://example.test/facts" in cell
                for index, cell in enumerate(cells, 1)
            )
        else:
            assert cells == ["None"]
        assert not any(c.value.startswith("Recommendation ") for c in page.caption)
        page.run()
        assert page.table[0].value.equals(table)
        page.button(key="clear_search").click().run()
        assert not page.exception and not page.table
        return
    if not count:
        assert "Withheld products" not in [s.value for s in page.subheader]
        return
    section = page.get_by_key("withheld_products")
    assert [s.value for s in section.subheader] == ["Withheld products"]
    assert [t.value for t in section.text] == [
        f"{index}. Synthetic Brand · Synthetic Screen" for index in range(1, min(count, 5) + 1)
    ]
    assert len(section.link_button) == min(count, 5)
    assert all(link.url == "https://example.test/facts" for link in section.link_button)
    assert not section.caption and not section.dataframe and not section.button
    assert not any(c.value.startswith("Recommendation ") for c in page.caption)
    page.run()
    assert len(page.get_by_key("withheld_products").text) == min(count, 5)
    if mode == "conversation":
        published = worker.snapshot().result
        assert len(published.withheld_products) == min(count, 5)
        assert all("over_budget" in c.reason_codes for c in published.ranking.eligibility.excluded)
        # Rerender must not reread names/URLs from a newer database snapshot.
        data = repo.read().model_dump()
        for observation in data["observations"]:
            observation["source_reference"] = "https://example.test/new-snapshot"
        repo.path.unlink()
        migrate(repo.path)
        repo.save(CatalogEnvelope.model_validate(data))
        page.run()
        assert all(
            link.url == "https://example.test/facts"
            for link in page.get_by_key("withheld_products").link_button
        )
        page.button(key="reset_conversation").click().run()
    else:
        page.button(key="clear_search").click().run()
    assert not page.exception
    assert "Withheld products" not in [s.value for s in page.subheader]
