"""Fixed Review Evidence candidate protocol and payload-free attempt contracts."""

from typing import Annotated, Literal

from pydantic import Field

from schemas.common import Contract, Identifier, SkinType

Count = Annotated[int, Field(strict=True, ge=0)]
Aspect = Annotated[str, Field(strict=True, min_length=1, max_length=160)]


class ReviewFinding(Contract):
    """Untrusted candidate for one review; semantic support is validated by the next stage."""

    review_id: Identifier
    sentiment: Literal["positive", "negative", "mixed", "neutral", "unknown"]
    positive_aspects: Annotated[tuple[Aspect, ...], Field(max_length=5)]
    negative_aspects: Annotated[tuple[Aspect, ...], Field(max_length=5)]
    explicit_skin_types: tuple[SkinType, ...]


class ReviewCandidate(Contract):
    findings: Annotated[tuple[ReviewFinding, ...], Field(max_length=20)]


class ModelAttempt(Contract):
    """Allowlist only: never persist prompts, responses, errors, or review text."""

    attempt_id: Identifier
    run_id: Identifier
    product_id: Identifier
    sample_id: Identifier
    batch_index: Count
    model: Annotated[str, Field(min_length=1, max_length=128)]
    model_digest: str | None = None
    role: Literal["review-evidence"] = "review-evidence"
    protocol_version: Literal["review-evidence-v1"] = "review-evidence-v1"
    prompt_version: Literal[
        "review-extraction-v1",
        "review-extraction-v2",
        "review-extraction-v3",
        "review-extraction-v4",
    ] = "review-extraction-v4"
    schema_version: Literal["review-candidate-v1"] = "review-candidate-v1"
    started_at: str
    duration_ms: Count
    outcome: Literal[
        "started", "candidate", "invalid_output", "timeout", "unavailable", "cancelled", "deadline"
    ]
    dispatch_status: Literal["reserved", "dispatched", "not_dispatched"] = "reserved"
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    token_provenance: Literal["measured", "partial", "unknown"] = "unknown"
    local_api_cost_usd: Literal["0"] = "0"
    device_cost: Literal["unmeasured"] = "unmeasured"
