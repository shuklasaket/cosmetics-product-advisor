"""Immutable session-only handoff for hard eligibility; never persist this model."""

from typing import Literal, Self

from pydantic import Field, model_validator

from schemas.catalog import Reference, UtcTimestamp
from schemas.common import Contract, Identifier, Text
from schemas.ingredient_screening import IngredientScreeningResult
from services.personal_exclusions import PersonalExclusionResult

EligibilityStatus = Literal["eligible", "excluded", "requires_verification"]
EligibilityReason = Literal[
    "category_mismatch",
    "not_available_in_india",
    "over_budget",
    "unresolved_identity",
    "unresolved_price",
    "unresolved_availability",
    "unresolved_ingredient",
    "stale_price",
    "stale_availability",
    "unknown_price",
    "unknown_availability",
    "unverified_critical_evidence",
    "future_critical_evidence",
    "incomplete_ingredient_evidence",
    "conflicting_ingredient_evidence",
    "prohibited_ingredient",
    "failed_restriction",
    "unresolved_restriction",
    "personal_exclusion_match",
    "personal_clarification_required",
]


class CandidateEligibility(Contract):
    product_id: Identifier
    status: EligibilityStatus
    reason_codes: tuple[EligibilityReason, ...] = Field(default=(), repr=False)
    screening: IngredientScreeningResult = Field(repr=False)
    personal: PersonalExclusionResult = Field(repr=False)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.status == "eligible") != (not self.reason_codes):
            raise ValueError("Eligibility must agree with withholding reasons.")
        if self.product_id != self.screening.product_id:
            raise ValueError("Screening must identify the same product.")
        if tuple(sorted(set(self.reason_codes))) != self.reason_codes:
            raise ValueError("Reasons must be unique and sorted.")
        return self


class EligibilityResult(Contract):
    contract_version: Literal["ranking-eligibility-v1"] = "ranking-eligibility-v1"
    policy_version: Literal["hard-eligibility-v2"] = "hard-eligibility-v2"
    assessed_at: UtcTimestamp
    # Includes private request identity; like the entire handoff this stays in memory.
    input_fingerprint: Text = Field(repr=False)
    catalog_fingerprint: Text
    rule_set_id: Identifier
    rule_set_version: Text
    rule_set_fingerprint: Text
    candidates: tuple[CandidateEligibility, ...] = Field(repr=False)

    @model_validator(mode="after")
    def unique_candidates(self) -> Self:
        ids = tuple(item.product_id for item in self.candidates)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("Candidates must have unique stable sorted product IDs.")
        return self

    @property
    def eligible(self) -> tuple[CandidateEligibility, ...]:
        return tuple(item for item in self.candidates if item.status == "eligible")

    @property
    def excluded(self) -> tuple[CandidateEligibility, ...]:
        return tuple(item for item in self.candidates if item.status == "excluded")

    @property
    def verification_required(self) -> tuple[CandidateEligibility, ...]:
        return tuple(item for item in self.candidates if item.status == "requires_verification")


class WithheldProduct(Contract):
    """Minimal public identity/link presentation; no private policy reasons or scores."""

    product_id: Identifier
    brand: Text
    name: Text
    url: Reference | None = None
