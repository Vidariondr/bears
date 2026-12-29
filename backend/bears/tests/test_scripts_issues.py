"""scripts/issues: what's pending on GitHub Issues, one line each. Run against a scratch git
repo with `BEARS_ISSUES_JSON` standing in for `gh issue list --json` (no network, no sign-in)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "issues"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="jq is in the dev shell")


def _issue(number: int, title: str, *labels: str, state: str = "OPEN", body: str = "") -> dict:
    return {
        "number": number,
        "title": title,
        "state": state,
        "labels": [{"name": name} for name in labels],
        "body": body,
    }


def _run(tmp_path: Path, issues: list[dict], *args: str) -> list[str]:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, env=ENV, check=True)
    listed = tmp_path / "issues.json"
    listed.write_text(json.dumps(issues))
    result = subprocess.run(
        [str(SCRIPT), *args],
        cwd=tmp_path,
        env=ENV | {"BEARS_ISSUES_JSON": str(listed)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_each_issue_shows_its_state_label_blockers_and_area(tmp_path):
    lines = _run(
        tmp_path,
        [
            _issue(14, "Built, not yet tried", "manual-check-pending", "bug", "importer"),
            _issue(12, "Ready", "ready-for-agent", "enhancement", "library"),
            _issue(13, "Waits on 12", "ready-for-agent", body="Blocked by: #12\n\nText"),
            _issue(15, "Untriaged"),
        ],
    )

    assert lines == [
        "#12 | ready-for-agent | none | Ready [library]",
        "#13 | ready-for-agent | blocked by #12 | Waits on 12",
        "#14 | manual-check-pending | none | Built, not yet tried [importer]",
        "#15 | ? | none | Untriaged",
    ]


def test_a_blocked_by_line_naming_only_closed_issues_is_stale(tmp_path):
    # The default listing holds open issues only: #3 isn't in it, so it's closed.
    lines = _run(tmp_path, [_issue(4, "Old blocker", "needs-triage", body="**Blocked by:** #3")])

    assert lines == ["#4 | needs-triage | none (stale Blocked by line) | Old blocker"]


def test_all_shows_closed_issues_too(tmp_path):
    lines = _run(
        tmp_path,
        [
            _issue(1, "Done", state="CLOSED"),
            _issue(2, "Not planned", "wontfix", state="CLOSED"),
            _issue(3, "Waits on a closed one", "needs-info", body="Blocked by: #1, #2"),
        ],
        "--all",
    )

    assert lines == [
        "#1 | closed | none | Done",
        "#2 | wontfix | none | Not planned",
        "#3 | needs-info | none (stale Blocked by line) | Waits on a closed one",
    ]


def test_a_spec_not_yet_resolved_is_listed_after_the_issues(tmp_path):
    specs = tmp_path / "docs" / "specs"
    specs.mkdir(parents=True)
    (specs / "done.md").write_text("# Spec: Done\n\nStatus: resolved\n")
    (specs / "open.md").write_text("# Spec: Open\n\n**Status:** ready-for-agent\n")
    (specs / "x-map.md").write_text("# A map, no status\n")

    lines = _run(tmp_path, [_issue(1, "One", "needs-triage")])

    assert lines == [
        "#1 | needs-triage | none | One",
        "docs/specs/open.md | ready-for-agent | none | Spec: Open",
    ]
