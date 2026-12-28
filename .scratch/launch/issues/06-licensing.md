# 06: Licensing

**What to build:** From [Which license does Bears use?](../../going-public/issues/08-license.md): a root `LICENSE` with the
full AGPL-3.0 text; `license = "AGPL-3.0-or-later"` in `pyproject.toml` and `frontend/package.json`;
image labels `org.opencontainers.image.licenses` and `org.opencontainers.image.source`
(`https://github.com/<owner>/bears`) plus the `LICENSE` file in the image; a build step generating
`dist/third-party-notices.txt` (frontend dependencies' licence texts plus the font's OFL-1.1),
served beside the app, and a check that fails the build when it's missing. No per-file headers.
Copyright line: `Copyright (C) 2026 The Bears contributors`.

**Blocked by:** None

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement
