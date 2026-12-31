# Bears

Bears finds, downloads and tags music for your [Navidrome](https://www.navidrome.org/) library,
and never touches a file without asking.

It runs as one container beside the Navidrome you already have:

- **Discovery**: your ListenBrainz recommendation playlists, and searching Deezer for an album,
  artist or track to download.
- **Downloader**: fetches audio through your own [slskd](https://github.com/slskd/slskd)
  (Soulseek), or YouTube through the bundled yt-dlp.
- **Importer**: watches an import folder, matches what lands there against AcoustID,
  MusicBrainz, iTunes and Deezer, and waits for you to accept the proposed tags before
  anything goes into your library.
- **Library**: browse your library, fix tags and covers, move tracks between albums.
- **Audio Editor**: trim a track, with Undo.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/incoming-album-dark.png">
  <img alt="An Incoming album in the Importer, with its proposed tags waiting to be accepted" src="docs/images/incoming-album-light.png">
</picture>

| Library | Discovery |
|---|---|
| ![The Library, with an album open](docs/images/library.png) | ![A ListenBrainz playlist in Discovery](docs/images/discovery.png) |

> [!WARNING]
> Bears has no login: anyone who can reach its port controls your library and your downloads.
> Keep it on a network you trust, or behind a reverse proxy that does authentication. On a VPS,
> Docker's published ports bypass ufw and firewalld, so publish it as `"127.0.0.1:4545:4545"`
> there. See [SECURITY.md](SECURITY.md) and
> [Reverse proxies](docs/install.md#reverse-proxies).

## Quick start

You need:

- Docker with Compose v2.
- Your own Navidrome. Bears is tested with Navidrome 0.66.
- Optionally, your own slskd. Without it, downloads come from YouTube.

Add Bears to your compose file:

```yaml
services:
  bears:
    # Pin a version (:X.Y.Z) instead of :latest to choose when you update.
    image: ghcr.io/vidariondr/bears:latest
    # Your uid:gid (`id -u`:`id -g`), never root. Run Navidrome and slskd as the same.
    user: "1000:1000"
    restart: unless-stopped
    ports:
      # No login, and this listens on every interface. On a VPS: "127.0.0.1:4545:4545".
      - "4545:4545"
    volumes:
      - ./data/import:/data/import
      # Navidrome's music folder.
      - ./data/library:/data/library
      - ./data/bears:/app/state
      # Also slskd's downloads folder: the same host folder, at any path in slskd.
      - ./data/downloads:/data/downloads
    environment:
      BEARS_NAVIDROME_URL: http://navidrome:4533
      BEARS_NAVIDROME_USERNAME: ${BEARS_NAVIDROME_USERNAME:?set BEARS_NAVIDROME_USERNAME in .env}
      BEARS_NAVIDROME_PASSWORD: ${BEARS_NAVIDROME_PASSWORD:?set BEARS_NAVIDROME_PASSWORD in .env}
      BEARS_SLSKD_URL: ""
      BEARS_SLSKD_API_KEY: ${BEARS_SLSKD_API_KEY:-}
      BEARS_ACOUSTID_USER_KEY: ${BEARS_ACOUSTID_USER_KEY:-}
      BEARS_ALLOWED_HOSTS: ""
```

Put the secrets in a `.env` next to it:

```sh
BEARS_NAVIDROME_USERNAME=bears
BEARS_NAVIDROME_PASSWORD=...
# Optional but strongly recommended: your free AcoustID user key, from acoustid.org/api-key.
BEARS_ACOUSTID_USER_KEY=
# Optional: an API key configured in your slskd (and set BEARS_SLSKD_URL above).
BEARS_SLSKD_API_KEY=
```

In the compose file, point the library volume at your Navidrome's music folder, and
`BEARS_NAVIDROME_URL` / `BEARS_SLSKD_URL` at your Navidrome and slskd as Bears reaches them on
the Docker network.

Then create the folders as yourself (Docker would create missing ones owned by root, which
Bears can't write), and start it:

```sh
mkdir -p data/import data/library data/bears data/downloads
docker compose up -d
```

Open `http://<your server>:4545`.
[docs/install.md](docs/install.md) covers sharing folders with Navidrome and slskd, networks,
every setting, upgrading and troubleshooting; `docker-compose.yml` and `.env.example` in this
repo are the full reference files.

## What Bears will never do to your library

- It never changes tags or moves a library file without you accepting it.
- Before any change that would give a track a new Navidrome ID (which loses its favorites,
  ratings, play counts and playlist entries), it warns you first.
- It never writes to Navidrome's database. It only asks Navidrome to rescan.
- It doesn't delete library files outright. A file it replaces or removes (a track, an old
  cover) is kept for 7 days in its own data folder (`/app/state/set-aside`), where you can get
  it back. A Library edit, a Trim included, can also be undone from Recent edits.

How Navidrome's IDs work and what Bears checks: [docs/navidrome-pid.md](docs/navidrome-pid.md).

## Docs

- [Install and configure](docs/install.md)
- [Security](SECURITY.md)
- [Contributing](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md)
- [Architecture](docs/architecture.md)
- [Changelog](CHANGELOG.md)

## Responsible use

You are responsible for complying with the laws and terms of service that apply to what you
download and to the services your instance calls (listed in
[Services Bears calls](docs/install.md#services-bears-calls)). Bears doesn't host or provide any
content.

## License

Copyright (C) 2026 The Bears contributors. AGPL-3.0-or-later, see [LICENSE](LICENSE).

Made by [@Vidariondr](https://github.com/Vidariondr).

## Verifying the image

Each release image is built on GitHub Actions with a signed build provenance attestation. To
check that an image came from this repo's workflow:

```sh
gh attestation verify oci://ghcr.io/vidariondr/bears:<version> --repo Vidariondr/bears
```
