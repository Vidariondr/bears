"""The image's build tools come in at a pinned version (Dependabot bumps them), never `latest`,
so a release rebuilt later is built the same way."""

import re
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parents[3] / "Dockerfile"


def test_every_image_the_dockerfile_copies_from_is_pinned_to_a_version():
    images = dict(re.findall(r"--from=([^\s:]+):(\S+)", DOCKERFILE.read_text()))

    assert set(images) >= {"ghcr.io/astral-sh/uv", "denoland/deno"}
    for image, tag in images.items():
        assert re.search(r"\d+\.\d+\.\d+", tag), f"{image}:{tag} isn't pinned to a version"
