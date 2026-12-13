# 10: One-command "real-life" test environment

**What to build:** an easy way to try Bears by hand without preparing everything manually each time. One command sets up a throwaway environment and the user just opens the app and starts testing. Do this next, before other backlog items.

Today this is done by hand with untracked `test_import/`, `test_lib/` and a copied `docker-compose (copy).yml`.

**Blocked by:** None (can start immediately)

**Status:** needs-triage

- [ ] One command (re)creates the environment from scratch: an import folder seeded with sample tracks, a library folder with a few existing albums, a fresh database, and a Navidrome pointed at that library
- [ ] Sample tracks cover the cases worth testing: good match, no match, a track already in the library, one that adds to an Existing album, WAV/AIFF
- [ ] A reset command puts everything back to the starting state after a round of Accept/Reject
- [ ] Generated data and local config stay out of git (gitignored); only the setup script/config is tracked, if anything
- [ ] Open question: where sample audio comes from (user's own files vs. generated/free tracks) and whether it runs via the Nix shell or docker compose
