# 13: Container uid/gid set by the user (production)

**What to build:** every container in `docker-compose.yml` runs as a uid/gid the user sets in
`.env`, so files Bears, Navidrome and slskd write into shared folders belong to the host user
and can be moved or deleted by every other container and by the host. Bears never runs as root,
and fails with a clear, fixable message when it can't write where it needs to.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `bears`, `navidrome` and `slskd` in `docker-compose.yml` each run with
      `user: "${PUID:-1000}:${PGID:-1000}"`; nothing is hardcoded beyond the 1000 fallback
- [ ] `.env.example` gains `PUID=` and `PGID=` with a comment to set them from `id -u` / `id -g`
- [ ] The image works under any uid without ever running as root: `/app/state`, `/data/import`
      and `/data/library` are world-writable with the sticky bit (`1777`) instead of
      `chown`ed to a baked-in uid
- [ ] Startup check, before serving: Bears verifies it can write the state folder, `bears.db`
      (if it exists), the import folder and the library folder. If any fails, it exits with one
      line naming the path, its owner, the uid Bears runs as, and the exact fix command
- [ ] Verified by hand with a uid other than 1000: a fresh install starts; changing `PUID` on an
      existing install (old `bears.db` owned by the previous uid) fails with the message above,
      and the printed fix command makes it start
- [ ] Existing installs on the default (1000) keep working with no action

## Comments

> *This was decided in a grilling session (2026-12-17), together with issue 10.*

## Agent Brief

**Category:** enhancement
**Summary:** Let the user choose the containers' uid/gid; make the image uid-agnostic without
root; fail clearly on unwritable paths.

**Why:** issue 10's manual test environment bind-mounts host folders and must be able to reset
whatever Bears wrote, which needs Bears to run as the host user. The same need exists in
production: slskd writes into the import folder that Bears moves files out of, and Navidrome's
data volume should share the ownership. `$UID` is a shell variable, not an exported env var, so
the values must come from `.env`.

**Decisions and rejected alternatives:**
- *Root entrypoint that `chown`s then drops privileges (linuxserver-style)* — rejected on
  security grounds: the container must never run as root, even briefly. Consequence: changing
  `PUID` on an existing install isn't repaired automatically; the startup check makes it fail
  loudly with the fix instead (e.g.
  `docker compose run --rm --user 0 bears chown -R <uid>:<gid> /app/state`).
- *Group-0 ownership plus `group_add: [0]`* — rejected: harder to read, no gain over `1777` for a
  single-process container.
- Bears never `chown`s anything, least of all the bind-mounted import and library folders,
  which are the user's real music folders.

**Out of scope:** the manual test environment itself (issue 10).
