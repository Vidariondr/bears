# 15: `scripts/readme-screenshots` rewrites `library.png` on every run

**What to build:** Found by the agent in launch 01–07/11's manual test (2026-12-29, `517648d`):
a re-run of `scripts/readme-screenshots` on unchanged code rewrote `docs/images/library.png`.
The Library header's "Last scanned 19:12 · 28 added, 0 removed, 0 changed" became "Last scanned
14:22 · …", the clock at the run. `compare -metric AE` against the committed image: 375 pixels,
all in that line (the "Link all albums" button beside it shifts with the text's width).
`incoming-album-dark.png` differed by antialiasing only (AE 0.0065). So each run shows changed
images in `git status`, and the README shows whatever time the maintainer happened to run it.

Open for triage: pin the showcase's scan time (`backend/bears/tests/smoke/showcase.py`) to a
fixed made-up moment, or leave it.

**Blocked by:** None

**Status:** needs-triage

**Category:** enhancement
