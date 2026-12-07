"""Versioned minimum-necessary role artifacts. Private payloads stay in memory."""

from typing import Annotated, Literal

from pydantic import Field, SerializeAsAny, model_validator

from schemas.catalog import CatalogEnvelope
from schemas.common import Contract, Identifier
from schemas.explanations import ExplanationManifest, ExplanationResult
from schemas.ingredient_screening import IngredientRuleSet
from schemas.intake import IntakeResult, IntakeSession
from schemas.ranking import WithheldProduct
from schemas.ranking_scores import RankingResult, ReviewScoringEvidence
from schemas.requirements import UserRequirements
from schemas.review_analysis import Count
from schemas.reviews import ReviewSample
from schemas.search import CatalogFilters

Role = Literal[
    "intake-and-clarification",
    "catalog-evidence",
    "review-evidence",
    "policy-and-ranking",
    "explanation-and-citation",
]
ROLES: tuple[Role, ...] = (
    "intake-and-clarification",
    "catalog-evidence",
    "review-evidence",
    "policy-and-ranking",
    "explanation-and-citation",
)
ErrorCode = Literal[
    "cancelled",
    "superseded",
    "deadline",
    "limit",
    "capability",
    "invalid_handoff",
    "unavailable",
    "accounting_unavailable",
]


class RoleLimit(Contract):
    role: Role
    tools: Annotated[int, Field(strict=True, ge=0, le=30)] = 30
    models: Annotated[int, Field(strict=True, ge=0, le=20)] = 20
    output_tokens: Annotated[int, Field(strict=True, ge=0, le=37000)] = 37000
    seconds: Annotated[int, Field(strict=True, ge=1, le=300)] = 300


class RunLimits(Contract):
    tools: Annotated[int, Field(strict=True, ge=0, le=30)] = 30
    model_calls: Annotated[int, Field(strict=True, ge=0, le=20)] = 20
    output_tokens: Annotated[int, Field(strict=True, ge=0, le=37000)] = 37000
    seconds: Annotated[int, Field(strict=True, ge=1, le=300)] = 300
    fresh_products: Annotated[int, Field(strict=True, ge=0, le=5)] = 5
    review_calls_per_product: Annotated[int, Field(strict=True, ge=0, le=6)] = 6
    roles: tuple[RoleLimit, ...] = ()

    @model_validator(mode="after")
    def unique_roles(self) -> "RunLimits":
        if len({r.role for r in self.roles}) != len(self.roles):
            raise ValueError("Repeated role limit.")
        return self


class Counts(Contract):
    tool_calls: Count = 0
    model_calls: Count = 0
    output_tokens: Count = 0  # reserved allowance, never fabricated measured usage
    fresh_products: Count = 0


class RoleInvocation[T: Contract](Contract):
    role: Role
    protocol_version: Literal["five-role-v1"] = "five-role-v1"
    capability_token: Identifier = Field(repr=False)
    request_version: Count
    remaining_tools: Count
    remaining_models: Count
    remaining_output_tokens: Count
    remaining_seconds: Annotated[float, Field(ge=0, le=300, allow_inf_nan=False)]
    payload: SerializeAsAny[T] = Field(repr=False)

    @model_validator(mode="after")
    def role_view(self) -> "RoleInvocation[T]":
        expected = (IntakeView, CatalogView, ReviewView, PolicyView, ExplanationView)[
            ROLES.index(self.role)
        ]
        if not isinstance(self.payload, expected):
            raise ValueError("Role input does not match its fixed protocol.")
        return self


class ToolResult[T: Contract](Contract):
    status: Literal["validated", "partial", "empty", "unavailable"]
    payload: T | None = Field(default=None, repr=False)
    evidence_ids: tuple[Identifier, ...] = ()
    provenance: Literal["local", "cache", "live", "mixed", "none"] = "none"
    error: ErrorCode | None = None

    @model_validator(mode="after")
    def truthful_status(self) -> "ToolResult[T]":
        if self.status in {"validated", "partial"} and self.payload is None:
            raise ValueError("Validated/partial artifacts require a payload.")
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("Evidence identities must be unique.")
        return self


class RoleResult[T: Contract](ToolResult[T]):
    role: Role
    protocol_version: Literal["five-role-v1"] = "five-role-v1"

    @model_validator(mode="after")
    def role_payload(self) -> "RoleResult[T]":
        expected = (
            IntakeResult,
            CatalogEnvelope,
            ReviewScoringEvidence,
            RankingResult,
            ExplanationResult,
        )[ROLES.index(self.role)]
        if self.payload is not None and not isinstance(self.payload, expected):
            raise ValueError("Role output does not match its fixed protocol.")
        return self


class IntakeView(Contract):
    result: IntakeResult | None = Field(default=None, repr=False)
    text: Annotated[str, Field(max_length=2048)] | None = Field(default=None, repr=False)
    session: IntakeSession = Field(default_factory=IntakeSession, repr=False)

    @model_validator(mode="after")
    def one_input(self) -> "IntakeView":
        if (self.result is None) == (self.text is None):
            raise ValueError("Supply one validated intake result or one new turn.")
        return self

    @property
    def request_version(self) -> int:
        return (
            self.result.session.request_version if self.result else self.session.request_version + 1
        )


class CatalogView(Contract):
    filters: CatalogFilters = Field(repr=False)


class ReviewView(Contract):
    sample: ReviewSample | None = Field(repr=False)
    eligible_ids: tuple[Identifier, ...]


class PolicyView(Contract):
    requirements: UserRequirements = Field(repr=False)
    catalog: CatalogEnvelope = Field(repr=False)
    rules: IngredientRuleSet = Field(repr=False)
    review: ReviewScoringEvidence | None = Field(default=None, repr=False)


class ExplanationView(Contract):
    manifest: ExplanationManifest = Field(repr=False)


class Coverage(Contract):
    eligible: Count = 0
    analyzed: Count = 0
    unanalyzed: Count = 0
    cached_products: Count = 0
    fresh_products: Count = 0
    fresh_limit: Annotated[int, Field(strict=True, ge=0, le=5)] = 5
    analyzed_reviews: Count = 0
    unprocessed_reviews: Count = 0

    @model_validator(mode="after")
    def reconcile(self) -> "Coverage":
        if self.analyzed + self.unanalyzed != self.eligible:
            raise ValueError("Coverage must account for every eligible candidate.")
        return self


class ControllerEvent(Contract):
    event_id: Identifier
    run_id: Identifier
    role: Role
    protocol_version: Literal["five-role-v1"] = "five-role-v1"
    stage: Literal["started", "validated", "partial", "empty", "unavailable", "stopped"]
    capability: Literal["intake", "catalog", "review", "rank", "explain"]
    elapsed_ms: Count
    counts: Counts
    error: ErrorCode | None = None


class ControllerResult(Contract):
    run_id: Identifier
    request_version: Count
    status: Literal["completed", "partial", "empty", "awaiting_input", "failed", "cancelled"]
    error: ErrorCode | None = None
    intake: IntakeResult | None = Field(default=None, repr=False)
    ranking: RankingResult | None = Field(default=None, repr=False)
    explanation: ExplanationResult | None = Field(default=None, repr=False)
    withheld_products: tuple[WithheldProduct, ...] = Field(default=(), max_length=5, repr=False)
    verification_products: tuple[WithheldProduct, ...] = Field(default=(), max_length=5, repr=False)
    coverage: Coverage = Field(default_factory=Coverage)
    counts: Counts = Field(default_factory=Counts)
    events: tuple[ControllerEvent, ...] = ()

    @model_validator(mode="after")
    def publication(self) -> "ControllerResult":
        if self.status in {"completed", "partial", "empty"} and self.ranking is None:
            raise ValueError("Published recommendations require validated ranking.")
        if self.status in {"failed", "cancelled", "awaiting_input"} and (
            self.ranking is not None
            or self.explanation is not None
            or self.withheld_products
            or self.verification_products
        ):
            raise ValueError("Failed/cancelled runs cannot publish recommendations.")
        if self.withheld_products and (
            self.ranking is None
            or tuple(p.product_id for p in self.withheld_products)
            != tuple(c.product_id for c in self.ranking.eligibility.excluded[:5])
        ):
            raise ValueError("Withheld presentation must match the validated excluded candidates.")
        if self.verification_products and (
            self.ranking is None
            or tuple(p.product_id for p in self.verification_products)
            != tuple(c.product_id for c in self.ranking.eligibility.verification_required[:5])
        ):
            raise ValueError("Verification presentation must match the validated candidates.")
        return self
