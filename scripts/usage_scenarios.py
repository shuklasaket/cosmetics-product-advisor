"""Frozen intake, model and source-failure boundaries for usage evaluation."""

import json
from datetime import date
from typing import Any

import httpx

from schemas.controller import IntakeView
from schemas.intake import IntakeDraft, IntakeResult, IntakeSession
from schemas.ranking_scores import ReviewScoringEvidence
from schemas.refresh import ApprovedSource
from schemas.requirements import UserRequirements
from services.open_beauty_facts import OpenBeautyFactsClient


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
