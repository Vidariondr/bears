"""The rules .github/ is written to (going-public issues 06, 11, 17), which only GitHub runs."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
GITHUB = ROOT / ".github"
WORKFLOWS = sorted((GITHUB / "workflows").glob("*.yml"))


def _load(path: Path) -> dict:
    data = yaml.safe_load(path.read_text())
    # YAML 1.1 reads a bare `on:` key as True.
    if True in data:
        data["on"] = data.pop(True)
    return data


def _steps(path: Path) -> list[dict]:
    data = _load(path)
    if "runs" in data:
        return data["runs"]["steps"]
    return [step for job in data["jobs"].values() for step in job.get("steps", [])]


def test_every_action_is_pinned_to_a_full_commit_sha_with_its_version() -> None:
    files = WORKFLOWS + sorted((GITHUB / "actions").glob("*/action.yml"))
    assert files
    for path in files:
        for line in path.read_text().splitlines():
            match = re.search(r"\buses:\s*(\S+)(.*)", line)
            if not match or match.group(1).startswith("./"):
                continue
            ref = match.group(1).split("@")[-1]
            assert re.fullmatch(r"[0-9a-f]{40}", ref), f"{path.name}: {line.strip()}"
            assert re.fullmatch(r"\s*# v\d+(\.\d+)*", match.group(2)), (
                f"{path.name}: {line.strip()} has no `# vX.Y.Z` comment"
            )


def test_every_workflow_defaults_to_read_only_contents() -> None:
    assert WORKFLOWS
    for path in WORKFLOWS:
        assert _load(path)["permissions"] == {"contents": "read"}, path.name


def test_only_the_labeler_runs_on_pull_request_target_and_it_never_runs_pr_code() -> None:
    targets = [path.name for path in WORKFLOWS if "pull_request_target" in _load(path)["on"]]
    assert targets == ["labeler.yml"]

    steps = _steps(GITHUB / "workflows" / "labeler.yml")
    assert all("run" not in step for step in steps)
    assert [step["uses"].split("@")[0] for step in steps] == ["actions/labeler"]


def test_ci_runs_every_check_part_on_prs_and_main_and_gates_the_image_on_them() -> None:
    ci = _load(GITHUB / "workflows" / "ci.yml")
    assert "pull_request" in ci["on"]
    assert ci["on"]["push"]["branches"] == ["main"]

    for part in ("fast", "pytest", "smoke"):
        runs = [step.get("run", "") for step in ci["jobs"][part]["steps"]]
        assert f"nix develop --quiet -c scripts/check {part}" in runs
    assert set(ci["jobs"]["image"]["needs"]) == {"fast", "pytest", "smoke", "release-check"}


def test_tooling_changes_are_labelled() -> None:
    config = yaml.safe_load((GITHUB / "labeler.yml").read_text())
    globs = config["touches-tooling"][0]["changed-files"][0]["any-glob-to-any-file"]
    for decided in (
        ".githooks/**",
        ".claude/**",
        "CLAUDE.md",
        "docs/agents/**",
        "flake.nix",
        "flake.lock",
        "scripts/**",
        "Dockerfile",
        "docker-entrypoint.sh",
        ".github/**",
        "uv.lock",
        "frontend/pnpm-lock.yaml",
    ):
        assert decided in globs


def test_dependabot_watches_every_ecosystem_with_a_week_of_cooldown() -> None:
    updates = yaml.safe_load((GITHUB / "dependabot.yml").read_text())["updates"]
    by_ecosystem = {u["package-ecosystem"]: u for u in updates}

    assert set(by_ecosystem) == {"uv", "npm", "github-actions", "docker", "nix"}
    assert by_ecosystem["npm"]["directory"] == "/frontend"
    # The composite actions' pins too, not only the workflows'.
    assert by_ecosystem["github-actions"]["directories"] == ["/", "/.github/actions/*"]
    assert by_ecosystem["nix"]["schedule"]["interval"] == "monthly"
    for name in ("uv", "npm", "github-actions", "docker"):
        update = by_ecosystem[name]
        assert update["schedule"]["interval"] == "weekly"
        assert update["cooldown"]["default-days"] == 7
        assert [g["update-types"] for g in update["groups"].values()] == [["minor", "patch"]]


def test_dependabot_leaves_what_moves_with_the_flake_alone() -> None:
    """playwright follows nixpkgs' (the smoke check refuses a mismatch), the uv-build range the dev
    shell's uv, and node's major its nodejs_*: a Dependabot bump of any alone can't pass."""
    updates = yaml.safe_load((GITHUB / "dependabot.yml").read_text())["updates"]
    by_ecosystem = {u["package-ecosystem"]: u for u in updates}

    assert {"dependency-name": "playwright"} in by_ecosystem["uv"]["ignore"]
    assert {"dependency-name": "uv-build"} in by_ecosystem["uv"]["ignore"]
    assert {
        "dependency-name": "node",
        "update-types": ["version-update:semver-major"],
    } in by_ecosystem["docker"]["ignore"]


def test_the_frontend_stage_builds_on_the_builders_own_platform() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert re.search(r"^FROM --platform=\$BUILDPLATFORM \S+ AS frontend-build$", dockerfile, re.M)
