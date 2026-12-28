Type: grilling
Blocked by: 07
Status: resolved

# Which license does Bears use?

## Question

Given the dependency licenses and obligations, which license does Bears ship under (and its
image), what notices go where, and does the README say anything about Soulseek/yt-dlp use being
the user's responsibility?

From the license research (issue 07): mutagen is GPL-2.0+, so the shipped whole is GPL either way.
The real choice is GPL-3.0 vs AGPL-3.0 vs a permissive license for Bears's own files only. Also to
decide: how the image meets its GPL source duty (an `apt-get source` bundle per release vs pointing
at snapshot.debian.org), and the frontend third-party notices file.

## Comments

- From [How open is Bears to outside contributions?](04-contribution-policy.md): no CLA or DCO,
  so the license chosen here is effectively permanent from the first outside PR. Decide
  "-only" vs "-or-later" with that in mind.

## Answer

- **License: `AGPL-3.0-or-later`** for Bears's own source and the shipped whole (image
  included). It's the copyleft that actually reaches a self-hosted web app: whoever runs a
  modified Bears for others over a network must offer them the source. GPL-3.0 (Navidrome's
  choice) was the alternative. A permissive license for Bears's own files was rejected: with
  mutagen the shipped whole is GPL anyway. "-or-later" matches mutagen's and leaves an exit,
  because with no CLA (from [How open is Bears to outside contributions?](04-contribution-policy.md))
  the license is permanent from the first outside PR.
- **Copyright line:** `Copyright (C) 2026 The Bears contributors`. The maintainer's handle
  goes in the README's maintainer line; no real name.
- **Where notices go:**
  - a root `LICENSE` with the full AGPL-3.0 text;
  - an SPDX `license = "AGPL-3.0-or-later"` field in `pyproject.toml` and `frontend/package.json`;
  - a short "License" section in the README;
  - in the image: the `LICENSE` file, plus the OCI label `org.opencontainers.image.licenses`;
  - **no** per-file headers.
- **Frontend third-party notices:** generated at build time into
  `dist/third-party-notices.txt` (MIT texts plus the font's OFL-1.1), served beside the app; a
  check fails the build if it's missing. Python and Debian notices already ship in the image
  (site-packages metadata, `/usr/share/doc/*/copyright`) and need nothing more.
- **GPL source duty for the image:** already decided in
  [What do CI and releases look like?](06-ci-release-pipeline.md): an `apt-get source` bundle
  attached to each release.
- **Responsible-use line:** one neutral sentence in the README under a short "Responsible use"
  heading: users are responsible for complying with the laws and terms of service that apply
  to what they download, and Bears doesn't host or provide any content. Nothing about legality,
  and no "for educational purposes".
