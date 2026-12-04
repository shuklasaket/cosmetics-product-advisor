"""Read-only PRD 05 replay of four fixed public examples, never real shopper requests."""

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from repositories.catalog import CatalogRepository, CatalogStorageError
from schemas.requirements import UserRequirements
from services.ingredient_rules import RULE_MANIFEST_PATH, RuleManifestStore
from services.ranking_scores import RankingInputError, rank_products


def verify_ranking_release(database: Path, *, now: datetime) -> dict[str, Any]:
    catalog = CatalogRepository(database).read()
    outcome = RuleManifestStore().refresh(RULE_MANIFEST_PATH)
    if outcome.rules is None:
        raise ValueError("Reviewed rules unavailable")
    # Published PRD examples only. No API for replaying/storing a private request.
    examples = (
        UserRequirements(category="sunscreen", skin_type="oily", budget_inr=Decimal("800")),
        UserRequirements(category="moisturiser", skin_type="dry", budget_inr=Decimal("600")),
        UserRequirements(
            category="sunscreen",
            skin_type="sensitive",
            budget_inr=Decimal("800"),
            exclusions=("Parfum",),
        ),
        UserRequirements(category="sunscreen", skin_type="oily", budget_inr=Decimal("0")),
    )
    cases = []
    for index, request in enumerate(examples, 1):
        result = rank_products(request, catalog, outcome.rules, now=now)
        replay = rank_products(request, catalog, outcome.rules, now=now)
        if result.audit_artifact().model_dump_json() != replay.audit_artifact().model_dump_json():
            raise ValueError("Replay mismatch")
        if any(
            s.product_id not in {c.product_id for c in result.eligibility.eligible}
            for s in result.shortlist
        ):
            raise ValueError("Eligibility mismatch")
        cases.append(
            {
                "case_id": f"published-example-{index}",
                "shortlist_count": len(result.shortlist),
                "excluded_count": len(result.eligibility.excluded),
                "verification_count": len(result.eligibility.verification_required),
                "reproducible": True,
                "audit": result.audit_artifact().model_dump(mode="json"),
            }
        )
    return {
        "checks_passed": True,
        "release_certified": False,
        "assessed_at": now.isoformat(),
        "product_count": len(catalog.products),
        "cases": cases,
        "limitations": [
            "Policy is proposed and uncalibrated; product/data release approval remains required.",
            "This replay makes no model calls and has no review extraction handoff; R=0.",
            "Current genuine evidence and nonempty shortlist coverage require separate review.",
            "Synthetic edge checks and target-Mac UI checks are recorded separately in the report.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args(argv)
    try:
        report = verify_ranking_release(args.database, now=datetime.now(UTC))
    except (CatalogStorageError, RankingInputError, ValueError, OSError):
        report = {
            "checks_passed": False,
            "release_certified": False,
            "message": "Replay unavailable. Check the existing database and reviewed rules.",
        }
    print(json.dumps(report, sort_keys=True))
    return 0 if report["checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
