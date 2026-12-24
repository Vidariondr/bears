# 09: `scripts/dev` runs the app locally against throwaway folders

**What's wrong:** CLAUDE.md's "Running locally" command fails as written. Run from the repo root,
`uv run uvicorn bears.main:app --reload --app-dir backend --port 8000` crashes at startup
(2026-12-24, the Discovery Search prototype):

```
File "backend/bears/core/db.py", line 15, in init_models
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
PermissionError: [Errno 13] Permission denied: '/app'
```

The defaults in `backend/bears/config.py` are the Docker image's paths:

```python
import_dir: Path = Path("/data/import")
library_dir: Path = Path("/data/library")
downloads_dir: Path = Path("/data/downloads")
db_path: Path = Path("/app/state/bears.db")
```

`.env` sets none of `BEARS_IMPORT_DIR`, `BEARS_LIBRARY_DIR`, `BEARS_DOWNLOADS_DIR` or
`BEARS_DB_PATH`, and `.env.example` doesn't name them. Finding the setting took the agent 6
calls (the settings class lives in `bears/config.py`, not under `core/`), and then a hand-written
wrapper that exported four paths under the scratchpad and ran `alembic upgrade head` first.

Asked for by the user on 2026-12-24 (retro).

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

To settle at triage:

- `scripts/dev` (re-enters the dev shell itself, like `scripts/smoke-check`): sets the four
  paths to a gitignored `.dev-data/` (`import/`, `library/`, `downloads/`, `state/`), runs
  `alembic upgrade head`, starts uvicorn (`--reload`) and `pnpm dev`, prints both URLs, and
  stops both on Ctrl-C. Ports overridable (Vite already reads `BEARS_API_URL`), so it can run
  beside the user's own dev server.
- Whether `.env` settings still apply (Navidrome URL, slskd key, ...): yes, only the four paths
  are forced, unless already set in the environment.
- An empty library is the default. Seeding from `test_music/` like `scripts/manual-env reset`
  is a flag at most.
- CLAUDE.md "Running locally" becomes `scripts/dev`, keeping the `nix develop -c` note.
