"""Private, immutable intake handoffs; only IntakeAttempt is a durable record."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from schemas.common import Category, Contract, Identifier, SkinType
from schemas.requirements import Preferences, ReviewFilter, UserRequirements
from schemas.review_analysis import Count

Quote = Annotated[str, Field(strict=True, min_length=1, max_length=200)]


class IntakeCandidate(Contract):
    """Untrusted exact quotes from the current turn, never inferred field values."""

    category: Quote | None = Field(default=None, repr=False)
    skin_type: Quote | None = Field(default=None, repr=False)
    budget_inr: Quote | None = Field(default=None, repr=False)
    country: Quote | None = Field(default=None, repr=False)
    currency: Quote | None = Field(default=None, repr=False)
    exclusions: Annotated[tuple[Quote, ...], Field(max_length=20)] | None = Field(
        default=None, repr=False
    )
    ambiguous_exclusions: Quote | None = Field(default=None, repr=False)
    clear_exclusions: Quote | None = Field(default=None, repr=False)
    replace_exclusions: Quote | None = Field(default=None, repr=False)
    texture: Quote | None = Field(default=None, repr=False)
    finish: Quote | None = Field(default=None, repr=False)


class IntakeDraft(Contract):
    category: Category | None = Field(default=None, repr=False)
    skin_type: SkinType | None = Field(default=None, repr=False)
    budget_inr: Decimal | None = Field(default=None, repr=False)
    exclusions: tuple[Quote, ...] = Field(default=(), repr=False, max_length=20)
    preferences: Preferences | None = Field(default=None, repr=False)
    review_filter: ReviewFilter | None = Field(default=None, repr=False)
    ambiguous_exclusions: bool = False

    @field_validator("budget_inr", mode="before")
    @classmethod
    def validate_budget(cls, value: object) -> Decimal | None:
        return None if value is None else UserRequirements.validate_budget(value)


class IntakeSession(Contract):
    request_version: Count = 0
    draft: IntakeDraft = Field(default_factory=IntakeDraft, repr=False)


IntakeStatus = Literal[
    "ready",
    "awaiting_input",
    "invalid_output",
    "unconfigured",
    "input_limit",
    "budget",
    "timeout",
    "unavailable",
    "cancelled",
    "deadline",
    "accounting_unavailable",
]
Question = Literal["category", "skin_type", "budget_inr", "exclusions"]


class IntakeResult(Contract):
    session: IntakeSession = Field(repr=False)
    status: IntakeStatus
    requirements: UserRequirements | None = Field(default=None, repr=False)
    questions: tuple[Question, ...] = ()
    country: Literal["India"] = "India"
    currency: Literal["INR"] = "INR"

    @model_validator(mode="after")
    def validate_publication(self) -> "IntakeResult":
        missing: list[Question] = []
        for field in ("category", "skin_type", "budget_inr"):
            if getattr(self.session.draft, field) is None:
                missing.append(field)
        if self.session.draft.ambiguous_exclusions:
            missing.append("exclusions")
        if self.status == "ready":
            if missing or self.questions or self.requirements is None:
                raise ValueError("Ready intake requires complete, unambiguous requirements.")
            expected = UserRequirements.model_validate(
                self.session.draft.model_dump(exclude={"ambiguous_exclusions"})
            )
            if self.requirements != expected:
                raise ValueError("Requirements must match the current session draft.")
        elif self.requirements is not None:
            raise ValueError("Only ready intake can publish requirements.")
        if self.status == "awaiting_input":
            if not missing or self.questions != tuple(missing):
                raise ValueError("Clarification must match missing required fields or exclusions.")
        elif self.questions:
            raise ValueError("Only awaiting intake can ask clarification questions.")
        return self


class IntakeAttempt(Contract):
    """Allowlisted usage only; contains no turn, field, or candidate values."""

    attempt_id: Identifier
    run_id: Identifier
    model: Annotated[str, Field(min_length=1, max_length=128)]
    role: Literal["intake-and-clarification"] = "intake-and-clarification"
    protocol_version: Literal["intake-quotes-v1"] = "intake-quotes-v1"
    prompt_version: Literal["intake-extraction-v1", "intake-extraction-v2"] = "intake-extraction-v2"
    schema_version: Literal["intake-candidate-v1"] = "intake-candidate-v1"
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


class IntakeRun(Contract):
    run_id: Identifier
    result: IntakeResult = Field(repr=False)
    attempts: tuple[IntakeAttempt, ...] = ()
