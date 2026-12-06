"""Explicit export allowlist. Never serialize a consumer request or role artifact."""

from typing import Literal

from schemas.common import Contract, Identifier
from schemas.controller import ControllerEvent, Counts, Role
from schemas.review_analysis import Count


class UsageTotals(Contract):
    model_calls: Count
    pending_attempts: Count
    denied_attempts: Count
    input_tokens: Count | None
    output_tokens: Count | None
    known_input_tokens: Count
    known_output_tokens: Count
    complete: bool
    duration_ms: Count
    local_api_cost_usd: Literal["0"] = "0"
    device_cost: Literal["unmeasured"] = "unmeasured"


class AttemptSummary(Contract):
    attempt_id: Identifier
    role: Role
    activity: Literal["intake", "review-extraction", "explanation"]
    model: str
    model_digest: str | None
    protocol_version: str
    prompt_version: str
    schema_version: str
    started_at: str
    duration_ms: Count
    outcome: str
    dispatch_status: Literal["reserved", "dispatched", "not_dispatched"]
    input_tokens: Count | None
    output_tokens: Count | None
    token_provenance: Literal["measured", "partial", "unknown"]


class UsageGroup(Contract):
    role: Role
    activity: str
    model: str | None
    cache_status: Literal["model-attempt", "validated-cache"] = "model-attempt"
    cached_products: Count | None = None
    totals: UsageTotals


class RunReport(Contract):
    report_version: Literal["redacted-run-v1"] = "redacted-run-v1"
    run_id: Identifier
    terminal_outcome: str = "unknown"
    selected_product_ids: tuple[Identifier, ...] | None = None
    catalog_version: str | None = None
    review_version: str | None = None
    rule_version: str | None = None
    policy_version: str | None = None
    constraint_outcome: Literal["validated-before-publication", "no-publication", "unknown"]
    counts: Counts | None = None
    cached_products: Count | None = None
    cached_batches: Count | None = None
    totals: UsageTotals
    groups: tuple[UsageGroup, ...]
    attempts: tuple[AttemptSummary, ...]
    transitions: tuple[ControllerEvent, ...]
    limitations: tuple[str, ...]
