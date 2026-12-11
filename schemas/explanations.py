"""Immutable session-only explanation handoffs; never cache or persist these models."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from schemas.catalog import NonNegativeInt, Reference, UtcTimestamp
from schemas.common import Contract, Identifier, Text
from schemas.ranking_scores import NumericScore

ClaimKind = Literal[
    "product_claim", "review_observation", "screening_finding", "comparative_score_fact"
]
ClaimCode = Literal[
    "skin_type_claim",
    "review_positive",
    "review_negative",
    "screening_status",
    "restricted_satisfied",
    "comparative_score",
]
ClaimValue = Literal[
    "oily",
    "dry",
    "combination",
    "normal",
    "sensitive",
    "absorbs smoothly",
    "lightweight",
    "moisturizing",
    "hydrating",
    "non-greasy",
    "sticky",
    "greasy",
    "drying",
    "irritation",
    "strong fragrance",
]


class ClaimChoice(Contract):
    kind: ClaimKind
    code: ClaimCode
    value: ClaimValue | None = None
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=256)]

    @model_validator(mode="after")
    def unique_references(self) -> Self:
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("Claim references must be unique.")
        return self


class ExplanationCitation(Contract):
    evidence_id: Identifier
    product_id: Identifier
    kind: Literal["catalog", "review", "rule", "computed"]
    origin: Literal[
        "manufacturer", "retailer", "dataset", "document", "customer", "rule", "computed"
    ]
    original_id: Identifier
    reference: Reference
    dated_on: date
    version: Text
    section: Text | None = None
    sample_id: Identifier | None = None
    source_total_count: NonNegativeInt | None = None
    collected_count: NonNegativeInt | None = None
    analyzed_count: NonNegativeInt | None = None
    supporting_count: NonNegativeInt | None = None
    review_ids: tuple[Identifier, ...] = ()


class ExplanationFacts(Contract):
    product_id: Identifier
    rank: Annotated[int, Field(strict=True, ge=1, le=5)]
    brand: Text
    name: Text
    variant: Text
    pack_size: Text | None
    price_paise: NonNegativeInt
    score: Decimal
    components: NumericScore
    policy_version: Literal["ranking-proposed-v1", "ranking-proposed-v2", "ranking-reviews-v3"]
    screening_status: Literal["eligible_within_checks"]
    citations: tuple[ExplanationCitation, ...]


class ExplanationProduct(Contract):
    facts: ExplanationFacts
    options: tuple[ClaimChoice, ...]
    evidence: tuple[ExplanationCitation, ...]
    limitations: tuple[Text, ...] = Field(min_length=1)


class ExplanationManifest(Contract):
    role: Literal["explanation-and-citation"] = "explanation-and-citation"
    protocol_version: Literal["explanation-claims-v1"] = "explanation-claims-v1"
    assessed_at: UtcTimestamp
    catalog_version: Text
    review_version: Text | None
    rule_set_version: Text
    products: Annotated[tuple[ExplanationProduct, ...], Field(max_length=5, repr=False)]

    @model_validator(mode="after")
    def selected_products_only(self) -> Self:
        ids = [p.facts.product_id for p in self.products]
        if len(set(ids)) != len(ids):
            raise ValueError("Selected products must be unique.")
        for rank, product in enumerate(self.products, 1):
            pid = product.facts.product_id
            evidence = {c.evidence_id: c for c in product.evidence}
            if (
                product.facts.rank != rank
                or product.facts.components.product_id != pid
                or product.facts.score != product.facts.components.total
                or len(evidence) != len(product.evidence)
                or any(c.product_id != pid for c in product.evidence)
                or any(evidence.get(c.evidence_id) != c for c in product.facts.citations)
                or any(not set(o.evidence_ids) <= evidence.keys() for o in product.options)
                or len(set(product.options)) != len(product.options)
            ):
                raise ValueError("Manifest facts and citations must match the selected product.")
        return self


class ProductClaimChoices(Contract):
    product_id: Identifier
    option_ids: Annotated[tuple[Annotated[int, Field(strict=True, ge=0)], ...], Field(max_length=1)]


class ExplanationCandidate(Contract):
    products: Annotated[tuple[ProductClaimChoices, ...], Field(max_length=5)]


class RenderedClaim(Contract):
    claim: ClaimChoice
    text: Text
    citations: tuple[ExplanationCitation, ...]


class RenderedExplanationProduct(Contract):
    facts: ExplanationFacts
    claims: tuple[RenderedClaim, ...]
    limitations: tuple[Text, ...]


class ExplanationResult(Contract):
    protocol_version: Literal["explanation-claims-v1"] = "explanation-claims-v1"
    status: Literal["validated", "fallback"]
    validation_code: Literal["supported_choices", "invalid_candidate", "unavailable"]
    generation_status: Text
    products: tuple[RenderedExplanationProduct, ...] = Field(repr=False)
