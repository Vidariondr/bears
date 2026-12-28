"""The README's quick start stays a copy of the reference files (launch 12; going-public 12): its
compose snippet is a subset of `docker-compose.yml` and its `.env` names only keys
`.env.example` has."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.docs


def _blocks(language: str) -> list[str]:
    readme = (ROOT / "README.md").read_text()
    return re.findall(rf"^```{language}\n(.*?)^```", readme, flags=re.MULTILINE | re.DOTALL)


def _service(text: str) -> dict:
    return yaml.safe_load(text)["services"]["bears"]


def _targets(service: dict) -> set[str]:
    return {volume.split(":")[1] for volume in service["volumes"]}


def _env_keys(text: str) -> set[str]:
    return {
        line.split("=", 1)[0].strip()
        for line in text.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }


def _readme_service() -> dict:
    (snippet,) = [block for block in _blocks("yaml") if "bears:" in block]
    return _service(snippet)


def test_the_readme_compose_snippet_is_part_of_docker_compose() -> None:
    readme = _readme_service()
    reference = _service((ROOT / "docker-compose.yml").read_text())

    assert readme["image"] == reference["image"]
    assert _targets(readme) <= _targets(reference)
    assert set(readme["ports"]) <= set(reference["ports"])
    assert set(readme["environment"]) <= set(reference["environment"])


def test_the_readme_env_names_only_keys_env_example_has() -> None:
    (env,) = [block for block in _blocks("sh") if "BEARS_NAVIDROME_PASSWORD=" in block]
    example = _env_keys((ROOT / ".env.example").read_text())

    keys = _env_keys(env)
    assert keys
    assert keys <= example, f"not in .env.example: {sorted(keys - example)}"


def test_the_readme_snippet_takes_every_secret_from_env() -> None:
    """A secret in the snippet is an interpolation from .env, never a value written in."""
    environment = _readme_service()["environment"]
    example = _env_keys((ROOT / ".env.example").read_text())

    for name in example & set(environment):
        assert environment[name].startswith(f"${{{name}:"), name
