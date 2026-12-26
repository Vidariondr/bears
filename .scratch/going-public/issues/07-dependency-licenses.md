Type: research
Status: resolved

# What do Bears's dependencies' licenses allow?

## Question

List the licenses of everything Bears ships, both in the repo and in the Docker image: Python deps (`uv.lock`),
frontend deps (`pnpm-lock.yaml`), and the image's system packages (ffmpeg build and its
GPL/LGPL options, chromaprint/fpcalc, yt-dlp). Which outbound licenses (MIT, Apache-2.0,
GPL-3.0, AGPL-3.0) are compatible with them, and what obligations does publishing the image
carry (notices, source offer for GPL binaries)? Note also the terms of the APIs it calls
(AcoustID, MusicBrainz, ListenBrainz, Deezer, iTunes) that a public project must respect.

## Answer

Findings: `docs/research/dependency-licenses.md` on branch `research/dependency-licenses`
(commit `4339b22`, never merged).

- **mutagen (GPL-2.0-or-later) is the one copyleft library in the Python process.** It is what
  constrains the choice. On the FSF's reading that an import is linking, the shipped whole is
  under GPL terms:
  - GPL-3.0 and AGPL-3.0 fit cleanly.
  - MIT and Apache-2.0 can cover Bears's own files, but the shipped whole isn't permissive.
  - Apache-2.0 works only because of mutagen's "or later".
  - Everything else is permissive, MPL-2.0 (certifi), or LGPL-2.1+ (libchromaprint via ctypes;
    `fpcalc` is unused).
- **The frontend bundle is MIT/OFL, with no copyleft.** The minified JS drops the MIT notices, so a
  third-party notices file is needed.
- **The image is Debian 13 with a GPL ffmpeg 7.1.6** (x264/x265). Bears runs it only as a
  subprocess, so it doesn't bind Bears's license. 153 of 293 packages are GPL-licensed. **Publishing
  the image on ghcr means providing the GPL source.** Debian makes no written offer, so there's
  nothing to pass on. GPL-3.0 §6(d) allows a third-party server such as snapshot.debian.org,
  but the duty stays with Bears. Publishing `apt-get source` output per release covers both
  licenses.
- **API terms:**
  - AcoustID needs a user key from 2027-01-01, and Bears sends the wrong key. Filed as issue
    51 (`.scratch/importer-backlog/issues/51-…`). AcoustID is non-commercial only, 3 req/s.
  - MusicBrainz and ListenBrainz want 1 req/s and a User-Agent that reaches the
    maintainers. Today it defaults to `(no-contact-configured)`, with version `0.1` hardcoded.
  - Deezer needs an approved application and forbids local copies of Content, covers included.
  - iTunes artwork is for promoting the store only.
  - Cover Art Archive images stay under their owners' copyright.
  - Discogs' terms couldn't be fetched (403): read them in a browser.
