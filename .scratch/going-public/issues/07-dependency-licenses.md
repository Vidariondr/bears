Type: research

# What do Bears's dependencies' licenses allow?

## Question

List the licenses of everything Bears ships, both in the repo and in the Docker image: Python deps (`uv.lock`),
frontend deps (`pnpm-lock.yaml`), and the image's system packages (ffmpeg build and its
GPL/LGPL options, chromaprint/fpcalc, yt-dlp). Which outbound licenses (MIT, Apache-2.0,
GPL-3.0, AGPL-3.0) are compatible with them, and what obligations does publishing the image
carry (notices, source offer for GPL binaries)? Note also the terms of the APIs it calls
(AcoustID, MusicBrainz, ListenBrainz, Deezer, iTunes) that a public project must respect.
