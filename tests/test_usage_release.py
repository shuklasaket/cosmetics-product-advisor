"""US-100 pack executes required scenarios and rejects a failing oracle."""

import json

from scripts.verify_usage_release import verify_usage_release


def test_seven_scenarios_boundaries_ab_and_redaction():
    report = verify_usage_release()
    assert report["checks_passed"]
    assert len(report["cases"]) == 7 and all(c["passed"] for c in report["cases"])
    assert len(report["boundaries"]) >= 10 and all(c["passed"] for c in report["boundaries"])
    assert report["ab"]["critical_findings_preserved"]
    assert report["ab"]["eligibility_and_scores_preserved"]
    assert report["ab"]["B"]["totals"]["model_calls"] == 1
    assert report["evidence_type"] == "synthetic" and not report["live_model"]
    for forbidden in ('"requirements"', '"exclusions"', '"text"', '"payload"', '"budget_inr"'):
        assert forbidden not in json.dumps(report)


def test_changed_expected_outcome_fails_pack(tmp_path, monkeypatch):
    import scripts.verify_usage_release as replay

    data = json.loads(replay.FIXTURE.read_text())
    data["profiles"][0]["expected_count"] = 99
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(replay, "FIXTURE", path)
    report = replay.verify_usage_release()
    assert not report["checks_passed"] and not report["cases"][0]["passed"]


def test_cli_failure_is_sanitized(monkeypatch, capsys):
    import scripts.verify_usage_release as replay

    def fail(**kwargs):
        raise ValueError("PRIVATE_SENTINEL")

    monkeypatch.setattr(replay, "verify_usage_release", fail)
    assert replay.main([]) == 1
    output = capsys.readouterr().out
    assert "PRIVATE_SENTINEL" not in output and not json.loads(output)["checks_passed"]
