"""The one way to start Chromium here, shared by the smoke check and `scripts/screenshot`.

On NixOS a plain `p.chromium.launch()` stops with Playwright's "run `playwright install`"
banner: the browsers come from nixpkgs (flake.nix), not Playwright's own download.
"""

import os
from importlib.metadata import version

from playwright.sync_api import Browser, Playwright


def launch_chromium(p: Playwright) -> Browser:
    # Full Chromium in headless mode: the flake ships nixpkgs' Chromium-only browser set,
    # which has no separate headless shell.
    return p.chromium.launch(channel="chromium")


def playwright_mismatch() -> str | None:
    """The browsers come from nixpkgs (flake.nix), the Python package from uv; they only work
    together at the version nixpkgs pairs them at. Without this, a nixpkgs bump surfaces as
    Playwright's misleading "run `playwright install`" error."""
    nixpkgs = os.environ.get("BEARS_DEV_PLAYWRIGHT_VERSION")
    installed = version("playwright")
    if nixpkgs is None:
        return "BEARS_DEV_PLAYWRIGHT_VERSION is unset; run inside the dev shell (`nix develop`)"
    if installed != nixpkgs:
        return (
            f"nixpkgs ships playwright {nixpkgs} but pyproject.toml pins {installed}: "
            f"change the pin to playwright=={nixpkgs} and run `uv sync`"
        )
    return None
