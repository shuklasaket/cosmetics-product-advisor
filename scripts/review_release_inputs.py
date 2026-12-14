"""Validate private review permissions, hashes and exact catalog mappings."""

import json
from hashlib import sha256
from pathlib import Path

from schemas.catalog import CatalogEnvelope
from schemas.review_release import ReviewReleaseManifest
from schemas.reviews import ReviewSample
from services.review_import import (
    MAX_INPUT_BYTES,
    normalized_text,
    unique_object,
)
from services.review_validation import (
    NEGATIVE,
    POSITIVE,
    supported_aspects,
)


def _read(path: Path) -> bytes:
    if not path.is_file() or path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("Supply a readable evidence file under 2 MB.")
    return path.read_bytes()


def check_release_inputs(
    sample_path: Path, manifest_path: Path, catalog_path: Path
) -> tuple[ReviewSample, ReviewReleaseManifest, CatalogEnvelope]:
    raw = _read(sample_path)
    sample = ReviewSample.model_validate(json.loads(raw, object_pairs_hook=unique_object))
    manifest = ReviewReleaseManifest.model_validate(
        json.loads(_read(manifest_path), object_pairs_hook=unique_object)
    )
    catalog = CatalogEnvelope.model_validate(
        json.loads(_read(catalog_path), object_pairs_hook=unique_object)
    )
    if sha256(raw).hexdigest() != manifest.sample_sha256:
        raise ValueError("Sample differs from the privately authorized evidence manifest.")
    if manifest.authorization.checked_on < sample.collection_date:
        raise ValueError("Permission review predates the expanded sample.")
    products = {p.product_id: p for p in catalog.products}
    records = {r.review_id: r for r in sample.reviews}
    if len(records) != len(sample.reviews) or set(records) != {
        r.review_id for r in manifest.records
    }:
        raise ValueError("Review IDs and metadata must match exactly without duplicates.")
    variants = {
        (v.source_reference, v.source_variant_id): v.product_id for v in manifest.source_variants
    }
    source_ids: set[tuple[str, str]] = set()
    for item in manifest.records:
        record = records[item.review_id]
        product = products.get(record.product_id)
        if (
            product is None
            or record.variant_id != product.product_id
            or record.variant_label != product.variant
            or sha256(record.text.encode()).hexdigest() != item.text_sha256
        ):
            raise ValueError("Review text hash or exact catalog mapping does not match.")
        if item.source_review_id is not None:
            assert item.source_variant_id is not None  # Paired by the manifest contract.
            key = (record.source_reference, item.source_review_id)
            if (
                key in source_ids
                or variants.get((record.source_reference, item.source_variant_id))
                != record.product_id
            ):
                raise ValueError("Source review identity or exact-pack mapping does not match.")
            source_ids.add(key)
    pids = {r.product_id for r in sample.reviews}
    if len(pids) < 4 or any(
        len({normalized_text(r.text) for r in sample.reviews if r.product_id == pid}) < 5
        for pid in pids
    ):
        raise ValueError("Require at least five unique reviews for each of four catalog products.")
    for aspect in manifest.aspects:
        ids = aspect.review_ids
        if len(ids) != len(set(ids)) or (
            len(ids) < 2 if aspect.kind == "recurring" else len(ids) != 1
        ):
            raise ValueError("Expected aspect support has the wrong unique-review count.")
        for rid in ids:
            r = records.get(rid)
            vocabulary = POSITIVE if aspect.polarity == "positive" else NEGATIVE
            if (
                r is None
                or r.product_id != aspect.product_id
                or aspect.aspect not in supported_aspects(r.text, vocabulary)
            ):
                raise ValueError("Expected aspect is not supported by the referenced reviews.")
    skin = manifest.skin_type
    if len(set(skin.review_ids)) != len(skin.review_ids) or any(
        rid not in records
        or records[rid].product_id != skin.product_id
        or skin.skin_type not in records[rid].explicit_skin_types
        for rid in skin.review_ids
    ):
        raise ValueError("Expected explicit skin-type support does not match.")
    return sample, manifest, catalog
