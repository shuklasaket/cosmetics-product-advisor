"""Synthetic contracts/recorded model boundary only; never genuine release evidence."""

import json
from copy import deepcopy
from hashlib import sha256

import httpx
import pytest
from test_catalog_contracts import catalog
from test_review_import import sample, setup_database, write_sample

from scripts.verify_review_release import main, verify_review_release
from services.review_import import import_review_sample


def inputs(tmp_path):
    base = catalog()
    combined = {**base, "products": [], "observations": [], "resolutions": []}
    reviews = {**sample(), "reviews": [], "source_aggregates": []}
    evidence = []
    for index in range(4):
        pid = f"synthetic-{index}-50ml"
        part = deepcopy(base)
        for product in part["products"]:
            product.update(product_id=pid, name=f"Synthetic {index}")
        for observation in part["observations"]:
            observation["product_id"] = pid
            observation["evidence_id"] += f"-{index}"
            if observation["field_name"] == "name":
                observation["value"] = f"Synthetic {index}"
        for resolution in part["resolutions"]:
            resolution["product_id"] = pid
            resolution["evidence_ids"] = [s + f"-{index}" for s in resolution["evidence_ids"]]
        for key in ("products", "observations", "resolutions"):
            combined[key].extend(part[key])
        aggregate = {**sample()["source_aggregates"][0], "product_id": pid}
        aggregate["source_total_count"] = None
        reviews["source_aggregates"].append(aggregate)
        for j, text in enumerate(("lightweight", "lightweight", "sticky", "sticky", "hydrating")):
            row = {
                **sample()["reviews"][0],
                "product_id": pid,
                "variant_id": pid,
                "review_id": f"synthetic-{index}-{j}",
                "text": f"Synthetic {index}-{j}. It is {text}.",
                "explicit_skin_types": ["oily"] if j == 0 else [],
            }
            reviews["reviews"].append(row)
            evidence.append(
                {
                    "review_id": row["review_id"],
                    "text_sha256": sha256(row["text"].encode()).hexdigest(),
                    "source_review_id": f"source-{index}-{j}",
                    "source_variant_id": pid,
                    "verification_reference": "document:synthetic-intake",
                }
            )
    manifest = {
        "contract_version": "private-review-release-v1",
        "evidence_kind": "genuine_private",
        "authorization": {
            "scope": "private_local",
            "redistribution_allowed": False,
            "permission_reference": "document:synthetic-private-authorization",
            "attribution": "Synthetic test source",
            "checked_on": "2026-10-19",
        },
        "records": evidence,
        "source_variants": [
            {
                "product_id": p["product_id"],
                "source_variant_id": p["product_id"],
                "source_reference": "https://example.test/reviews",
            }
            for p in combined["products"]
        ],
        "aspects": [
            {
                "product_id": "synthetic-0-50ml",
                "kind": "recurring",
                "polarity": "positive",
                "aspect": "lightweight",
                "review_ids": ["synthetic-0-0", "synthetic-0-1"],
            },
            {
                "product_id": "synthetic-0-50ml",
                "kind": "recurring",
                "polarity": "negative",
                "aspect": "sticky",
                "review_ids": ["synthetic-0-2", "synthetic-0-3"],
            },
            {
                "product_id": "synthetic-0-50ml",
                "kind": "single",
                "polarity": "positive",
                "aspect": "hydrating",
                "review_ids": ["synthetic-0-4"],
            },
        ],
        "skin_type": {
            "product_id": "synthetic-0-50ml",
            "skin_type": "oily",
            "review_ids": ["synthetic-0-0"],
        },
    }
    sample_path = tmp_path / "private-reviews.json"
    sample_path.write_text(json.dumps(reviews))
    manifest["sample_sha256"] = sha256(sample_path.read_bytes()).hexdigest()
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(json.dumps(combined))
    return sample_path, manifest_path, catalog_path


def change_manifest(path, **changes):
    data = json.loads(path.read_text())
    data.update(changes)
    path.write_text(json.dumps(data))


def model(request):
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "digest": "synthetic"}]})
    body = json.loads(request.content)
    rows = json.loads(body["messages"][1]["content"])
    findings = []
    for row in rows:
        positive, negative = row["allowed_positive_aspects"], row["allowed_negative_aspects"]
        findings.append(
            {
                "review_id": row["review_id"],
                "positive_aspects": positive,
                "negative_aspects": negative,
                "explicit_skin_types": row["explicit_skin_types"],
                "sentiment": "positive" if positive else "negative" if negative else "unknown",
            }
        )
    return httpx.Response(
        200,
        json={
            "done": True,
            "message": {"content": json.dumps({"findings": findings})},
            "prompt_eval_count": 100,
            "eval_count": 100,
        },
    )


def test_private_release_executes_checks_and_exports_no_text(tmp_path):
    paths = inputs(tmp_path)
    report = verify_review_release(*paths, transport=httpx.MockTransport(model), check_ui=True)
    assert report["checks_passed"]
    assert len(report["products"]) == 4
    assert all(p["unique"] == p["analyzed"] == 5 for p in report["products"])
    assert all(p["warm_attempts"] == 0 and p["warm_cache_hits"] > 0 for p in report["products"])
    assert all(all(p["cache_invalidation"].values()) for p in report["products"])
    assert all(p["ui_checked"] for p in report["products"])
    serialized = json.dumps(report)
    assert "Synthetic 0-0. It is lightweight." not in serialized
    assert '"text"' not in serialized and '"reviewer"' not in serialized


@pytest.mark.parametrize(
    "mode",
    [
        "scope",
        "redistribution",
        "synthetic",
        "hash",
        "complaint",
        "mapping",
        "empty",
        "duplicate",
        "metadata",
    ],
)
def test_invalid_release_input_fails_before_model(tmp_path, mode):
    paths = inputs(tmp_path)
    sample_path, manifest_path, _ = paths
    manifest = json.loads(manifest_path.read_text())
    if mode == "scope":
        manifest["authorization"]["scope"] = "public"
    elif mode == "redistribution":
        manifest["authorization"]["redistribution_allowed"] = True
    elif mode == "synthetic":
        manifest["evidence_kind"] = "synthetic"
    elif mode == "hash":
        manifest["sample_sha256"] = "0" * 64
    elif mode == "complaint":
        manifest["aspects"] = [a for a in manifest["aspects"] if a["polarity"] != "negative"]
    elif mode == "mapping":
        manifest["source_variants"][0]["source_variant_id"] = "wrong-pack"
    elif mode == "metadata":
        manifest["records"][0]["text_sha256"] = "0" * 64
    else:
        data = json.loads(sample_path.read_text())
        if mode == "empty":
            data["reviews"] = []
        else:
            data["reviews"][1]["text"] = data["reviews"][0]["text"]
        sample_path.write_text(json.dumps(data))
        manifest["sample_sha256"] = sha256(sample_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))

    def forbidden(request):
        raise AssertionError("Invalid evidence must not reach the model.")

    with pytest.raises(ValueError):
        verify_review_release(*paths, transport=httpx.MockTransport(forbidden))


@pytest.mark.parametrize("mode", ["unavailable", "missing_complaint", "partial"])
def test_model_failure_or_missing_finding_cannot_pass_release(tmp_path, mode):
    def handler(request):
        if request.url.path == "/api/tags":
            return model(request)
        if mode == "unavailable":
            return httpx.Response(503)
        result = model(request).json()
        payload = json.loads(result["message"]["content"])
        if mode == "partial":
            payload["findings"].pop()
        else:
            for row in payload["findings"]:
                if row["negative_aspects"]:
                    row.update(negative_aspects=[], sentiment="unknown")
        result["message"]["content"] = json.dumps(payload)
        return httpx.Response(200, json=result)

    report = verify_review_release(*inputs(tmp_path), transport=httpx.MockTransport(handler))
    assert not report["checks_passed"]


def test_multiple_sources_report_one_reconciled_product(tmp_path):
    database, cat = setup_database(tmp_path)
    data = sample()
    second = {
        **data["source_aggregates"][0],
        "source_id": "second-source",
        "source_reference": "https://example.test/second",
        "source_total_count": None,
    }
    data["source_aggregates"].append(second)
    data["reviews"][1].update(
        source_id=second["source_id"], source_reference=second["source_reference"]
    )
    report = import_review_sample(write_sample(tmp_path, data), database, cat)
    assert report.status == "committed"
    assert len(report.products) == 1
    assert report.products[0].collected_count == report.collected_count == 2
    assert report.products[0].unique_count == report.unique_count == 2
    assert report.products[0].source_total_count is None


def test_cli_failure_does_not_expose_paths_or_validation_input(tmp_path, capsys):
    private_path = tmp_path / "private-reviewer-sentinel.json"
    private_path.write_text('{"text":"private excerpt sentinel","reviewer":"private name"}')
    assert main([str(private_path)]) == 1
    output = capsys.readouterr().out
    assert json.loads(output)["status"] == "invalid_evidence"
    assert "sentinel" not in output and "private name" not in output


def test_known_source_totals_are_combined_without_repeating_sample_counts(tmp_path):
    database, cat = setup_database(tmp_path)
    data = sample()
    second = {
        **data["source_aggregates"][0],
        "source_id": "second-source",
        "source_reference": "https://example.test/second",
        "source_total_count": 7,
    }
    data["source_aggregates"].append(second)
    data["reviews"][1].update(
        source_id=second["source_id"], source_reference=second["source_reference"]
    )
    report = import_review_sample(write_sample(tmp_path, data), database, cat)
    assert len(report.products) == 1
    assert report.source_total_count == report.products[0].source_total_count == 11
    assert report.unprocessed_count == report.products[0].unprocessed_count == 9
    assert report.products[0].collected_count == report.collected_count == 2
