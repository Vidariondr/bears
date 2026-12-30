"""`BEARS_PORT` (#37): the port Bears serves on inside its container. Its default is the one the
image exposes and every published compose block maps, so a stranger's copy-paste reaches it."""

import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from bears.config import Settings, check_environment

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = Settings.model_fields["port"].default


def test_the_port_is_read_from_bears_port(monkeypatch):
    monkeypatch.setenv("BEARS_PORT", "8123")

    assert Settings(_env_file=None).port == 8123


def test_bears_port_is_a_known_setting():
    check = check_environment(["BEARS_PORT"], Settings(_env_file=None, port=8123))

    assert check.warnings == []


@pytest.mark.parametrize("value", ["0", "65536", "http", "-1"])
def test_a_port_out_of_range_refuses_start(monkeypatch, value):
    monkeypatch.setenv("BEARS_PORT", value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_the_default_is_not_8000():
    assert DEFAULT == 4545


@pytest.mark.docs
def test_the_image_exposes_the_default_port():
    exposed = re.findall(r"^EXPOSE (\d+)$", (ROOT / "Dockerfile").read_text(), re.M)

    assert exposed == [str(DEFAULT)]


@pytest.mark.docs
@pytest.mark.parametrize("source", ["docker-compose.yml", "README.md"])
def test_every_published_compose_block_maps_the_default_port(source):
    text = (ROOT / source).read_text()
    if source == "README.md":
        blocks = re.findall(r"^```yaml\n(.*?)^```", text, re.M | re.S)
        (text,) = [block for block in blocks if "bears:" in block]
    ports = yaml.safe_load(text)["services"]["bears"]["ports"]

    assert [p.rsplit(":", 1)[1] for p in ports] == [str(DEFAULT)]


@pytest.mark.docs
def test_no_user_facing_text_still_names_the_old_port():
    for source in ("README.md", "docker-compose.yml", "docs/install.md", "SECURITY.md"):
        path = ROOT / source
        if path.exists():
            assert not re.search(r"\b8000\b", path.read_text()), f"{source} names port 8000"
