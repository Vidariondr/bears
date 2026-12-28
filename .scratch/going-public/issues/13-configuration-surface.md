Type: grilling

# Which settings are Bears's public configuration?

## Question

Which settings does a stranger get as public API that must stay stable across releases, and
what happens to the rest? Cover:

- every setting in `backend/bears/config.py`, sorted into public (documented in
  `docs/install.md`, stable), dev-only (e.g. `BEARS_MODULE_<NAME>_ENABLED`: hidden, documented
  for contributors, or removed), and manual-env-only (moves to the private repo, per
  [What does the public repo contain?](03-what-ships.md));
- the naming: today Bears reads `BEARS_<SETTING>` and also a few unprefixed names
  (`NAVIDROME_USERNAME`, `ACOUSTID_API_KEY`, ...) from `.env`. With
  [What does the README tell a stranger?](12-readme-for-strangers.md) putting non-secrets
  inline as `BEARS_*` and secrets in `.env` through compose interpolation, does the unprefixed
  fallback stay, and which secrets are required vs optional;
- `BEARS_ALLOWED_HOSTS` ([What security posture does Bears launch with?](10-security-posture.md)):
  public from day one, its format and default;
- the AcoustID rename from importer issue 51 (`ACOUSTID_API_KEY` becoming the *user* key);
- settings stored in the database through the UI (e.g. the downloader's user settings) vs
  environment: which one wins, and whether they count as public configuration;
- how an unknown or removed setting is reported at start (ignored, warned, refused).
