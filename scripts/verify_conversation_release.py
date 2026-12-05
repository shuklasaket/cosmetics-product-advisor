"""Frozen synthetic graph replay; explicit installed-model opt-in, redacted report only."""

import argparse
import json
import platform
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any

import httpx

from repositories.catalog import CatalogRepository, CatalogStorageError, migrate
from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository
from schemas.catalog import CatalogEnvelope
from schemas.controller import IntakeView, RunLimits
from schemas.ingredient_screening import IngredientRuleSet
from schemas.intake import IntakeSession
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.review_analysis import ReviewCandidate
from schemas.settings import Settings
from services.ingredient_rules import RULE_MANIFEST_PATH, RuleManifestStore
from services.ranking_scores import rank_products
from services.recommendation_controller import RecommendationController
from services.review_analysis import OllamaAdapter, ReviewAnalysisService
from services.run_control import RunSignal

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data/evaluation/conversation-v1.json"
EVIDENCE = ROOT / "data/evaluation/explanations-v1.json"


def verify_conversation_release(
    *, live_model: str | None = None, database: Path | None = None
) -> dict[str, Any]:
    fixture = json.loads(FIXTURE.read_text())
    evidence = json.loads(EVIDENCE.read_text())
    catalog = CatalogEnvelope.model_validate(evidence["catalog"])
    rules = IngredientRuleSet.model_validate(evidence["rules"])
    review = ReviewScoringEvidence.model_validate(evidence["reviews"])
    assessed = datetime.fromisoformat(evidence["assessed_at"])
    all_cases = fixture["scenarios"] + fixture["followups"]
    quotes = {c["turn"]: c["quotes"] for c in all_cases}
    findings = {f.review_id: f for c in review.candidates for f in c.findings}
    active: RunSignal | None = None
    mode = "normal"

    def response(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "qwen3:4b", "digest": "synthetic-v1"}]}
            )
        body = json.loads(request.content)
        title = body["format"]["title"]
        if mode == "cancel-" + title and active is not None:
            active.cancel()
        if mode in {"invalid", "tool-denial"}:
            data: dict[str, Any] = {"tools": ["shell"]} if mode == "tool-denial" else {"bad": True}
        elif title == "IntakeCandidate":
            data = quotes[body["messages"][1]["content"]]
        elif title == "ReviewCandidate":
            records = json.loads(body["messages"][1]["content"])
            data = {"findings": [findings[r["review_id"]].model_dump(mode="json") for r in records]}
        else:
            manifest = json.loads(body["messages"][1]["content"])
            data = {
                "products": [
                    {"product_id": p["facts"]["product_id"], "claims": p["options"]}
                    for p in manifest["products"]
                ]
            }
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "stop",
                "model": "qwen3:4b",
                "prompt_eval_count": 100,
                "eval_count": 30,
                "message": {"content": json.dumps(data)},
            },
        )

    with TemporaryDirectory(prefix="advisor-conversation-") as scratch:
        path = Path(scratch) / "synthetic.db"
        migrate(path)
        CatalogRepository(path).save(catalog)
        ReviewRepository(path).replace(review.sample)
        settings = Settings(database_path=path, ollama_model=live_model or "qwen3:4b")
        transport = None if live_model else httpx.MockTransport(response)
        adapter = OllamaAdapter(settings, transport=transport)
        digest = adapter.model_digest()
        runner = RecommendationController(settings, transport=transport, now=lambda: assessed)
        records: list[dict[str, Any]] = []
        paired = []

        for case in fixture["scenarios"]:
            active = RunSignal(1)
            start = monotonic()
            result = runner.run(IntakeView(text=case["turn"]), active, rules=rules)
            candidates: list[ReviewCandidate] = []
            if result.intake and result.intake.requirements:
                # Read precisely the validated public cache using the same identity contract.
                # Fresh dispatch is forbidden here; this paired path has no inference budget.
                for pid in sorted({r.product_id for r in review.sample.reviews}):
                    cached = ReviewAnalysisService(
                        adapter, ModelUsageRepository(path), cache=ReviewCacheRepository(path)
                    ).analyze(review.sample, pid, allow_fresh=False)
                    candidates.extend(cached.candidates)
                expected = rank_products(
                    result.intake.requirements,
                    catalog,
                    rules,
                    now=assessed,
                    review_evidence=ReviewScoringEvidence(
                        sample=review.sample, candidates=tuple(candidates)
                    ),
                )
                parity = result.ranking == expected
            else:
                parity = False
            paired.append(parity)
            attempts = ModelUsageRepository(path).read(result.run_id)
            records.append(
                {
                    "case": case["case"],
                    "status": result.status,
                    "passed": parity
                    and result.status in {"completed", "partial"}
                    and bool(result.ranking and result.ranking.shortlist),
                    "duration_ms": int((monotonic() - start) * 1000),
                    "parity": parity,
                    "counts": result.counts.model_dump(),
                    "coverage": result.coverage.model_dump(),
                    "trace": [e.model_dump(mode="json") for e in result.events],
                    "attempts": [a.model_dump(mode="json") for a in attempts],
                }
            )

        followups = []
        session = IntakeSession()
        for case in fixture["followups"]:
            active = RunSignal(session.request_version + 1)
            result = runner.run(IntakeView(text=case["turn"], session=session), active, rules=rules)
            if result.intake:
                session = result.intake.session
            expected_status = case["status"]
            passed = result.status == expected_status or (
                expected_status == "partial" and result.status == "completed"
            )
            if case["case"] == "clarify" or case["case"] == "cheaper":
                passed &= bool(result.intake and result.intake.questions == ("budget_inr",))
            if case["case"] == "lower_maximum":
                passed &= bool(
                    result.intake
                    and result.intake.requirements
                    and result.intake.requirements.budget_paise == 60025
                    and result.intake.requirements.category == "sunscreen"
                    and result.intake.requirements.skin_type == "oily"
                )
            if case["case"] == "ambiguous":
                passed &= bool(result.intake and result.intake.questions == ("exclusions",))
            if case["case"] == "clarified_exclusion":
                passed &= bool(
                    result.intake
                    and result.intake.requirements
                    and result.intake.requirements.exclusions == ("fragrance",)
                )
            followups.append(
                {
                    "case": case["case"],
                    "status": result.status,
                    "passed": passed,
                    "counts": result.counts.model_dump(),
                }
            )

        boundaries = []
        if not live_model:
            for mode in (
                "invalid",
                "tool-denial",
                "cancel-IntakeCandidate",
                "cancel-ReviewCandidate",
                "cancel-ExplanationCandidate",
                "limit",
                "missing-reviews",
                "source-unavailable",
            ):
                # Fresh temporary cache for each cancellation boundary.
                boundary_path = Path(scratch) / (mode + ".db")
                migrate(boundary_path)
                if mode != "source-unavailable":
                    CatalogRepository(boundary_path).save(catalog)
                if mode not in {"missing-reviews", "source-unavailable"}:
                    ReviewRepository(boundary_path).replace(review.sample)
                if mode == "source-unavailable":
                    boundary_path.unlink()  # Neither source nor a usable local store is available.
                active = RunSignal(1)
                boundary_runner = RecommendationController(
                    settings.model_copy(update={"database_path": boundary_path}),
                    transport=transport,
                    now=lambda: assessed,
                )
                result = boundary_runner.run(
                    IntakeView(text=fixture["scenarios"][0]["turn"]),
                    active,
                    rules=rules,
                    limits=RunLimits(tools=0) if mode == "limit" else None,
                )
                passed = (
                    result.status == "cancelled" and active.result is None
                    if mode.startswith("cancel-")
                    else result.status == "partial" and result.coverage.analyzed == 0
                    if mode == "missing-reviews"
                    else result.status == "failed" and result.ranking is None
                )
                boundaries.append(
                    {
                        "case": mode,
                        "passed": passed,
                        "status": result.status,
                        "error": result.error,
                        "counts": result.counts.model_dump(),
                    }
                )

        genuine = None
        if database is not None:
            current_catalog = CatalogRepository(database).read()
            current_rules = RuleManifestStore().refresh(RULE_MANIFEST_PATH).rules
            if current_rules is None:
                raise ValueError("Reviewed rules unavailable.")
            from schemas.requirements import UserRequirements

            now = datetime.now(UTC)
            ranked = rank_products(
                UserRequirements(category="sunscreen", skin_type="oily", budget_inr=Decimal("800")),
                current_catalog,
                current_rules,
                now=now,
            )
            genuine = {
                "assessed_at": now.isoformat(),
                "catalog_count": len(current_catalog.products),
                "shortlist_count": len(ranked.shortlist),
                "excluded": len(ranked.eligibility.excluded),
                "verification_required": len(ranked.eligibility.verification_required),
                "catalog_version": ranked.catalog_version,
            }
        return {
            "checks_passed": all(r["passed"] for r in records + followups + boundaries),
            "release_certified": False,
            "evidence_type": "synthetic",
            "fixture_version": fixture["fixture_version"],
            "fixture_sha256": sha256(FIXTURE.read_bytes()).hexdigest(),
            "evidence_sha256": sha256(EVIDENCE.read_bytes()).hexdigest(),
            "assessed_at": assessed.isoformat(),
            "cases": records,
            "paired_parity": all(paired),
            "followups": followups,
            "boundaries": boundaries,
            "model": {
                "tag": settings.ollama_model,
                "digest": digest,
                "live": bool(live_model),
                "platform": platform.platform(),
                "temperature": 0,
                "contexts": [
                    settings.intake_context_tokens,
                    settings.review_context_tokens,
                    settings.explanation_context_tokens,
                ],
                "output_caps": [600, 1000, 1500],
                "timeouts_seconds": [45, 45, 60],
                "cache": "isolated public cache, cold first then warm; model not forcibly unloaded",
            },
            "genuine_catalog": genuine,
            "limitations": [
                "Synthetic evidence is not genuine consumer evidence.",
                "Prior data/permission/policy release gates remain with their existing parents.",
                "No raw prompts, requirements, model outputs or role payloads exported.",
                "UI, hostile source/minimum handoff and shared limit matrices "
                "are verified separately in AppTest/controller tests.",
            ],
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-model", help="Explicit opt-in to an installed loopback model")
    parser.add_argument(
        "--database", type=Path, help="Read genuine public catalog with fixed synthetic inputs"
    )
    args = parser.parse_args(argv)
    try:
        report = verify_conversation_release(live_model=args.live_model, database=args.database)
    except (OSError, ValueError, KeyError, CatalogStorageError, httpx.HTTPError):
        report = {
            "checks_passed": False,
            "release_certified": False,
            "message": "Verification unavailable. Check fixtures, migrated catalog "
            "and installed local model.",
        }
    print(json.dumps(report, sort_keys=True))
    return 0 if report["checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
