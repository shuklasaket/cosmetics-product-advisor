"""US-109 synthetic shopper checks for compact verification summaries."""

import pytest
from test_controller_integration import response
from test_conversation_ui import page_with, submit
from test_ranking_ui import find, store

from repositories.catalog import CatalogRepository, migrate
from schemas.catalog import CatalogEnvelope


@pytest.mark.parametrize("mode", ["structured", "conversation"])
@pytest.mark.parametrize("count", [0, 1, 5, 7])
def test_compact_verification_rows_and_snapshot(tmp_path, monkeypatch, mode, count):
    if mode == "structured":
        store(count, ingredient_declaration=None)
        page = find()
    else:
        page, worker = page_with(tmp_path, monkeypatch, handler=response, count=count)
        repo = CatalogRepository(worker.settings.database_path)
        data = repo.read().model_dump()
        for observation in data["observations"]:
            if observation["field_name"] == "ingredient_declaration":
                observation["value"] = None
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
        cells = [cell for cell in table["Requires verification"] if cell]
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
        assert "Requires verification" not in [s.value for s in page.subheader]
        return
    section = page.get_by_key("verification_products")
    assert [s.value for s in section.subheader] == ["Requires verification"]
    assert [t.value for t in section.text] == [
        f"{index}. Synthetic Brand · Synthetic Screen" for index in range(1, min(count, 5) + 1)
    ]
    assert len(section.link_button) == min(count, 5)
    assert all(link.url == "https://example.test/facts" for link in section.link_button)
    assert not section.caption and not section.dataframe and not section.button
    assert "Withheld products" not in [s.value for s in page.subheader]
    assert not any(c.value.startswith("Recommendation ") for c in page.caption)
    page.run()
    assert len(page.get_by_key("verification_products").text) == min(count, 5)
    if mode == "conversation":
        published = worker.snapshot().result
        assert len(published.verification_products) == min(count, 5)
        assert all(
            "incomplete_ingredient_evidence" in c.reason_codes
            for c in published.ranking.eligibility.verification_required
        )
        data = repo.read().model_dump()
        for observation in data["observations"]:
            observation["source_reference"] = "https://example.test/new-snapshot"
        repo.path.unlink()
        migrate(repo.path)
        repo.save(CatalogEnvelope.model_validate(data))
        page.run()
        assert all(
            link.url == "https://example.test/facts"
            for link in page.get_by_key("verification_products").link_button
        )
        page.button(key="reset_conversation").click().run()
    else:
        page.button(key="clear_search").click().run()
    assert not page.exception
    assert "Requires verification" not in [s.value for s in page.subheader]
