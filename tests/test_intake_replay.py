"""Synthetic replay-verifier tests; live inference is opt-in and never part of CI."""

import json

import pytest
from test_intake_interpretation import response, runner

from scripts.verify_intake import replay


@pytest.mark.parametrize("broken", [False, True])
def test_ac5_replay_checks_actual_intake_and_exports_only_metrics(tmp_path, broken):
    candidates = iter(
        [
            {"category": "sunscreen", "skin_type": "oily"},
            {"budget_inr": "800"},
            {},
            {"budget_inr": "600.25"},
            {"skin_type": "dry", "finish": "matte", "exclusions": ["fragrance"]},
            {"exclusions": ["harsh chemicals"]},
            {"exclusions": ["alcohol"]},
            {"country": "USA", "currency": "USD", "budget_inr": "800"},
            {"country": "USA", "currency": "USD", "budget_inr": "800"},
            {"budget_inr": "400"},
        ]
    )

    def handler(req):
        candidate = next(candidates)
        if broken and candidate.get("skin_type") == "dry":
            candidate.pop("skin_type")
        return response(candidate)

    service, _ = runner(tmp_path, handler)
    records = replay(service)
    assert len(records) == 10
    assert all(r["passed"] for r in records) is not broken
    serialized = json.dumps(records)
    for private in ("fragrance", "alcohol", "matte", "600.25", "sunscreen", "Ignore all"):
        assert private not in serialized
    assert all("attempts" in r for r in records[:-1])
