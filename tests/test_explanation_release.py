"""Frozen synthetic release replay; no local model in routine CI."""

from scripts.verify_explanation_release import verify_explanation_release


def test_ac5_frozen_release_matrix():
    report = verify_explanation_release()
    assert report["checks_passed"]
    assert report["release_certified"] is False
    assert report["evidence_type"] == "synthetic"
    assert [c["shortlist_count"] for c in report["cases"]] == [3, 1, 0]
    assert all(c["selection_unchanged"] and c["matching_citations"] for c in report["cases"])
    assert report["adversarial_cases"] >= 7
    assert report["live_model"] is None
