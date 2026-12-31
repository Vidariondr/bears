# Changelog

Every release of Bears, newest first, in the
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. Before 1.0, a breaking change
only comes in a minor version (0.3 → 0.4), and its section starts with **Breaking**: read that
part of every version you skip when you upgrade ([Upgrading](docs/install.md#upgrading)).

## [Unreleased]

### Security

- A cover link to an address in the shared carrier-grade NAT range (`100.64.0.0/10`, where
  Tailscale puts your own machines) is refused like any other private address.

## [0.2.0] - 2026-12-31

### Breaking

- Bears serves on port 4545 inside its container, not 8000, which a VPN container's own
  control server can hold when Bears runs in its network. Change your `ports:` line to
  `"4545:4545"` (and open `http://<your server>:4545`), or keep 8000 by setting
  `BEARS_PORT: "8000"`.
- Bears won't start when `/data/import`, `/data/library` or `/data/downloads` (with the
  Downloader on) isn't mounted from the host, and says which mount to add. Before, Docker gave
  an unmounted one an empty volume of its own: an empty Library, or Soulseek downloads that
  "weren't in the downloads folder".

### Added

- `BEARS_PORT`: the port Bears serves on inside its container.

### Fixed

- YouTube downloads keep yt-dlp's cache (in Bears' state folder, `cache/yt-dlp`), instead of
  solving YouTube's challenge again on every download.
- A Soulseek download whose finished file isn't in Bears' folder says where Bears looked, and
  that slskd's downloads folder must be the same host folder as Bears' `/data/downloads`.
- The docs no longer say slskd must see its downloads folder at `/data/downloads`: only the
  host folder must match, and slskd's default `/app/downloads` is fine.
- The Library no longer lags during the first scan on a big library: it shows the scan's
  progress until every file is read, then the whole album list once, and Getting tracklists'
  counts fill in on the rows shown instead of reloading the list for every album.
- A preview player that closes (an Incoming track accepted or rejected) stops loading its file,
  instead of asking for one that has just moved.

## [0.1.0] - 2026-12-30

First public release.

### Added

- Discovery: ListenBrainz recommendation playlists, and Deezer search for albums, artists and
  tracks to download.
- Downloader: Soulseek through your own slskd, with each download checked by AcoustID, and
  YouTube through the bundled yt-dlp.
- Importer: an import folder that Bears watches, matching against AcoustID, MusicBrainz, iTunes
  and Deezer, and Incoming albums you accept, change or reject before anything goes into your
  library.
- Library: browsing, tag and cover edits, moving tracks between albums, linking albums to a
  MusicBrainz or Deezer release, and Undo.
- Audio Editor: trim a Library track, with Undo.
- Warnings before any change that would give a track a new Navidrome ID.
- `BEARS_DISABLED_MODULES` to turn modules off.
- `BEARS_ALLOWED_HOSTS`: Bears refuses requests for any other name than these, an IP address
  or `localhost`.
- A database backup before every migration, in `/app/state/backups`, and a refusal to start
  on a database a newer Bears wrote.

[0.2.0]: https://github.com/Vidariondr/bears/releases/tag/v0.2.0
[0.1.0]: https://github.com/Vidariondr/bears/releases/tag/v0.1.0
