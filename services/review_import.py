"""Offline, fail-closed import for a complete reviews-v1 sample."""

import json
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, TypedDict

from pydantic import ValidationError

from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.catalog import CatalogEnvelope
from schemas.reviews import (
    ProductReviewCounts,
    ReviewImportReport,
    ReviewRecord,
    ReviewSample,
    ReviewSourceAggregate,
)

MAX_INPUT_BYTES = 2 * 1024 * 1024
IDENTIFIER_FIELDS = {
    "reviewer",
    "reviewer_name",
    "reviewer_id",
    "reviewer_handle",
    "reviewer_username",
    "user_id",
    "customer_id",
    "author",
    "author_name",
    "display_name",
    "screen_name",
    "handle",
    "username",
    "avatar_url",
    "avatar",
    "profile_url",
    "profile",
    "photo_url",
    "email",
}


class ReportCounts(TypedDict):
    sample_id: str | None
    source_total_count: int | None
    collected_count: int
    unique_count: int
    failed_count: int
    unprocessed_count: int | None
    exact_duplicate_count: int
    near_duplicate_pair_count: int
    reviewer_identifier_count_removed: int
    products: tuple[ProductReviewCounts, ...]


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key.")
        result[key] = value
    return result


def normalized_text(value: str) -> str:
    return " ".join(value.casefold().split())


def record_signature(record: ReviewRecord) -> tuple[object, ...]:
    return (
        record.product_id,
        record.variant_id,
        record.variant_label,
        record.source_id,
        record.source_reference,
        record.review_date,
        normalized_text(record.text),
        record.rating.model_dump_json() if record.rating else None,
        record.explicit_skin_types,
    )


def near_duplicate_pairs(reviews: tuple[ReviewRecord, ...]) -> int:
    count = 0
    for index, left in enumerate(reviews):
        a = normalized_text(left.text)
        if len(a) < 40:
            continue
        for right in reviews[index + 1 :]:
            b = normalized_text(right.text)
            if (
                left.product_id == right.product_id
                and len(b) >= 40
                and a != b
                and SequenceMatcher(a=a, b=b, autojunk=False).ratio() >= 0.92
            ):
                count += 1
    return count


def stable_review_id(source_reference: str, review_date: str, text: str) -> str:
    """Create an anonymous stable key without reviewer names or account identifiers."""
    source = f"{source_reference}\n{review_date}\n{normalized_text(text)}"
    return f"review-{sha256(source.encode('utf-8')).hexdigest()[:32]}"


def _issues_from_validation(
    model: type[ReviewRecord] | type[ReviewSourceAggregate], error: ValidationError
) -> str:
    return " ".join(model.validation_messages(error))


def _count_rows(
    aggregates: tuple[ReviewSourceAggregate, ...],
    collected_by_product: dict[str, int],
    unique_by_product: dict[str, int],
    failed_by_product: dict[str, int],
) -> tuple[ProductReviewCounts, ...]:
    reports = []
    for product_id in sorted({item.product_id for item in aggregates}):
        collected = collected_by_product.get(product_id, 0)
        source_total = _sum_known(
            tuple(item.source_total_count for item in aggregates if item.product_id == product_id)
        )
        unprocessed = (
            source_total - collected
            if source_total is not None and source_total >= collected
            else None
        )
        reports.append(
            ProductReviewCounts(
                product_id=product_id,
                source_total_count=source_total,
                collected_count=collected,
                unique_count=unique_by_product.get(product_id, 0),
                failed_count=failed_by_product.get(product_id, 0),
                unprocessed_count=unprocessed,
            )
        )
    return tuple(reports)


def _sum_known(values: tuple[int | None, ...]) -> int | None:
    return (
        sum(value for value in values if value is not None)
        if all(value is not None for value in values)
        else None
    )


def import_review_sample(
    path: Path,
    database: Path,
    catalog: CatalogEnvelope,
    *,
    mode: Literal["replace", "merge", "refresh"] = "replace",
    dry_run: bool = False,
    approved_sources: tuple[str, ...] = (),
    permission_reference: str | None = None,
) -> ReviewImportReport:
    """Validate, reconcile and atomically replace the current sample."""
    if not path.is_file() or path.stat().st_size > MAX_INPUT_BYTES:
        return ReviewImportReport(
            status="rejected", issues=("batch: Supply a readable reviews-v1 file under 2 MB.",)
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        return ReviewImportReport(
            status="rejected", issues=("batch: Supply valid UTF-8 JSON with no repeated keys.",)
        )
    if (
        not isinstance(data, dict)
        or set(data)
        != {"contract_version", "sample_id", "collection_date", "source_aggregates", "reviews"}
        or data.get("contract_version") != "reviews-v1"
    ):
        return ReviewImportReport(
            status="rejected",
            issues=("batch: Supply only the reviews-v1 fields and required collections.",),
        )
    raw_reviews = data.get("reviews")
    raw_aggregates = data.get("source_aggregates")
    if not isinstance(raw_reviews, list) or not isinstance(raw_aggregates, list):
        return ReviewImportReport(
            status="rejected", issues=("batch: Reviews and source_aggregates must be arrays.",)
        )

    if mode not in {"replace", "merge", "refresh"}:
        return ReviewImportReport(
            status="rejected", issues=("batch: Choose a supported intake mode.",)
        )
    if mode != "replace" and (
        not approved_sources or not permission_reference or not permission_reference.strip()
    ):
        return ReviewImportReport(
            status="rejected",
            issues=("batch: Approve source IDs and record the reviewed permission reference.",),
        )

    aggregates: list[ReviewSourceAggregate] = []
    issues: list[str] = []
    for index, raw in enumerate(raw_aggregates, start=1):
        try:
            aggregates.append(ReviewSourceAggregate.model_validate(raw))
        except (ValidationError, TypeError):
            issues.append(
                f"source_aggregates:{index}: Supply a valid source, product and optional total."
            )
    aggregate_map = {(item.product_id, item.source_id): item for item in aggregates}
    product_map = {product.product_id: product for product in catalog.products}
    if len(aggregate_map) != len(aggregates):
        issues.append("source_aggregates: Duplicate source totals are not allowed.")
    for item in aggregates:
        if item.product_id not in product_map:
            issues.append("source_aggregates: Map totals to a known catalog product variant.")
        if mode != "replace" and item.source_id not in approved_sources:
            issues.append("source_aggregates: Source is not approved for this intake.")

    clean_rows: list[dict[str, Any]] = []
    identifiers_removed = 0
    for raw in raw_reviews:
        if not isinstance(raw, dict):
            clean_rows.append({})
            continue
        clean_rows.append(
            {key: value for key, value in raw.items() if key not in IDENTIFIER_FIELDS}
        )
        identifiers_removed += len(set(raw).intersection(IDENTIFIER_FIELDS))

    records: list[ReviewRecord] = []
    failed_by_product: dict[str, int] = {}
    failed_total = 0
    collected_by_product: dict[str, int] = {}
    unique_by_product: dict[str, int] = {}
    row_issues: list[str] = []
    for index, raw in enumerate(clean_rows, start=1):
        product_id = raw.get("product_id")
        if isinstance(product_id, str):
            collected_by_product[product_id] = collected_by_product.get(product_id, 0) + 1
        try:
            record = ReviewRecord.model_validate(raw)
        except (ValidationError, TypeError) as error:
            failed_total += 1
            if isinstance(product_id, str):
                failed_by_product[product_id] = failed_by_product.get(product_id, 0) + 1
            reason = (
                _issues_from_validation(ReviewRecord, error)
                if isinstance(error, ValidationError)
                else "Supply a review object with the required fields."
            )
            row_issues.append(f"reviews:{index}: {reason}")
            continue
        product = product_map.get(record.product_id)
        aggregate = aggregate_map.get((record.product_id, record.source_id))
        if (
            product is None
            or record.variant_id != record.product_id
            or record.variant_label != product.variant
            or aggregate is None
            or aggregate.source_reference != record.source_reference
        ):
            failed_total += 1
            failed_by_product[record.product_id] = failed_by_product.get(record.product_id, 0) + 1
            row_issues.append(
                f"reviews:{index}: Map the product and exact variant to the catalog and its "
                "source reference."
            )
            continue
        records.append(record)

    seen_ids: dict[str, ReviewRecord] = {}
    seen_records: set[tuple[object, ...]] = set()
    unique_records: list[ReviewRecord] = []
    duplicate_count = 0
    for record in records:
        prior = seen_ids.get(record.review_id)
        if prior is not None and prior != record:
            failed_total += 1
            row_issues.append("reviews: A stable review ID is repeated with different content.")
            failed_by_product[record.product_id] = failed_by_product.get(record.product_id, 0) + 1
            continue
        signature = record_signature(record)
        if prior is not None or signature in seen_records:
            duplicate_count += 1
            seen_ids[record.review_id] = record
            continue
        seen_ids[record.review_id] = record
        seen_records.add(signature)
        unique_records.append(record)
        unique_by_product[record.product_id] = unique_by_product.get(record.product_id, 0) + 1

    try:
        sample = ReviewSample.model_validate(
            {
                **{key: value for key, value in data.items() if key != "reviews"},
                "reviews": [record.model_dump(mode="json") for record in unique_records],
            }
        )
    except ValidationError as error:
        issues.extend(ReviewSample.validation_messages(error))
        sample = None

    issues.extend(row_issues)
    counts = _count_rows(
        tuple(aggregates), collected_by_product, unique_by_product, failed_by_product
    )
    source_total = _sum_known(tuple(item.source_total_count for item in counts))
    unprocessed = _sum_known(tuple(item.unprocessed_count for item in counts))
    report_data: ReportCounts = {
        "sample_id": data.get("sample_id") if isinstance(data.get("sample_id"), str) else None,
        "source_total_count": source_total,
        "collected_count": len(raw_reviews),
        "unique_count": len(unique_records),
        "failed_count": failed_total,
        "unprocessed_count": unprocessed,
        "exact_duplicate_count": duplicate_count,
        "near_duplicate_pair_count": near_duplicate_pairs(tuple(unique_records)),
        "reviewer_identifier_count_removed": identifiers_removed,
        "products": counts,
    }
    if issues or sample is None:
        return ReviewImportReport(status="rejected", issues=tuple(issues), **report_data)
    if permission_reference:
        try:
            sample = ReviewSample.model_validate(
                {
                    **sample.model_dump(),
                    "source_aggregates": tuple(
                        a.model_copy(
                            update={
                                "permission_reference": permission_reference.strip(),
                                "collected_on": a.collected_on or sample.collection_date,
                            }
                        )
                        for a in sample.source_aggregates
                    ),
                }
            )
        except ValueError:
            return ReviewImportReport(
                status="rejected", issues=("batch: Invalid permission reference.",), **report_data
            )
    try:
        changed = ReviewRepository(database).replace(sample, mode=mode, dry_run=dry_run)
    except ReviewStorageError as error:
        return ReviewImportReport(status="failed", issues=(str(error),), **report_data)
    return ReviewImportReport(
        status="preview" if dry_run else "committed" if changed else "unchanged",
        committed=changed and not dry_run,
        issues=(),
        **report_data,
    )
