# 24: Running Bears with `uv run` ignores `.env`'s keys and credentials

**What's wrong:** `bears.config.Settings` reads `.env` with `env_prefix="BEARS_"`, so it only
picks up `BEARS_`-prefixed names. But `.env` (copied from `.env.example`) uses unprefixed names:
`ACOUSTID_API_KEY`, `APP_CONTACT`, `NAVIDROME_USERNAME`, `NAVIDROME_PASSWORD`. Only
`docker-compose.yml` (and `docker-compose.manual.yml`) map them to the `BEARS_` names. A local
run as CLAUDE.md's "Running locally" describes (`uv run uvicorn ...`) therefore runs with no
AcoustID key (so no fingerprint matching), no MusicBrainz contact in the User-Agent, and no
Navidrome credentials, and says nothing about it.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Checked 2026-12-18 at `6f5c63b`, with a filled-in `.env`:

```
$ nix develop -c env PYTHONPATH=backend uv run python -c "from bears.config import settings; ..."
acoustid key loaded: False | contact loaded: False | navidrome user loaded: False
```

Found while doing issue 21: the opt-in live tests had to read `.env` themselves
(`backend/bears/tests/live/conftest.py`) to get the AcoustID key and contact.

Possible fix, for triage to decide: let each of these settings accept both names
(pydantic `validation_alias=AliasChoices("BEARS_ACOUSTID_API_KEY", "ACOUSTID_API_KEY")`). The
compose mappings and the live tests' own `.env` loader could then go.

- [ ] A local `uv run` with a filled-in `.env` has the AcoustID key, contact and Navidrome
      credentials loaded
- [ ] The Docker stack still gets them as before
