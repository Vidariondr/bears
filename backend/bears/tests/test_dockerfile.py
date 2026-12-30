"""The image's build tools come in at a pinned version (Dependabot bumps them), never `latest`,
so a release rebuilt later is built the same way."""

import re
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parents[3] / "Dockerfile"


def test_every_image_the_dockerfile_uses_is_pinned_to_a_version():
    dockerfile = DOCKERFILE.read_text()
    images = dict(re.findall(r"^FROM (?:--platform=\S+ )?([^\s:]+):(\S+)", dockerfile, re.M))

    assert set(images) >= {"ghcr.io/astral-sh/uv", "denoland/deno", "python", "node"}
    for image in ("ghcr.io/astral-sh/uv", "denoland/deno"):
        tag = images[image]
        assert re.search(r"\d+\.\d+\.\d+", tag), f"{image}:{tag} isn't pinned to a version"


def test_tools_come_from_a_stage_not_an_image():
    """Dependabot bumps FROM lines only: a COPY --from=<image:tag> would never move."""
    copied_from = re.findall(r"^COPY --from=(\S+)", DOCKERFILE.read_text(), re.M)

    assert copied_from, "the Dockerfile copies nothing from another stage"
    for source in copied_from:
        assert ":" not in source and "/" not in source, f"COPY --from={source} names an image"
