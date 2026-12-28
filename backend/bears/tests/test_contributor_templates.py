"""The contributor-facing templates under .github/ (launch 13; going-public issues 04, 11, 17)."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
GITHUB = ROOT / ".github"

pytestmark = pytest.mark.docs


def test_the_pr_template_tooling_checkbox_names_every_path_the_labeler_flags() -> None:
    """A contributor ticks the box for the same files that get the `touches-tooling` label, so the
    two lists can't drift apart."""
    labeler = yaml.safe_load((GITHUB / "labeler.yml").read_text())
    (rule,) = labeler["touches-tooling"]
    globs = rule["changed-files"][0]["any-glob-to-any-file"]
    template = (GITHUB / "pull_request_template.md").read_text()

    tooling_line = next(
        line for line in template.splitlines() if line.startswith("- [ ]") and "tooling" in line
    )
    missing = [g for g in globs if f"`{g.removesuffix('**')}`" not in tooling_line]
    assert not missing, f"the PR template's tooling checkbox doesn't name {missing}"


def test_the_issue_chooser_allows_blank_issues_and_links_discussions_and_security() -> None:
    config = yaml.safe_load((GITHUB / "ISSUE_TEMPLATE" / "config.yml").read_text())
    assert config["blank_issues_enabled"] is True
    urls = [link["url"] for link in config["contact_links"]]
    assert any(url.endswith("/discussions") for url in urls)
    assert any(url.endswith("/security/advisories/new") for url in urls)


@pytest.mark.parametrize("form", ["bug.yml", "feature-idea.yml"])
def test_each_issue_form_has_a_name_and_a_required_field(form: str) -> None:
    data = yaml.safe_load((GITHUB / "ISSUE_TEMPLATE" / form).read_text())
    assert data["name"] and data["description"]
    assert any(item.get("validations", {}).get("required") for item in data["body"])
