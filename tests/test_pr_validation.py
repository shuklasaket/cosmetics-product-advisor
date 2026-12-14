"""Regression cases split by responsibility; shared fixtures retain one definition."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_pr import BRANCH as BRANCH
from test_pr import ROOT as ROOT
from test_pr import TITLE as TITLE
from test_pr import completed_description as completed_description
from test_pr import story_description as story_description

from scripts import check_pr as pr_checks
from scripts.check_docs import strip_html_comments
from scripts.check_pr import check_pull_request, main


@pytest.mark.parametrize("output,returncode", [("secret remote error", 1), ("not json", 0)])
def test_live_lookup_fails_closed_without_exposing_remote_payloads(
    monkeypatch: pytest.MonkeyPatch, output: str, returncode: int, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args[0], returncode, output, output),
    )
    monkeypatch.setattr(
        pr_checks, "public_story_issue", lambda number: (_ for _ in ()).throw(OSError())
    )
    errors = pr_checks.verify_story_issue("feat/prd-01-us-042-search", tmp_path)
    assert errors
    assert output not in " ".join(errors)


def test_live_lookup_timeout_is_a_sanitized_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def timeout(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, 30, output="private remote response")

    monkeypatch.setattr(subprocess, "run", timeout)
    monkeypatch.setattr(
        pr_checks, "public_story_issue", lambda number: (_ for _ in ()).throw(OSError())
    )
    errors = pr_checks.verify_story_issue("feat/prd-01-us-042-search", tmp_path)
    assert errors
    assert "private remote response" not in " ".join(errors)


def test_cli_runs_live_verification_only_when_requested(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    story_description: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    body_file = tmp_path / "body.md"
    body_file.write_text(story_description)
    monkeypatch.setattr(pr_checks, "__file__", str(tmp_path / "scripts/check_pr.py"))
    arguments = [
        "check_pr",
        "--branch",
        "feat/prd-01-us-042-search",
        "--title",
        "feat(US-042): add search",
        "--body-file",
        str(body_file),
    ]

    def inaccessible_issue(
        command: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 1, "", "not found")

    monkeypatch.setattr(subprocess, "run", inaccessible_issue)
    monkeypatch.setattr(
        pr_checks, "public_story_issue", lambda number: (_ for _ in ()).throw(OSError())
    )
    monkeypatch.setattr(sys, "argv", arguments)
    assert main() == 0
    assert "Offline metadata only" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", [*arguments, "--verify-issue"])
    assert main() == 1
    assert "Could not read the story issue" in capsys.readouterr().out


def test_verified_dependabot_event_does_not_require_a_story(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repository = {"full_name": "shuklasaket/cosmetics-product-advisor"}
    event = {
        "repository": repository,
        "pull_request": {
            "head": {"ref": "dependabot/github_actions/example-1.2.3", "repo": repository},
            "title": "chore(deps): update action",
            "body": "Generated dependency update.",
            "user": {"login": "dependabot[bot]", "type": "Bot"},
        },
    }
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event))
    monkeypatch.setattr(sys, "argv", ["check_pr", "--event", str(path), "--verify-issue"])
    assert main() == 0


@pytest.mark.parametrize(
    "branch",
    [
        "feat/catalog-search",
        "feat/prd-00-us-001-search",
        "feat/prd-01-us-000-search",
        "feat/prd-01-us-0001-search",
        "feat/prd-01-us-001-Search",
        "chore/repo-snake_case",
        "chore/repo-double--hyphen",
        "chore/repo-" + "a" * 100,
    ],
)
def test_invalid_branch_conventions_block_merge(branch: str, completed_description: str) -> None:
    errors = check_pull_request(branch, TITLE, completed_description, ROOT)
    assert any("branch format" in error for error in errors)


def test_title_scope_must_match_the_branch(completed_description: str) -> None:
    errors = check_pull_request(
        BRANCH, "feat(US-001): unrelated scope", completed_description, ROOT
    )
    assert any("PR title matching" in error for error in errors)


def test_untouched_template_and_hidden_metadata_do_not_pass(completed_description: str) -> None:
    template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    visible = strip_html_comments(completed_description)
    hidden = f"<!--\n{visible}\n-->\n```md\n{visible}\n```"

    assert check_pull_request(BRANCH, TITLE, template, ROOT)
    assert check_pull_request(BRANCH, TITLE, hidden, ROOT)


@pytest.mark.parametrize(
    "before,after",
    [
        ("- [x] I reviewed", "- [ ] I reviewed"),
        ("UI evidence: N/A — application screens do not change.", "UI evidence: N/A"),
        ("Checks: make check — passed using synthetic policy fixtures.", "Checks: TBD"),
        (
            "Artifact updates: Workflow docs and metadata checks; other artifacts unaffected.",
            "Artifact updates:",
        ),
    ],
)
def test_incomplete_evidence_is_rejected(
    before: str, after: str, completed_description: str
) -> None:
    assert check_pull_request(BRANCH, TITLE, completed_description.replace(before, after), ROOT)


@pytest.mark.parametrize(
    "author,author_type,same_repository,allowed",
    [
        ("dependabot[bot]", "Bot", True, True),
        ("maintainer", "User", True, False),
        ("dependabot[bot]", "User", True, False),
        ("dependabot[bot]", "Bot", False, False),
    ],
)
def test_dependabot_exception_cannot_be_claimed_by_a_human_or_fork(
    author: str, author_type: str, same_repository: bool, allowed: bool
) -> None:
    errors = check_pull_request(
        "dependabot/github_actions/example-1.2.3",
        "chore(deps): update action",
        "Generated dependency update.",
        ROOT,
        author=author,
        author_type=author_type,
        same_repository=same_repository,
    )
    assert (errors == []) is allowed


def test_edited_event_uses_metadata_as_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, completed_description: str
) -> None:
    repository = {"full_name": "example/synthetic-repository"}
    marker = tmp_path / "must-not-be-executed"
    body = completed_description.replace(
        "Merge-gate behavior", f"$(touch {marker}) Merge-gate behavior"
    )
    event = {
        "action": "edited",
        "repository": repository,
        "pull_request": {
            "head": {"ref": BRANCH, "repo": repository},
            "title": TITLE,
            "body": body,
            "user": {"login": "maintainer", "type": "User"},
        },
    }
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check_pr", "--event", str(path)])

    assert main() == 0
    assert not marker.exists()

    changed_event = json.loads(path.read_text(encoding="utf-8"))
    changed_event["pull_request"]["body"] = "Required metadata removed after opening the PR."
    path.write_text(json.dumps(changed_event), encoding="utf-8")
    assert main() == 1
