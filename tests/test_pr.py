"""Merge-gate regressions using synthetic PRDs and issue metadata."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts import check_pr as pr_checks
from scripts.check_pr import check_pull_request

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "chore/repo-branch-and-pr-standards"
TITLE = "chore(repo): enforce branch and pull request standards"


@pytest.fixture
def completed_description() -> str:
    body = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    entries = {
        "PRD": "N/A — repository workflow maintenance only.",
        "User story": "N/A — no product story is implemented.",
        "Included": "Branch naming and required PR metadata validation.",
        "Excluded": "Product features and new story records.",
        "Artifact updates": "Workflow docs and metadata checks; other artifacts unaffected.",
        "Checks": "make check — passed using synthetic policy fixtures.",
        "Acceptance criteria": "Valid PRs pass; incomplete or mismatched metadata fails.",
        "UI evidence": "N/A — application screens do not change.",
        "Impact": "Merge-gate behavior changes; no product or personal data changes.",
        "Rollout": "Merge the reviewed PR and use the updated template.",
        "Rollback": "Revert the policy change through another reviewed PR.",
    }
    for field, value in entries.items():
        body = body.replace(f"\n{field}:\n", f"\n{field}: {value}\n")
    return body.replace(
        "<!-- Explain the problem, resulting behavior, and why this approach fits. -->",
        "Require traceable PRs because undocumented changes are difficult to review.",
    ).replace("- [ ]", "- [x]")


def test_completed_repository_template_passes(completed_description: str) -> None:
    assert check_pull_request(BRANCH, TITLE, completed_description, ROOT) == []


def test_evidence_can_discuss_placeholder_handling(completed_description: str) -> None:
    body = completed_description.replace(
        "Require traceable PRs because undocumented changes are difficult to review.",
        "Reject the literal placeholder `TBD` in empty fields; preserve substantive evidence.",
    )

    assert check_pull_request(BRANCH, TITLE, body, ROOT) == []


@pytest.fixture
def story_description(tmp_path: Path, completed_description: str) -> str:
    requirements = tmp_path / "docs/requirements"
    requirements.mkdir(parents=True)
    (requirements / "01-synthetic-prd.md").write_text("# Synthetic reference stub\n")
    return (
        completed_description.replace(
            "PRD: N/A — repository workflow maintenance only.",
            "PRD: [PRD-01](docs/requirements/01-synthetic-prd.md)",
        )
        .replace(
            "User story: N/A — no product story is implemented.",
            "User story: [US-042](https://github.com/shuklasaket/cosmetics-product-advisor/issues/42)",
        )
        .replace("Related issue: N/A", "Related issue: Closes #42")
    )


@pytest.mark.parametrize("number", [42, 1000])
@pytest.mark.parametrize("action", ["Closes", "Refs"])
def test_story_issue_links_pass_without_a_duplicate_markdown_record(
    number: int, action: str, tmp_path: Path, story_description: str
) -> None:
    story = str(number).zfill(3)
    body = (
        story_description.replace("US-042", f"US-{story}")
        .replace("/issues/42", f"/issues/{number}")
        .replace("Closes #42", f"{action} #{number}")
    )
    assert not check_pull_request(
        f"feat/prd-01-us-{story}-search", f"feat(US-{story}): add search", body, tmp_path
    )


@pytest.mark.parametrize(
    "target",
    [
        "https://github.com/another-owner/cosmetics-product-advisor/issues/42",
        "https://github.com/shuklasaket/cosmetics-product-advisor/issues/43",
        "https://github.com/shuklasaket/cosmetics-product-advisor/pull/42",
        "https://github.com/shuklasaket/cosmetics-product-advisor/issues/042",
        "https://github.com/shuklasaket/cosmetics-product-advisor/issues/42?other=1",
        "https://github.com/shuklasaket/cosmetics-product-advisor/issues/42#issuecomment-1",
        "http://github.com/shuklasaket/cosmetics-product-advisor/issues/42",
        "US-042-synthetic-reference.md",
    ],
)
def test_story_links_require_the_matching_canonical_repository_issue(
    target: str, tmp_path: Path, story_description: str
) -> None:
    (tmp_path / "US-042-synthetic-reference.md").write_text("# Obsolete synthetic stub\n")
    body = story_description.replace(
        "https://github.com/shuklasaket/cosmetics-product-advisor/issues/42", target
    )
    errors = check_pull_request(
        "feat/prd-01-us-042-search", "feat(US-042): add search", body, tmp_path
    )
    assert any("GitHub issue" in error for error in errors)


def test_story_pr_still_requires_the_existing_parent_prd(
    tmp_path: Path, story_description: str
) -> None:
    (tmp_path / "docs/requirements/01-synthetic-prd.md").unlink()
    errors = check_pull_request(
        "feat/prd-01-us-042-search", "feat(US-042): add search", story_description, tmp_path
    )
    assert any("parent PRD" in error for error in errors)


def test_related_issue_must_match_the_story(tmp_path: Path, story_description: str) -> None:
    errors = check_pull_request(
        "feat/prd-01-us-042-search",
        "feat(US-042): add search",
        story_description.replace("Closes #42", "Closes #43"),
        tmp_path,
    )
    assert any("Related issue" in error for error in errors)


@pytest.fixture
def story_issue() -> dict[str, object]:
    return {
        "number": 42,
        "state": "open",
        "labels": [{"name": "type:story"}, {"name": "prd:01"}],
        "body": "### PRD\n[PRD-01](docs/requirements/01-synthetic-prd.md)",
    }


def test_live_story_metadata_matches_the_parent_prd(
    tmp_path: Path, story_description: str, story_issue: dict[str, object]
) -> None:
    assert pr_checks.check_story_issue(story_issue, "01", 42, tmp_path) == []


@pytest.mark.parametrize(
    "changed",
    [
        {"number": 43},
        {"pull_request": {}},
        {"state": "closed"},
        {"labels": []},
        {"labels": None},
        {"labels": [{"name": "type:story"}, {"name": "prd:02"}]},
        {"labels": [{"name": "type:story"}, {"name": "prd:01"}, {"name": "prd:02"}]},
        {"body": "[PRD-02](docs/requirements/02-synthetic-prd.md)"},
    ],
)
def test_invalid_live_story_metadata_cannot_pass(
    changed: dict[str, object],
    tmp_path: Path,
    story_description: str,
    story_issue: dict[str, object],
) -> None:
    assert pr_checks.check_story_issue(story_issue | changed, "01", 42, tmp_path)


def test_live_lookup_uses_the_fixed_repository_and_issue_number(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    story_description: str,
    story_issue: dict[str, object],
) -> None:
    def github_api(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert command == ["gh", "api", "repos/shuklasaket/cosmetics-product-advisor/issues/42"]
        assert kwargs.get("timeout") == 30
        return subprocess.CompletedProcess(command, 0, json.dumps(story_issue), "")

    monkeypatch.setattr(subprocess, "run", github_api)
    assert pr_checks.verify_story_issue("feat/prd-01-us-042-search", tmp_path) == []


def test_live_lookup_uses_public_fixed_endpoint_when_gh_auth_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    story_description: str,
    story_issue: dict[str, object],
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 1, "", "auth required"),
    )
    received: list[int] = []

    def public_issue(number: int) -> object:
        received.append(number)
        return story_issue

    monkeypatch.setattr(pr_checks, "public_story_issue", public_issue)
    assert pr_checks.verify_story_issue("feat/prd-01-us-042-search", tmp_path) == []
    assert received == [42]
