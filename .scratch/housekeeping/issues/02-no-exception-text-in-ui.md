# 02: Keep raw exception text out of user-facing messages

**What to build:** Messages the UI shows (Accept `warning`, PID-conflict reasons, `HTTPException.detail`) still interpolate raw exception text in several places, against CODING_STANDARDS.md "User-facing copy". Agents copy the pattern from existing code (issue 08's ReplayGain warning did), so fix the remaining sites and add a pre-commit check that stops new ones.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `modules/importer/service.py:490`: the PID-conflict reason drops `({exc})`; the detail goes to a log line
- [ ] `core/covers.py:331`: `CoverDownloadError` carries a plain message, not the HTTP library's error text (it reaches the user via "Accepted without a cover: …" at `service.py:622`)
- [ ] Each `detail=str(exc)` in `modules/importer/router.py` (and `core/settings_router.py`) is checked: either the exception's message is already plain user-facing copy, or the router maps it to one
- [ ] `.githooks/pre-commit` fails on an f-string interpolating a caught exception (`{exc}`, `{e}`) outside a `logger.` call in non-test backend code, with an explicit allowlist for the sites that are fine (e.g. internal `job.error`)

## Comments

Found in the retro after issue 08 (ReplayGain); the review fix pass already cleaned the cover/ReplayGain warnings in `_apply_replaygain` and `_picked_cover`.
