"""Redacted generation events; request-specific manifests/results are never stored."""

from typing import Annotated, Literal

from pydantic import Field

from schemas.common import Contract, Identifier
from schemas.explanations import ExplanationResult
from schemas.review_analysis import Count

GenerationStatus = Literal[
    "empty",
    "validated",
    "unconfigured",
    "input_limit",
    "budget",
    "invalid_output",
    "timeout",
    "unavailable",
    "cancelled",
    "deadline",
    "accounting_unavailable",
]


class ExplanationAttempt(Contract):
    attempt_id: Identifier
    run_id: Identifier
    model: Annotated[str, Field(min_length=1, max_length=128)]
    model_digest: str | None = None
    role: Literal["explanation-and-citation"] = "explanation-and-citation"
    protocol_version: Literal["explanation-claims-v1"] = "explanation-claims-v1"
    prompt_version: Literal[
        "explanation-selection-v1", "explanation-selection-v2", "explanation-selection-v3"
    ] = "explanation-selection-v3"
    schema_version: Literal["explanation-candidate-v1", "explanation-candidate-v2"] = (
        "explanation-candidate-v2"
    )
    started_at: str
    duration_ms: Count
    repair: bool = False
    outcome: Literal[
        "started", "validated", "invalid_output", "timeout", "unavailable", "cancelled", "deadline"
    ]
    dispatch_status: Literal["reserved", "dispatched", "not_dispatched"] = "reserved"
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    token_provenance: Literal["measured", "partial", "unknown"] = "unknown"
    local_api_cost_usd: Literal["0"] = "0"
    device_cost: Literal["unmeasured"] = "unmeasured"


class ExplanationRun(Contract):
    run_id: Identifier
    status: GenerationStatus
    attempts: tuple[ExplanationAttempt, ...]
    result: ExplanationResult = Field(repr=False)
