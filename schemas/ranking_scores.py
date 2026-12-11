"""Frozen scoring contracts. Only RankingAudit is an allowed persistence artifact."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from schemas.catalog import NonNegativeInt, UtcTimestamp
from schemas.common import Contract, Identifier, Text
from schemas.ranking import EligibilityResult
from schemas.review_analysis import ReviewCandidate
from schemas.reviews import ReviewSample

Score = Annotated[Decimal, Field(ge=0, le=100, allow_inf_nan=False)]


class ScoringPolicy(Contract):
    version: Literal["ranking-proposed-v1", "ranking-proposed-v2", "ranking-reviews-v3"] = (
        "ranking-reviews-v3"
    )
    calibration: Literal["uncalibrated-release-review-required"] = (
        "uncalibrated-release-review-required"
    )
    precision: Literal[50] = 50
    rounding: Literal["ROUND_HALF_EVEN"] = "ROUND_HALF_EVEN"
    prior_count: Literal[50] = 50
    sample_prior_count: Literal[5] = 5
    selection_policy: Literal["top-five-fit-else-reviewed-quality-v1"] = (
        "top-five-fit-else-reviewed-quality-v1"
    )
    fallback_mean: Literal[3] = 3
    optional_freshness_days: Literal[30, 90] = 90
    suitability_vocabulary: Literal["review-support-v1-exact-positive"] = (
        "review-support-v1-exact-positive"
    )
    category_membership: Literal["all-category-compatible-current-ratings-including-self"] = (
        "all-category-compatible-current-ratings-including-self"
    )
    confidence_policy: Literal["unique-10-30-repetition-downgrade-v1"] = (
        "unique-10-30-repetition-downgrade-v1"
    )
    # Keep exact numeric parameters in serialized results and audit handoffs too.
    weights: tuple[Decimal, Decimal, Decimal, Decimal] = (
        Decimal(".35"),
        Decimal(".30"),
        Decimal(".20"),
        Decimal(".15"),
    )
    confidence_factors: tuple[Decimal, Decimal, Decimal] = (
        Decimal(".5"),
        Decimal(".75"),
        Decimal("1"),
    )

    @model_validator(mode="after")
    def fixed_parameters(self) -> Self:
        if self.optional_freshness_days != (30 if self.version == "ranking-proposed-v1" else 90):
            raise ValueError("Freshness must match the frozen policy version.")
        if self.weights != (
            Decimal(".35"),
            Decimal(".30"),
            Decimal(".20"),
            Decimal(".15"),
        ) or self.confidence_factors != (Decimal(".5"), Decimal(".75"), Decimal("1")):
            raise ValueError("Parameters must match the frozen policy version.")
        return self


class ReviewScoringEvidence(Contract):
    """Public imported sample plus extraction batches; revalidate support before use."""

    validation_version: Literal["review-support-v1", "review-support-v2"] = "review-support-v2"
    sample: ReviewSample
    candidates: tuple[ReviewCandidate, ...] = ()

    def candidates_for(self, product_id: str) -> tuple[ReviewCandidate, ...]:
        ids = {r.review_id for r in self.sample.reviews if r.product_id == product_id}
        return tuple(c for c in self.candidates if all(f.review_id in ids for f in c.findings))


class AttributeSupport(Contract):
    attribute: Literal["skin_type", "texture", "finish"]
    origin: Literal["catalog_claim", "review"]
    reference_ids: tuple[Identifier, ...]


class ReviewScoreDetails(Contract):
    category_mean: Annotated[Decimal, Field(ge=1, le=5)]
    mean_fallback: bool
    peer_product_ids: tuple[Identifier, ...]
    rating_evidence_ids: tuple[Identifier, ...] = ()
    category_evidence_ids: tuple[Identifier, ...] = ()
    source_count: NonNegativeInt | None = None
    adjusted_rating: Annotated[Decimal, Field(ge=1, le=5)] | None = None
    analyzed_count: NonNegativeInt
    confidence: Literal["unavailable", "low", "medium", "high"]
    repetitive: bool
    coverage_factor: Annotated[Decimal, Field(ge=0, le=1)]
    basis: Literal["source_aggregate", "sample_ratings", "validated_sentiment", "unavailable"] = (
        "unavailable"
    )
    unique_count: NonNegativeInt = 0
    sample_rating_count: NonNegativeInt = 0
    sample_rating_mean: Annotated[Decimal, Field(ge=1, le=5)] | None = None
    sample_rating_review_ids: tuple[Identifier, ...] = ()
    sentiment_review_ids: tuple[Identifier, ...] = ()


class NumericScore(Contract):
    product_id: Identifier
    suitability: Score
    review: Score
    ingredient: Score
    affordability: Score
    total: Score

    def numeric_fields(self) -> dict[str, object]:
        # Explicit allowlist; never dump a whole result and redact it afterward.
        return {
            "product_id": self.product_id,
            "suitability": self.suitability,
            "review": self.review,
            "ingredient": self.ingredient,
            "affordability": self.affordability,
            "total": self.total,
        }


class ProductScore(NumericScore):
    support: tuple[AttributeSupport, ...]
    ingredient_evidence_ids: tuple[Identifier, ...]
    price_evidence_ids: tuple[Identifier, ...]
    review_details: ReviewScoreDetails
    sponsorship: Literal["yes", "no", "unknown"]


class RankingAudit(Contract):
    role: Literal["policy-and-ranking"] = "policy-and-ranking"
    contract_version: Literal["ranking-audit-v1"] = "ranking-audit-v1"
    catalog_version: Text
    review_version: Text | None
    rule_set_id: Identifier
    rule_set_version: Text
    rule_set_fingerprint: Text
    eligibility_policy_version: Literal["hard-eligibility-v1", "hard-eligibility-v2"] = (
        "hard-eligibility-v2"
    )
    policy: ScoringPolicy
    scores: tuple[NumericScore, ...]


class RankingResult(Contract):
    """Session-only result, including private eligibility and request identity."""

    contract_version: Literal["ranking-result-v1"] = "ranking-result-v1"
    assessed_at: UtcTimestamp
    input_fingerprint: Text = Field(repr=False)
    catalog_version: Text
    review_version: Text | None
    policy: ScoringPolicy
    eligibility: EligibilityResult = Field(repr=False)
    ranked: tuple[ProductScore, ...] = Field(repr=False)
    selection_mode: Literal["comparative_fit", "customer_reviews_fallback"] = "comparative_fit"
    review_filtered_count: NonNegativeInt = 0

    @property
    def shortlist(self) -> tuple[ProductScore, ...]:
        return self.ranked[:5]

    def audit_artifact(self) -> RankingAudit:
        return RankingAudit(
            catalog_version=self.catalog_version,
            review_version=self.review_version,
            rule_set_id=self.eligibility.rule_set_id,
            rule_set_version=self.eligibility.rule_set_version,
            rule_set_fingerprint=self.eligibility.rule_set_fingerprint,
            eligibility_policy_version=self.eligibility.policy_version,
            policy=self.policy,
            scores=tuple(
                NumericScore.model_validate(score.numeric_fields()) for score in self.ranked
            ),
        )
