"""Compare the local ranking policy with price order on four frozen public profiles."""

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from schemas.catalog import CatalogEnvelope
from schemas.requirements import Preferences, UserRequirements
from services.ingredient_rules import RULE_MANIFEST_PATH, RuleManifestStore
from services.ranking_scores import rank_products

SEED = Path(__file__).resolve().parents[1] / "data/seed/catalog-v1.json"
ASSESSED_AT = datetime(2026, 11, 26, 6, tzinfo=UTC)

LIGHT_FLUID = "minimalist-light-fluid-spf50-50ml"
MATTE = "la-shield-fisico-matte-spf50-50g"
OIL_CONTROL = "cerave-oil-control-gel-cream-52ml"
DRY_LOTION = "cerave-moisturising-lotion-236ml"
DRY_CREAM = "bioderma-atoderm-cream-ultra-200ml"


@dataclass(frozen=True)
class Case:
    name: str
    request: UserRequirements
    judgments: dict[str, int]


# Grades compare declared product positioning at fixed prices. The report
# documents every judgment and the frozen evidence before interpreting scores.
CASES = (
    Case(
        "matte-sunscreen",
        UserRequirements(
            category="sunscreen",
            skin_type="oily",
            budget_inr=Decimal(800),
            preferences=Preferences(finish="matte"),
        ),
        {LIGHT_FLUID: 1, MATTE: 2},
    ),
    Case(
        "fluid-sunscreen",
        UserRequirements(
            category="sunscreen",
            skin_type="normal",
            budget_inr=Decimal(800),
            preferences=Preferences(texture="fluid"),
        ),
        {LIGHT_FLUID: 2, MATTE: 1},
    ),
    Case(
        "oil-control-moisturiser",
        UserRequirements(
            category="moisturiser",
            skin_type="oily",
            budget_inr=Decimal(1500),
            preferences=Preferences(texture="gel-cream"),
        ),
        {DRY_CREAM: 1, OIL_CONTROL: 2, DRY_LOTION: 1},
    ),
    Case(
        "dry-skin-moisturiser",
        UserRequirements(category="moisturiser", skin_type="dry", budget_inr=Decimal(1500)),
        {DRY_CREAM: 2, OIL_CONTROL: 1, DRY_LOTION: 2},
    ),
)


def ndcg_at_three(order: list[str], judgments: dict[str, int]) -> float:
    def gain(grades: list[int]) -> float:
        return math.fsum(
            (2**grade - 1) / math.log2(position + 2) for position, grade in enumerate(grades)
        )

    observed = gain([judgments[product_id] for product_id in order[:3]])
    ideal = gain(sorted(judgments.values(), reverse=True)[:3])
    return observed / ideal


def main() -> None:
    catalog = CatalogEnvelope.model_validate_json(SEED.read_bytes())
    rules = RuleManifestStore().refresh(RULE_MANIFEST_PATH).rules
    if rules is None:
        raise ValueError("Reviewed rule manifest unavailable")
    reports = []
    for case in CASES:
        ranked = rank_products(case.request, catalog, rules, now=ASSESSED_AT)
        eligible_ids = {candidate.product_id for candidate in ranked.eligibility.eligible}
        if eligible_ids != case.judgments.keys():
            raise ValueError(f"Judgment coverage differs from eligible set for {case.name}")
        if ranked != rank_products(case.request, catalog, rules, now=ASSESSED_AT):
            raise ValueError(f"Unstable replay for {case.name}")
        if len(eligible_ids) > 3:
            raise ValueError(f"Candidate pool exceeds comparison scope for {case.name}")
        prices: dict[str, int] = {}
        for product_id in eligible_ids:
            value = catalog.resolved_value(product_id, "price_paise")
            if type(value) is not int:
                raise ValueError(f"Missing verified price for {case.name}")
            prices[product_id] = value
        price_order = sorted(prices, key=lambda product_id: (prices[product_id], product_id))
        policy_order = [score.product_id for score in ranked.shortlist]
        reports.append(
            {
                "case": case.name,
                "policy_order": policy_order,
                "price_order": price_order,
                "policy_ndcg_at_3": round(ndcg_at_three(policy_order, case.judgments), 6),
                "price_ndcg_at_3": round(ndcg_at_three(price_order, case.judgments), 6),
                "policy_first_choice_matches": case.judgments[policy_order[0]] == 2,
                "price_first_choice_matches": case.judgments[price_order[0]] == 2,
            }
        )
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
