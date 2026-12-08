"""US-075 bounded genuine recheck; fixed published examples, no private profiles."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from repositories.catalog import CatalogRepository, migrate
from schemas.requirements import UserRequirements
from services.catalog_import import import_catalog
from services.ingredient_rules import RULE_MANIFEST_PATH, RuleManifestStore
from services.ranking_scores import rank_products

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


def test_genuine_recheck_enables_both_examples_without_losing_history(tmp_path):
    database = tmp_path / "catalog.db"
    migrate(database)
    assert import_catalog(ROOT / "data/seed/catalog-v1.json", database).status == "committed"
    before = CatalogRepository(database).read()
    batch = ROOT / "data/seed/catalog-recheck-20261206.json"
    assert import_catalog(batch, database, update_resolutions=True).status in {
        "committed",
        "unchanged",
    }
    assert import_catalog(batch, database, update_resolutions=True).status == "unchanged"
    after = CatalogRepository(database).read()
    assert after.products == before.products
    assert after.observations[: len(before.observations)] == before.observations
    rules = RuleManifestStore().refresh(RULE_MANIFEST_PATH).rules
    assert rules is not None
    for category, skin, budget, expected in (
        ("sunscreen", "oily", "800", "foxtale-glow-spf50-50ml"),
        ("moisturiser", "dry", "600", "foxtale-hydrating-ceramide-moisturizer-50ml"),
    ):
        request = UserRequirements(category=category, skin_type=skin, budget_inr=Decimal(budget))
        result = rank_products(request, after, rules, now=NOW)
        assert result.shortlist[0].product_id == expected
        assert len(result.shortlist) <= 5
        score = result.shortlist[0]
        assert score.review == 0
        assert score.suitability == score.ingredient == 100
        assert score.review_details.analyzed_count == 0
        assert (
            result.audit_artifact()
            == rank_products(request, after, rules, now=NOW).audit_artifact()
        )
        stale = rank_products(request, after, rules, now=NOW + timedelta(days=91))
        assert not stale.shortlist
        excluded = rank_products(
            request.model_copy(update={"exclusions": ("Niacinamide",)}), after, rules, now=NOW
        )
        if category == "sunscreen":
            assert not excluded.shortlist
            assert any(
                "personal_exclusion_match" in item.reason_codes
                for item in excluded.eligibility.excluded
            )
