# 06: Metadata providers behind one Candidate-source interface

**What to build:** Architecture review candidate #2: each provider (iTunes, Deezer, MusicBrainz, AcoustID) is currently an HTTP client + mapper + single-result wrapper + list wrapper, each with its own try/except, and tests monkeypatch the HTTP clients. Deepen into one interface (search(query, limit) → Candidates, never raises) with one adapter per provider plus a fake for tests.

**Blocked by:** None — not yet triaged; came out of the importer UI rework grilling (`.scratch/importer-ui-rework/spec.md`, Out of Scope).

**Status:** needs-triage
