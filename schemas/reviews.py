"""Typed, source-linked customer review sample contracts."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, ValidationInfo, field_validator, model_validator

from schemas.catalog import Rating, Reference
from schemas.common import Contract, Identifier, SkinType, Text

ReviewText = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=2000)
]


class ReviewRecord(Contract):
    """One attributed excerpt mapped to a single exact catalog variant."""

    review_id: Identifier
    product_id: Identifier
    variant_id: Identifier
    variant_label: Text
    source_id: Identifier
    source_reference: Reference
    review_date: date
    text: ReviewText
    rating: Rating | None = None
    explicit_skin_types: tuple[SkinType, ...] = ()

    @field_validator("explicit_skin_types")
    @classmethod
    def unique_skin_types(cls, value: tuple[SkinType, ...]) -> tuple[SkinType, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Repeat skin types are not allowed.")
        return value


class ReviewSourceAggregate(Contract):
    """A source-level review total for one exact product variant, if known."""

    product_id: Identifier
    source_id: Identifier
    source_reference: Reference
    source_total_count: Annotated[int, Field(strict=True, ge=0)] | None = None
    collected_on: date | None = None
    permission_reference: Annotated[str, Field(min_length=1, max_length=500)] | None = None


class ReviewSample(Contract):
    """Complete candidate replacement for the local review sample."""

    contract_version: Literal["reviews-v1"]
    sample_id: Identifier
    collection_date: date
    source_aggregates: tuple[ReviewSourceAggregate, ...]
    reviews: tuple[ReviewRecord, ...]

    @field_validator("reviews")
    @classmethod
    def check_collection_dates(
        cls, value: tuple[ReviewRecord, ...], info: ValidationInfo
    ) -> tuple[ReviewRecord, ...]:
        collection_date = info.data.get("collection_date")
        if isinstance(collection_date, date) and any(
            review.review_date > collection_date for review in value
        ):
            raise ValueError("A review date cannot be after the sample collection date.")
        return value

    @field_validator("source_aggregates")
    @classmethod
    def unique_source_products(
        cls, value: tuple[ReviewSourceAggregate, ...]
    ) -> tuple[ReviewSourceAggregate, ...]:
        keys = [(aggregate.product_id, aggregate.source_id) for aggregate in value]
        if len(keys) != len(set(keys)):
            raise ValueError(
                "Repeat source totals for the same product and source are not allowed."
            )
        return value

    @model_validator(mode="after")
    def check_review_provenance(self) -> Self:
        aggregates = {
            (aggregate.product_id, aggregate.source_id): aggregate
            for aggregate in self.source_aggregates
        }
        if any(
            a.collected_on is not None and a.collected_on > self.collection_date
            for a in self.source_aggregates
        ):
            raise ValueError("Source collection date cannot follow the sample date.")
        for review in self.reviews:
            aggregate = aggregates.get((review.product_id, review.source_id))
            if (
                review.variant_id != review.product_id
                or aggregate is None
                or aggregate.source_reference != review.source_reference
            ):
                raise ValueError(
                    "Review must map to one exact product variant and source reference."
                )
        return self


class ProductReviewCounts(Contract):
    """Reconciled counts for one product, preserving unknown aggregate totals."""

    product_id: Identifier
    source_total_count: Annotated[int, Field(strict=True, ge=0)] | None = None
    collected_count: Annotated[int, Field(strict=True, ge=0)]
    unique_count: Annotated[int, Field(strict=True, ge=0)]
    failed_count: Annotated[int, Field(strict=True, ge=0)]
    unprocessed_count: Annotated[int, Field(strict=True, ge=0)] | None = None


class ReviewImportReport(Contract):
    """Payload-free result for one complete review-sample import attempt."""

    status: Literal["committed", "unchanged", "rejected", "failed", "preview"]
    sample_id: Identifier | None = None
    source_total_count: Annotated[int, Field(strict=True, ge=0)] | None = None
    collected_count: Annotated[int, Field(strict=True, ge=0)] = 0
    unique_count: Annotated[int, Field(strict=True, ge=0)] = 0
    failed_count: Annotated[int, Field(strict=True, ge=0)] = 0
    unprocessed_count: Annotated[int, Field(strict=True, ge=0)] | None = None
    exact_duplicate_count: Annotated[int, Field(strict=True, ge=0)] = 0
    near_duplicate_pair_count: Annotated[int, Field(strict=True, ge=0)] = 0
    reviewer_identifier_count_removed: Annotated[int, Field(strict=True, ge=0)] = 0
    committed: bool = False
    products: tuple[ProductReviewCounts, ...] = ()
    issues: tuple[str, ...] = ()
