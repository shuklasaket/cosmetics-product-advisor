"""Rerun frozen PRD 09 scenarios and cache A/B; installed local model is explicit opt-in."""

import argparse
import json
import platform
from collections.abc import Sequence
from copy import deepcopy
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import httpx
from pydantic import ValidationError

from repositories.catalog import CatalogRepository, CatalogStorageError, migrate
from repositories.model_usage import ModelUsageRepository, UsageStorageError
from repositories.preferences import PreferenceRepository
from repositories.reviews import ReviewRepository
from schemas.catalog import CatalogEnvelope
from schemas.controller import ROLES, IntakeView, RunLimits
from schemas.ingredient_screening import IngredientRuleSet
from schemas.intake import IntakeDraft, IntakeResult, IntakeSession
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.refresh import ApprovedSource
from schemas.requirements import UserRequirements
from schemas.reviews import ReviewSample
from schemas.settings import Settings
from scripts.verify_conversation_release import verify_conversation_release
from scripts.verify_explanation_release import validate_publication, verify_explanation_release
from services.explanations import build_manifest
from services.open_beauty_facts import OpenBeautyFactsClient
from services.preferences import PreferenceMemory
from services.ranking_eligibility import evaluate_eligibility
from services.ranking_scores import rank_products
from services.recommendation_controller import RecommendationController
from services.review_analysis import plan_reviews
from services.review_evaluation import compare_review_cache
from services.run_control import RunContext, RunSignal, RunStopped
from services.usage_reporting import build_run_report

FIXTURE = Path(__file__).resolve().parents[1] / "data/evaluation/usage-v1.json"


def ready(requirements: UserRequirements) -> IntakeView:
    return IntakeView(
        result=IntakeResult(
            session=IntakeSession(
                request_version=1,
                draft=IntakeDraft(**requirements.model_dump(exclude={"country", "currency"})),
            ),
            status="ready",
            requirements=requirements,
        )
    )


def fixture_transport(review: ReviewScoringEvidence) -> httpx.MockTransport:
    findings = {f.review_id: f for c in review.candidates for f in c.findings}

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "qwen3:4b", "digest": "synthetic-v1"}]}
            )
        body = json.loads(request.content)
        if body["format"]["title"] == "ReviewCandidate":
            rows = json.loads(body["messages"][1]["content"])
            output = {"findings": [findings[r["review_id"]].model_dump(mode="json") for r in rows]}
        else:
            manifest = json.loads(body["messages"][1]["content"])
            output = {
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
                "message": {"content": json.dumps(output)},
            },
        )

    return httpx.MockTransport(respond)


def _source_failure() -> dict[str, Any]:
    attempts = 0

    def fail(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectError("Synthetic source outage")

    source = ApprovedSource(
        source_id="open-beauty-facts",
        source_type="dataset",
        endpoints=("https://world.openbeautyfacts.org/api/v3/product/",),
        redirect_origins=(),
        access_conditions="Recorded failure fixture; no network access.",
        reuse_conditions="No remote payload collected.",
        permission_reference="document:synthetic-outage",
        attribution="Synthetic failure fixture",
        checked_on=date(2026, 12, 5),
        enabled=True,
        external_id_namespace="open-beauty-facts-barcode",
    )
    with httpx.Client(transport=httpx.MockTransport(fail)) as client:
        result = OpenBeautyFactsClient(source, http_client=client, sleep=lambda _: None).lookup(
            product_id="synthetic-50ml", external_id="12345678"
        )
    return {
        "attempts": attempts,
        "status": result.refresh.status,
        "passed": attempts == 3 and result.refresh.status == "unavailable",
    }


def verify_usage_release(*, live_model: str | None = None) -> dict[str, Any]:
    data = json.loads(FIXTURE.read_text())
    catalog = CatalogEnvelope.model_validate(data["catalog"])
    rules = IngredientRuleSet.model_validate(data["rules"])
    review = ReviewScoringEvidence.model_validate(data["reviews"])
    assessed = datetime.fromisoformat(data["assessed_at"])
    transport = None if live_model else fixture_transport(review)
    cases: list[dict[str, Any]] = []
    boundaries: list[dict[str, Any]] = []
    source = _source_failure()
    with TemporaryDirectory(prefix="advisor-usage-evaluation-") as scratch:
        folder = Path(scratch)
        for profile in data["profiles"]:
            case = profile["case"]
            value = deepcopy(data["catalog"])
            if case == "missing-ingredients":
                for o in value["observations"]:
                    if (
                        o["product_id"] == "synthetic-50ml"
                        and o["field_name"] == "ingredient_declaration"
                    ):
                        o["value"] = None
            if case == "sponsorship-neutrality":
                for o in value["observations"]:
                    if o["field_name"] == "sponsorship":
                        o["value"] = "yes"
            selected = CatalogEnvelope.model_validate(value)
            path = folder / (case + ".db")
            migrate(path)
            CatalogRepository(path).save(selected)
            ReviewRepository(path).replace(review.sample)
            settings = Settings(database_path=path, ollama_model=live_model or "qwen3:4b")
            request = UserRequirements.model_validate(profile["requirements"])
            runner = RecommendationController(settings, transport=transport, now=lambda: assessed)
            result = runner.run(ready(request), RunSignal(1), rules=rules)
            attempts = ModelUsageRepository(path).read(result.run_id)
            # Evaluate parity using precisely the public analysis validated in this run's cache.
            from repositories.review_cache import ReviewCacheRepository
            from services.review_analysis import OllamaAdapter, ReviewAnalysisService

            eligible = {
                c.product_id
                for c in evaluate_eligibility(request, selected, rules, now=assessed).eligible
            }
            public_sample = ReviewSample.model_validate(
                {
                    **review.sample.model_dump(),
                    "reviews": tuple(r for r in review.sample.reviews if r.product_id in eligible),
                    "source_aggregates": tuple(
                        a for a in review.sample.source_aggregates if a.product_id in eligible
                    ),
                }
            )
            cached = ReviewAnalysisService(
                OllamaAdapter(settings, transport=transport),
                ModelUsageRepository(path),
                cache=ReviewCacheRepository(path),
            ).analyze(public_sample, "synthetic-50ml", allow_fresh=False)
            derived = (
                ReviewScoringEvidence(sample=public_sample, candidates=cached.candidates)
                if eligible
                else None
            )
            expected = rank_products(
                request, selected, rules, now=assessed, review_evidence=derived
            )
            parity = result.ranking == expected
            passed = parity and len(expected.shortlist) == profile["expected_count"]
            if result.ranking is not None and result.explanation is not None:
                manifest = build_manifest(
                    request, selected, rules, expected, now=assessed, review_evidence=derived
                )
                validate_publication(manifest, result.explanation)
            else:
                passed = False
            if case == "sensitive-exclusion":
                passed &= "synthetic-50ml" not in {s.product_id for s in expected.shortlist}
                passed &= any(
                    "personal_exclusion_match" in c.reason_codes
                    for c in expected.eligibility.excluded
                )
            if case == "dry-moisturiser-600":
                passed &= all(s.product_id == "synthetic-moisturiser" for s in expected.shortlist)
                passed &= any(s.suitability > 0 for s in expected.shortlist)
            if case == "very-limited-budget":
                passed &= any(
                    "over_budget" in c.reason_codes for c in expected.eligibility.excluded
                )
            if case == "missing-ingredients":
                passed &= "synthetic-50ml" in {
                    c.product_id for c in expected.eligibility.verification_required
                }
            if case == "sponsorship-neutrality":
                baseline = rank_products(
                    request, catalog, rules, now=assessed, review_evidence=derived
                )
                passed &= [s.numeric_fields() for s in baseline.ranked] == [
                    s.numeric_fields() for s in expected.ranked
                ]
            if case == "source-api-failure":
                passed &= source["passed"]
            report = build_run_report(result.run_id, attempts, result=result)
            passed &= report.totals.model_calls == result.counts.model_calls
            cases.append(
                {
                    "case": case,
                    "passed": bool(passed),
                    "parity": parity,
                    "shortlist_count": len(expected.shortlist),
                    "report": report.model_dump(mode="json"),
                }
            )

        path = folder / "boundaries.db"
        migrate(path)
        CatalogRepository(path).save(catalog)
        ReviewRepository(path).replace(review.sample)
        settings = Settings(database_path=path, ollama_model="qwen3:4b")
        runner = RecommendationController(
            settings, transport=fixture_transport(review), now=lambda: assessed
        )
        request = UserRequirements(
            category="sunscreen", skin_type="oily", budget_inr=Decimal("800")
        )
        for name, limits in (
            ("tool-ceiling", RunLimits(tools=0)),
            ("call-ceiling", RunLimits(model_calls=0)),
            ("output-ceiling", RunLimits(output_tokens=0)),
        ):
            result = runner.run(ready(request), RunSignal(1), rules=rules, limits=limits)
            # A partial result is allowed only after policy validation, never bypassing a gate.
            passed = result.error == "limit" and result.counts.model_calls == 0
            boundaries.append({"case": name, "passed": passed, "status": result.status})
        forged = IntakeView.model_construct(result={"session": "PRIVATE_SENTINEL"})
        result = runner.run(forged, RunSignal(1), rules=rules)
        boundaries.append(
            {
                "case": "invalid-cross-role-artifact",
                "passed": result.error == "invalid_handoff"
                and result.ranking is None
                and result.counts.model_calls == 0,
            }
        )
        ctx = RunContext(RunSignal(1), 1, RunLimits())
        grant = ctx.enter(ROLES[0])
        try:
            ctx.reserve_tool(grant, "save_preferences")
            denied = False
        except RunStopped as exc:
            denied = exc.code == "capability"
        boundaries.append({"case": "unsupported-role-capability", "passed": denied})
        try:
            UserRequirements.model_validate(
                dict(category="sunscreen", skin_type="oily", budget_inr="800", country="US")
            )
            denied = False
        except ValidationError:
            denied = True
        boundaries.append({"case": "unsupported-country", "passed": denied})
        duplicate = review.sample.model_copy(
            update={"reviews": (*review.sample.reviews, review.sample.reviews[0])}
        )
        plan = plan_reviews(duplicate, "synthetic-50ml", settings)
        boundaries.append(
            {"case": "duplicates", "passed": plan.duplicate_count == 1 and plan.unique_count == 2}
        )
        conflict = deepcopy(data["catalog"])
        for r in conflict["resolutions"]:
            if r["product_id"] == "synthetic-50ml" and r["field_name"] == "price_paise":
                original = next(
                    o for o in conflict["observations"] if o["evidence_id"] == r["evidence_ids"][0]
                )
                other = {**original, "evidence_id": "conflicting-price", "value": 1}
                conflict["observations"].append(other)
                r["status"] = "unresolved"
                r["evidence_ids"].append("conflicting-price")
        ranked = rank_products(
            request, CatalogEnvelope.model_validate(conflict), rules, now=assessed
        )
        boundaries.append(
            {
                "case": "conflicting-facts",
                "passed": "synthetic-50ml" not in {s.product_id for s in ranked.ranked},
            }
        )
        memory = PreferenceMemory(PreferenceRepository(path))
        values = dict(
            preferred_currency="INR",
            preferred_purchase_country="India",
            preferred_product_finish="matte",
        )
        memory.set_enabled(True)
        memory.review_preferences(values)
        saved = memory.save_preferences(values, action=memory.record_user_save())
        reopened = PreferenceMemory(PreferenceRepository(path))
        boundaries.append(
            {
                "case": "memory-reuse",
                "passed": saved.status == "saved"
                and reopened.get_preferences().preferences == saved.preferences,
            }
        )
        memory.delete_preferences()
        boundaries.append(
            {"case": "memory-delete", "passed": reopened.get_preferences().status == "absent"}
        )
        explanations = verify_explanation_release()
        boundaries.append(
            {
                "case": "invalid-citations-and-prompt-injection",
                "passed": explanations["checks_passed"] and explanations["adversarial_cases"] == 9,
            }
        )
        conversation = verify_conversation_release()
        boundaries.append(
            {
                "case": "missing-required-input-and-cancellation",
                "passed": conversation["checks_passed"]
                and conversation["followups"][0]["status"] == "awaiting_input",
            }
        )
        ab_path = folder / "ab.db"
        migrate(ab_path)
        ab = compare_review_cache(
            review.sample,
            "synthetic-50ml",
            Settings(database_path=ab_path, ollama_model=live_model or "qwen3:4b"),
            transport=transport,
            expected_candidates=review.candidates,
        )
        # Every phase was semantically validated against the same fixed IDs; confirm
        # the scoring handoff uses exactly the same public extraction after reuse.
        adapter = OllamaAdapter(
            Settings(database_path=ab_path, ollama_model=live_model or "qwen3:4b"),
            transport=transport,
        )
        reused = ReviewAnalysisService(
            adapter, ModelUsageRepository(ab_path), cache=ReviewCacheRepository(ab_path)
        ).analyze(review.sample, "synthetic-50ml", allow_fresh=False)
        before = rank_products(request, catalog, rules, now=assessed, review_evidence=review)
        after = rank_products(
            request,
            catalog,
            rules,
            now=assessed,
            review_evidence=ReviewScoringEvidence(
                sample=review.sample, candidates=reused.candidates
            ),
        )
        ab["eligibility_and_scores_preserved"] = [s.numeric_fields() for s in before.ranked] == [
            s.numeric_fields() for s in after.ranked
        ]
        ab["checks_passed"] &= ab["eligibility_and_scores_preserved"]
    return {
        "checks_passed": all(c["passed"] for c in cases + boundaries) and ab["checks_passed"],
        "release_certified": False,
        "evidence_type": "synthetic",
        "profile_type": "separately labeled synthetic",
        "fixture_version": data["fixture_version"],
        "fixture_sha256": sha256(FIXTURE.read_bytes()).hexdigest(),
        "executed_at": datetime.now(UTC).isoformat(),
        "assessed_at": assessed.isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "live_model": bool(live_model),
        "source_mode": "recorded synthetic failure; valid local frozen evidence fallback",
        "cases": cases,
        "boundaries": boundaries,
        "source_failure": source,
        "ab": ab,
        "limitations": [
            "Fictional public test evidence; not genuine consumer, regulatory "
            "or clinical certification.",
            "Prior genuine-data/policy release gates are not certified by synthetic replay.",
            "Fixed assessment time checks frozen freshness, never renews current evidence dates.",
            "Profiles enter as validated intake artifacts; separate conversation verifier "
            "exercises natural-language intake.",
            "Offline response token counts are synthetic; --live-model measures "
            "installed local inference.",
            "No raw prompts, consumer constraints, role payloads or model outputs exported.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live-model", help="Explicit opt-in to an already installed loopback Ollama tag"
    )
    args = parser.parse_args(argv)
    try:
        report = verify_usage_release(live_model=args.live_model)
    except (OSError, ValueError, KeyError, CatalogStorageError, UsageStorageError, httpx.HTTPError):
        report = {
            "checks_passed": False,
            "release_certified": False,
            "message": "Evaluation unavailable. Check frozen fixtures and local model health; "
            "no private diagnostics exported.",
        }
    print(json.dumps(report, sort_keys=True, default=str))
    return 0 if report["checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
