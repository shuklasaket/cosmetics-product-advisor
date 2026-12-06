"""Text-free, hash-bound private review release acceptance metadata."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from schemas.catalog import Reference
from schemas.common import Contract, Identifier, SkinType, Text

Digest = Annotated[str, StringConstraints(strict=True, pattern=r"^[a-f0-9]{64}$")]


class PrivateReviewAuthorization(Contract):
    scope: Literal["private_local"]
    redistribution_allowed: Literal[False]
    permission_reference: Reference
    attribution: Text
    checked_on: date


class ReviewReleaseRecord(Contract):
    review_id: Identifier
    text_sha256: Digest
    source_review_id: Identifier | None = None
    source_variant_id: Identifier | None = None
    verification_reference: Reference

    @model_validator(mode="after")
    def paired_source_identity(self) -> Self:
        if (self.source_review_id is None) != (self.source_variant_id is None):
            raise ValueError("Supply both source identities or the prior verification reference.")
        return self


class SourceReviewVariant(Contract):
    product_id: Identifier
    source_variant_id: Identifier
    source_reference: Reference


class ExpectedReviewAspect(Contract):
    product_id: Identifier
    kind: Literal["recurring", "single"]
    polarity: Literal["positive", "negative"]
    aspect: Text
    review_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class ExpectedSkinEvidence(Contract):
    product_id: Identifier
    skin_type: SkinType
    review_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]


class ReviewReleaseManifest(Contract):
    contract_version: Literal["private-review-release-v1"]
    evidence_kind: Literal["genuine_private"]
    sample_sha256: Digest
    authorization: PrivateReviewAuthorization
    records: tuple[ReviewReleaseRecord, ...]
    source_variants: tuple[SourceReviewVariant, ...]
    aspects: tuple[ExpectedReviewAspect, ...]
    skin_type: ExpectedSkinEvidence

    @model_validator(mode="after")
    def required_release_cases(self) -> Self:
        cases = {(a.kind, a.polarity) for a in self.aspects}
        if not {("recurring", "positive"), ("recurring", "negative")} <= cases or not any(
            a.kind == "single" for a in self.aspects
        ):
            raise ValueError("Require recurring benefit, complaint and single-observation cases.")
        ids = [r.review_id for r in self.records]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate evidence metadata.")
        keys = [(v.source_reference, v.source_variant_id) for v in self.source_variants]
        if len(keys) != len(set(keys)):
            raise ValueError("Ambiguous source variant mapping.")
        return self
