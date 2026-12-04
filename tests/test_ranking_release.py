"""Read-only release replay of fixed public examples, using synthetic test data."""

import json

from test_ranking_eligibility import NOW
from test_ranking_scores import snapshot

from repositories.catalog import CatalogRepository, migrate


def test_release_replay_is_reproducible_readonly_and_honest_about_pending_gates(tmp_path):
    from scripts.verify_ranking_release import verify_ranking_release

    path = tmp_path / "catalog.db"
    migrate(path)
    CatalogRepository(path).save(snapshot())
    before = path.read_bytes()
    result = verify_ranking_release(path, now=NOW)
    assert result == verify_ranking_release(path, now=NOW)
    assert result["checks_passed"]
    assert not result["release_certified"]
    assert len(result["cases"]) == 4
    assert result["cases"][0]["shortlist_count"] == 1
    assert result["cases"][1]["shortlist_count"] == 0
    assert path.read_bytes() == before
    assert not any(word in json.dumps(result) for word in ("budget", "skin_type", "exclusions"))


def test_release_verifier_fails_closed_and_does_not_echo_path(tmp_path, capsys):
    from scripts.verify_ranking_release import main

    path = tmp_path / "PRIVATE_SENTINEL.db"
    assert main([str(path)]) == 1
    output = capsys.readouterr().out
    assert "PRIVATE_SENTINEL" not in output
    assert not json.loads(output)["checks_passed"]
    assert not path.exists()
