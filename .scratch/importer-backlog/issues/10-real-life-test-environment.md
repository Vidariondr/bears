# 10: One-command manual test environment and `/manual-test` skill

**What to build:** a way to try Bears by hand after an issue is finished without preparing
anything manually. One command builds and starts a throwaway environment (Bears from the built
image, a real Navidrome, seeded import folder and library); a project skill starts it, writes
test cases aimed at the change just made plus a standing regression list, and turns the user's
notes into backlog issues.

**Blocked by:** 13

**Status:** resolved

### `scripts/manual-env`
- [x] Subcommands: `up` (rebuild the image from the current checkout, then reset and start),
      `reset` (back to the seeded state, no rebuild), `down`, `status` (running or not, and the
      commit and branch loaded), `help` (also shown with no arguments). `--offline` on `up`/`reset`
      swaps in the smoke check's fake Candidate sources (they ship in the image under
      `bears.tests.smoke`)
- [x] Help text covers: what it is, **when** to use it (after an issue is committed and the smoke
      check passed), the commands, URLs (Bears http://localhost:8100, Navidrome
      http://localhost:4540), the Navidrome login, where `TEST-CASES.md` is, and the loop (annotate
      it, tell the agent "done")
- [x] One environment at a time: running it from a worktree replaces whatever was running
- [x] `check`: brings the real `docker-compose.yml` up (Bears from the current checkout, real
      Navidrome **and slskd**) under a throwaway compose project and a temporary `DATA_DIR`,
      waits for Bears' `/healthz` and for Navidrome and slskd to be running, checks that every
      file they wrote is owned by the host user, then tears down. Run it after any change to
      `Dockerfile`, `docker-compose.yml` or `docker-entrypoint.sh`; not in pre-commit (slow,
      pulls images)

### `docker-compose.manual.yml` (tracked)
- [x] Compose project name `bears-manual`, separate from the real `docker-compose.yml`;
      services Bears (built from the current checkout) and Navidrome; no slskd
- [x] Ports: Bears 8100, Navidrome 4540
- [x] Runs as the host user via issue 13's `PUID`/`PGID`, so `reset` can delete what Bears wrote
- [x] Bind mounts only into `.manual-env/`; the script refuses to start if any mounted path
      resolves outside it
- [x] The script creates every mounted folder itself, as the host user, before `up`: Docker
      would create a missing one owned by root, and Navidrome then crashes under `user:` (issue 13)
- [x] Real Candidate sources by default; the AcoustID key and app contact come from the user's
      `.env` (gitignored)

### `.manual-env/` (gitignored **and** dockerignored)
- [x] Holds import folder, library, Bears state, Navidrome data, audio cache and `TEST-CASES.md`
- [x] Added to `.dockerignore` so image builds don't send the cache and library as build context

### What `reset` does
- [x] Wipes: import folder, library, Bears' database (so persisted settings like cover art mode
      return to defaults), the reject area, Navidrome's data
- [x] Keeps: the audio cache and the image
- [x] Seeds Navidrome: fixed admin `admin` / `bears-manual` created on first start and passed to
      Bears, a rescan, then one favorite and one playlist (via the Subsonic API) on the seeded
      library track, so the PID-impact warning and rescan have something real to protect
- [x] Seeds real recordings (below) and generated tones (structural cases, reusing the smoke
      check's `scenario.py`: WAV/AIFF, duplicate of a library track, very long names, embedded
      cover, folder cover)

### Real recordings
Downloaded once into `.manual-env/cache/` (~30 MB), URL and checksum pinned in the script, never
committed. All URLs and MBIDs verified 2026-12-17; AcoustID links exist per recording, but
whether these exact files fingerprint to them is unverified until the first run with a key.

| | Track | License | Seeded as |
|---|---|---|---|
| A | Nine Inch Nails – 999,999 (*The Slip*) | CC BY-NC-SA 3.0 US | In the library |
| B | Nine Inch Nails – Lights in the Sky (*The Slip*) | CC BY-NC-SA 3.0 US | Incoming → Existing album with A |
| C | Komiku – Un désert (*It's time for adventure*) | CC0 1.0 | Incoming, deliberately mis-tagged ("Un desert", no accent) |
| D | Komiku – Le Grand Village (same album) | CC0 1.0 | Incoming, pair with C |
| E | Kevin MacLeod – Gymnopedie No 1 | CC BY 4.0 | Incoming with all tags stripped → audio identification only |

- A: `https://archive.org/download/The_Slip-2640/Nine_Inch_Nails_-_01_-_999999.mp3` —
  recording `30f3f33e-8d0c-4e69-8539-cbd701d18f28`, release `12b57d46-a192-499e-a91f-7da66790a1c1`
- B: `https://archive.org/download/The_Slip-2640/Nine_Inch_Nails_-_07_-_Lights_in_the_Sky.mp3` —
  recording `d7d5eb38-bb10-4cd8-9542-f489e9f16e73`, same release
- C: `https://archive.org/download/Komikuitstimeforadventure/Komiku_-_08_-_Un_dsert.mp3` —
  recording `26aa970d-f5cd-458b-85f4-37ba8d9c92af`, release `145108bc-b7d9-4be5-b457-f218c5d4d7e5`
- D: `https://archive.org/download/Komikuitstimeforadventure/Komiku_-_02_-_Le_Grand_Village.mp3` —
  recording `54ac8aa1-710a-4caa-aa87-4c10a268b130`, same release
- E: `https://incompetech.com/music/royalty-free/mp3-royaltyfree/Gymnopedie%20No%201.mp3` —
  recording `5b9b9d94-82df-44c7-bfa9-9e02ee0905ca`, release `4ec4805d-5693-4c2d-bcb5-e9430d89fc22`

What each exercises: A/B are the first hit on iTunes and Deezer, and "999,999" has a comma.
C/D are known only to MusicBrainz (not iTunes/Deezer), and MusicBrainz has **two releases**
(`145108bc…` 2016 and `1fd06405-b65b-493a-872a-f2fbec78e521` 2021) of the same recordings, so
release choice is genuinely ambiguous. E has two MusicBrainz recordings of the piece, only one
with an AcoustID. The Slip also has several releases (digital, CD, vinyl).

### `docs/manual-test-cases.md` (tracked)
- [x] The standing regression list: Accept, Reject and bring back, Existing album, already in
      library → Replace, PID-impact warning on the seeded favorite, cover art modes, Chosen cover,
      ReplayGain, untagged/audio-only identification. Grows a case for every bug found by hand

### `/manual-test` skill (`.claude/skills/manual-test/SKILL.md`)
- [x] Runs `scripts/manual-env up` against the current checkout
- [x] Writes `.manual-env/TEST-CASES.md`: targeted cases for the issue just finished (from the
      issue file and the diff since it started) first, then the regression list. Each case has
      steps, the expected result, and a blank result/notes line
- [x] Ends by printing the same summary as `scripts/manual-env help`
- [x] When the user says "done": each failed or "feels wrong" case becomes a `needs-triage` issue
      in `.scratch/importer-backlog/issues/` quoting the note, plus a new regression case in
      `docs/manual-test-cases.md`; passed cases leave no trace; then it runs
      `scripts/manual-env down`

### Docs
- [x] CLAUDE.md: remove "issue 10 is wontfix / the user sets up the test environment by hand";
      add a short "Manual testing" paragraph to Testing telling agents to suggest `/manual-test`
      after an issue is committed and the smoke check passed

## Comments

> *2026-12-13: marked wontfix; the user set up test environments by hand.*
>
> *2026-12-17: reopened and redesigned in a grilling session. Earlier decision "the user provides
> the sample audio" replaced by the pinned recording set above plus generated tones. Bears runs
> from the built image rather than dev servers (one implementation a day at most, so build time
> doesn't matter). Depends on issue 13 for running as the host user.*
>
> *2026-12-17: after issue 13, the stack uses host bind mounts under `DATA_DIR` (Navidrome and
> slskd run as root by default and crash under `user:` on root-owned folders), the containers
> have no fixed `container_name`, and `docker compose run bears <cmd>` runs `<cmd>`. Added the
> folder-creation item and `check` (retro on issue 13).*
>
> *Implemented 2026-12-17.* `scripts/manual-env` (bash; `up`/`reset` re-enter the dev shell
> for the seeding), `docker-compose.manual.yml` (profiles `online` and `offline`: the offline
> service runs the smoke launcher, which now takes `--host` and `--public-url`), seeding and
> the mount guard in `backend/bears/tests/manual_env/`, `docs/manual-test-cases.md`,
> `.claude/skills/manual-test/SKILL.md`. Deviations: Navidrome's admin comes from
> `ND_DEVAUTOCREATEADMINPASSWORD`; **both** library tracks (A and the tone "Pure Tone") get a
> favorite and sit in one playlist, since only Pure Tone has an Incoming copy that can reach
> Replace and the PID warning; E is seeded as `audio 0001.mp3` so its name gives nothing away;
> an AIFF tone is added next to the smoke scenario's.
>
> Verified for real: `up` (16 s with a warm cache) seeds 13 Incoming tracks, all matched with
> the real sources; both favorites and the playlist exist in Navidrome 0.65; every file under
> `.manual-env/` is the host user's; `reset --offline` replaces the online container; `status`
> and `down` work. `check` passed after one real finding: Docker created `slskd/downloads`
> (the import folder's mount point inside slskd's folder) as root. README now has users create
> it too, and `check` creates what README says.
