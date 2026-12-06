"""Run PRD 04 private genuine-evidence acceptance in an isolated database.

No source retrieval or raw-text export. Permission metadata records the maintainer's
private-use authorization; it is not a legal judgment or a redistribution license.
"""

import argparse
import json
import platform
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import httpx

from repositories.catalog import CatalogRepository, migrate
from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository
from schemas.catalog import CatalogEnvelope
from schemas.review_release import ReviewReleaseManifest
from schemas.reviews import ReviewSample
from schemas.settings import Settings
from services.review_analysis import OllamaAdapter, ReviewAnalysisService, plan_reviews
from services.review_import import (
    MAX_INPUT_BYTES,
    import_review_sample,
    normalized_text,
    unique_object,
)
from services.review_summary import ReviewSummary, summarize_reviews
from services.review_validation import (
    NEGATIVE,
    POLICY,
    POSITIVE,
    PROMPT_VERSION,
    cache_key,
    supported_aspects,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/seed/prd04-review-evidence-v1.json"
CATALOG = ROOT / "data/seed/catalog-v1.json"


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


def _signature(summary: ReviewSummary) -> dict[str, Any]:
    return {
        "analyzed": summary.analyzed_count,
        "aspects": [asdict(a) for a in summary.aspects],
        "skin_review_ids": summary.relevant_review_ids,
        "sentiment": summary.sentiment_counts,
    }


def _check_ui(
    adapter: OllamaAdapter, database: Path, product_id: str, expected: ReviewSummary, skin_type: str
) -> bool:
    """Inspect actual widgets over the same validated cache, with fresh calls forbidden."""
    from streamlit.testing.v1 import AppTest

    original_request = OllamaAdapter.request

    def guarded_request(
        ui_adapter: OllamaAdapter, path: str, body: dict[str, object] | None, timeout: float
    ) -> dict[str, Any]:
        if path == "/api/chat":
            raise ValueError("UI acceptance must reuse the verified extraction cache.")
        return original_request(adapter, path, body, timeout)

    script = f"""
from pathlib import Path
from schemas.settings import Settings
from ui.review_analysis import render_reviews
settings = Settings(database_path=Path({str(database)!r}),
                    ollama_model={adapter.settings.ollama_model!r})
render_reviews({product_id!r}, settings, {skin_type!r})
"""
    with patch.object(OllamaAdapter, "request", guarded_request):
        app = AppTest.from_string(script, default_timeout=15).run()
        app.button(key=f"review_analyze_{product_id}").click().run()
        if app.exception:
            return False
        run = app.session_state[f"review_run_{product_id}"][1]
        texts = {t.value for t in app.text}
        links = {link.value: link.url for link in app.link_button}
        sample = ReviewRepository(database).read()
        if sample is None:
            return False
        references = {r.review_id: r.source_reference for r in sample.reviews}
        counts = (
            f"collected: {expected.collected_count}; unique: {expected.unique_count}; "
            f"analyzed: {expected.analyzed_count}; failed: 0; unprocessed: 0."
        )
        return (
            not run.attempts
            and run.cache_hit_count > 0
            and any(counts in c.value for c in app.caption)
            and f"Confidence: {expected.confidence}" in texts
            and all(
                f"{'Recurring' if a.recurring else 'Single observation'} · {a.polarity}: "
                f"{a.aspect} ({len(a.review_ids)} unique reviews)"
                in texts
                and all(
                    links.get(f"Review {rid} source") == references[rid] for rid in a.review_ids
                )
                for a in expected.aspects
            )
            and (
                f"Explicit {skin_type} evidence: "
                f"{len(expected.relevant_review_ids)} analyzed reviews." in texts
                if expected.relevant_review_ids
                else "Skin-type relevance: not established." in texts
            )
        )


def verify_review_release(
    sample_path: Path,
    manifest_path: Path = MANIFEST,
    catalog_path: Path = CATALOG,
    *,
    model: str = "qwen3:4b",
    transport: httpx.BaseTransport | None = None,
    check_ui: bool = False,
) -> dict[str, Any]:
    sample, manifest, catalog = check_release_inputs(sample_path, manifest_path, catalog_path)
    summaries: dict[str, ReviewSummary] = {}
    products = []
    with TemporaryDirectory(prefix="private-review-release-") as folder:
        database = Path(folder) / "acceptance.db"
        migrate(database)
        CatalogRepository(database).save(catalog)
        # Import the exact validated in-memory snapshot, even if the working file changes.
        frozen_sample = Path(folder) / "reviews.json"
        frozen_sample.write_text(sample.model_dump_json(), encoding="utf-8")
        imported = import_review_sample(frozen_sample, database, catalog)
        stored = ReviewRepository(database).read()
        if imported.status != "committed" or stored is None:
            raise ValueError("Isolated review import failed.")
        if sum(p.unique_count for p in imported.products) != imported.unique_count:
            raise ValueError("Import product counts do not reconcile.")
        settings = Settings(ollama_model=model, database_path=database)
        adapter = OllamaAdapter(settings, transport=transport)
        digest = adapter.model_digest()
        cache = ReviewCacheRepository(database)
        usage = ModelUsageRepository(database)
        service = ReviewAnalysisService(adapter, usage, cache=cache)
        for pid in sorted({r.product_id for r in sample.reviews}):
            cold = service.analyze(stored, pid, authorize_repair=True)
            warm = service.analyze(stored, pid, authorize_repair=True, allow_fresh=False)
            summary = summarize_reviews(stored, pid, cold, manifest.skin_type.skin_type)
            warm_summary = summarize_reviews(stored, pid, warm, manifest.skin_type.skin_type)
            summaries[pid] = summary
            invalidation = dict.fromkeys(
                ("evidence", "model", "prompt", "schema", "role", "protocol", "policy"), True
            )
            # Exercise the actual cache reader with changed identities; no extra model calls.
            identity = json.dumps(
                {
                    "model": model,
                    "digest": digest,
                    "context": settings.review_context_tokens,
                    "output": settings.review_output_tokens,
                    "temperature": 0,
                },
                sort_keys=True,
            )
            batches = plan_reviews(stored, pid, settings).batches
            cached = bool(batches) and all(
                cache.read(cache_key(b, identity), b) is not None for b in batches
            )
            for batch in batches:
                changed = (batch[0].model_copy(update={"text": batch[0].text + " "}), *batch[1:])
                for name, key in (
                    ("evidence", cache_key(changed, identity)),
                    ("model", cache_key(batch, identity + "-changed")),
                    ("prompt", cache_key(batch, identity, prompt="changed-prompt")),
                    ("schema", cache_key(batch, identity, schema="changed-schema")),
                    ("role", cache_key(batch, identity, role="changed-role")),
                    ("protocol", cache_key(batch, identity, protocol="changed-protocol")),
                    ("policy", cache_key(batch, identity, policy="changed-policy")),
                ):
                    invalidation[name] &= cache.read(key, batch) is None
            ledger_matches = (
                usage.read(cold.run_id) == cold.attempts and usage.read(warm.run_id) == ()
            )
            passed = (
                cold.status == warm.status == "candidates"
                and summary.analyzed_count == summary.unique_count
                and summary.failed_count == summary.unprocessed_count == 0
                and bool(cold.attempts)
                and len(cold.attempts) <= 6
                and not warm.attempts
                and warm.cache_hit_count == len(batches)
                and _signature(summary) == _signature(warm_summary)
                and cached
                and all(invalidation.values())
                and ledger_matches
            )
            ui_checked = (
                _check_ui(adapter, database, pid, summary, manifest.skin_type.skin_type)
                if check_ui and passed
                else False
            )
            if check_ui:
                passed = passed and ui_checked
            products.append(
                {
                    "product_id": pid,
                    "passed": passed,
                    "source_total": summary.source_total_count,
                    "collected": summary.collected_count,
                    "unique": summary.unique_count,
                    "analyzed": summary.analyzed_count,
                    "failed": summary.failed_count,
                    "unprocessed": summary.unprocessed_count,
                    "confidence": summary.confidence,
                    "repetitive": summary.repetitive,
                    "findings": _signature(summary),
                    "cold_attempts": [a.model_dump(mode="json") for a in cold.attempts],
                    "warm_attempts": len(warm.attempts),
                    "warm_cache_hits": warm.cache_hit_count,
                    "cache_invalidation": invalidation,
                    "ledger_matches": ledger_matches,
                    "ui_checked": ui_checked,
                }
            )
    aspect_checks = []
    for expected in manifest.aspects:
        actual = next(
            (
                a
                for a in summaries[expected.product_id].aspects
                if a.aspect == expected.aspect and a.polarity == expected.polarity
            ),
            None,
        )
        passed = actual is not None and set(expected.review_ids) <= set(actual.review_ids)
        passed = (
            passed
            and actual is not None
            and (actual.recurring if expected.kind == "recurring" else len(actual.review_ids) == 1)
        )
        aspect_checks.append({**expected.model_dump(mode="json"), "passed": passed})
    skin_passed = set(manifest.skin_type.review_ids) <= set(
        summaries[manifest.skin_type.product_id].relevant_review_ids
    )
    return {
        "contract_version": manifest.contract_version,
        "evidence_kind": "genuine_private" if transport is None else "synthetic_model_boundary",
        "checked_at": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "sample_sha256": manifest.sample_sha256,
        "manifest_sha256": sha256(manifest_path.read_bytes()).hexdigest(),
        "catalog_sha256": sha256(catalog_path.read_bytes()).hexdigest(),
        "authorization": manifest.authorization.model_dump(mode="json"),
        "checks_passed": all(p["passed"] for p in products)
        and all(a["passed"] for a in aspect_checks)
        and skin_passed,
        "model": {
            "tag": model,
            "digest": digest,
            "temperature": 0,
            "context_tokens": settings.review_context_tokens,
            "output_tokens": settings.review_output_tokens,
            "timeout_seconds": settings.review_timeout_seconds,
            "support_policy": POLICY,
            "prompt": PROMPT_VERSION,
            "schema": "review-candidate-v1",
            "role": "review-evidence",
            "protocol": "review-evidence-v1",
        },
        "products": products,
        "aspect_checks": aspect_checks,
        "skin_type_check": {**manifest.skin_type.model_dump(mode="json"), "passed": skin_passed},
        "sources": [
            {
                "review_id": r.review_id,
                "product_id": r.product_id,
                "source_reference": r.source_reference,
                "review_date": r.review_date.isoformat(),
            }
            for r in sample.reviews
        ],
        "limitations": [
            "Private local reuse only; review text is not redistributed.",
            "Maintainer authorization and manual provenance checks are attestations; "
            "no redistribution license is granted.",
            "Purposive small sample; not representative or evidence of product safety.",
            "Source aggregates are unknown when exact-variant totals are not verified.",
            "Cold extraction cache; model memory is not forcibly unloaded. "
            "Local API $0; device cost unmeasured.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--model", default="qwen3:4b")
    parser.add_argument("--check-ui", action="store_true", help="verify existing Streamlit widgets")
    args = parser.parse_args(argv)
    try:
        report = verify_review_release(
            args.sample, args.manifest, args.catalog, model=args.model, check_ui=args.check_ui
        )
    except (OSError, ValueError):
        print(
            json.dumps(
                {
                    "checks_passed": False,
                    "status": "invalid_evidence",
                    "issue": "Check private permission, sample hash, provenance, "
                    "coverage and catalog mapping.",
                }
            )
        )
        return 1
    print(json.dumps(report, indent=2))
    return 0 if report["checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
