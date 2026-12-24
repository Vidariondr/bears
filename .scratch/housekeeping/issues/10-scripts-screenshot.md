# 10: `scripts/screenshot` captures pages of a running app

**What's wrong:** to check a UI change by eye, an agent writes its own Playwright script each
time. On 2026-12-24 (the Discovery Search prototype) the first attempt failed because on NixOS
the browser must be launched as the smoke check does
(`backend/bears/tests/smoke/__main__.py:132`):

```python
browser = p.chromium.launch(channel="chromium")
```

A plain `p.chromium.launch()` stops with Playwright's "playwright install" banner. The working
script took a scratch file, `PYTHONPATH=backend uv run python` inside `nix develop`, and a fixed
2.5 s wait per page.

Asked for by the user on 2026-12-24 (retro).

**Blocked by:** None (pairs with housekeeping 09, `scripts/dev`, which starts the app to point
it at)

**Category:** enhancement

**Status:** needs-triage

To settle at triage:

- Shape: `scripts/screenshot [--base http://localhost:5173] [--out DIR] [--width 1400]
  PATH...`, one PNG per path (named from the path), then every console error and page error
  per path, exit non-zero if any. Re-enters the dev shell itself.
- Waiting: network idle with a cap, rather than a fixed sleep.
- Share the browser launch with the smoke check (one helper both import) so the NixOS detail
  lives in one place.
- Default `--out`: a gitignored folder, or required, so screenshots never land in a commit.
- A phone width option (`md`, 768px, is where the side rail becomes the top bar).
