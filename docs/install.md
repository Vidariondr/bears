# Installing and running Bears

Bears runs as one container next to the Navidrome (and optionally the slskd) you already run.
The README's [quick start](../README.md#quick-start) is the short version; this page is the
whole setup. The repo's `docker-compose.yml` and `.env.example` are the reference files: plain
settings are written in the compose file, secrets come from `.env` through compose's `${...}`
interpolation, and nothing else is needed.

## What you need

- Docker with Compose v2.
- Your own Navidrome. Bears is tested with Navidrome 0.66, and needs an account on it: Bears
  uses it to ask Navidrome to rescan, and to wait for a rescan to finish.
- Optionally, your own [slskd](https://github.com/slskd/slskd) for Soulseek downloads. Without
  it, downloads come from YouTube through the yt-dlp bundled in the image.

## Folders

Bears keeps everything in four folders, mounted at fixed paths inside the container. The paths
inside the container are part of Bears' configuration and don't change between releases; the
host folders are yours to choose.

| Inside the container | What it is |
|---|---|
| `/data/library` | Your music library: **Navidrome's music folder**. Bears writes it; Navidrome may mount it read-only. |
| `/data/import` | The import folder. Drop files or album folders here, and finished downloads land here too; the Importer shows each as Incoming until you accept or reject it. Needed only while the Importer or the Downloader is on. |
| `/data/downloads` | The Downloader's own folder, which is also **slskd's downloads folder**. Finished downloads wait here until Bears moves them to the import folder. |
| `/app/state` | Bears' own data: its database, its backups, and files it sets aside. Give it a host folder of its own, outside the host folders of the three above: set-aside files inside Navidrome's music folder would show up there as second copies of your tracks, and inside the import folder they'd come back as Incoming. (A `BEARS_DB_PATH` set inside one of the three makes Bears refuse to start.) |

Create every host folder yourself, as the user Bears runs as, before the first
`docker compose up`. Docker creates a missing one owned by root, which Bears can't write.

### Sharing folders with Navidrome

Mount the same host folder as Navidrome's music folder and as Bears' `/data/library`. Navidrome
can mount it read-only (`:ro`); Bears needs to write it.

### Sharing folders with slskd

slskd's downloads folder must be **the same host folder** as Bears' downloads folder, which
Bears sees at `/data/downloads`. Inside slskd's container it can be at any path: slskd's
default `/app/downloads` is fine. In slskd:

```yaml
    volumes:
      - /your/downloads:/app/downloads
```

Bears tells slskd which folder, under slskd's own downloads folder, to finish each file into
(`bears-<request>-<attempt>`), and then looks for it under `/data/downloads`. If slskd's
downloads folder is another host folder, slskd finishes the file where Bears never looks, and the
download fails with "slskd finished the file, but it isn't in /data/downloads/...". If you set
`SLSKD_DOWNLOADS_DIR`, mount the host folder at that path in slskd.

Then set `BEARS_SLSKD_URL` in `docker-compose.yml` and `BEARS_SLSKD_API_KEY` in `.env`: a key
configured in slskd's `web.authentication.api_keys`, 16 to 255 characters (for example from
`openssl rand -hex 24`).

## User and folder ownership

Bears never runs as root. It runs as the `user:` in its compose service (`"1000:1000"` in the
reference file), and every file it writes belongs to that uid:gid. Set it to your own
(`id -u`:`id -g`) and run Navidrome and slskd as the same, so each can move or delete what the
others wrote. There is no `PUID`/`PGID` setting: `user:` is the one place.

At start Bears checks that it can write each folder, and refuses with a one-line fix when it
can't: for its own `/app/state`, a `docker compose run ... chown` command; for your music
folders, which it never offers to chown, the `user:` that matches their owner. If you change
`user:` on an existing install, this is the message you'll see.

## Networks

Bears reaches Navidrome and slskd at the URLs you give it, as Bears sees them:

- **On a Docker network Bears shares with them**, by container name: `http://navidrome:4533`,
  `http://slskd:5030`. When slskd runs inside a VPN container's network, use that container's
  name. To join an existing network, add to Bears' compose file:

  ```yaml
  services:
    bears:
      networks: [default, media]
  networks:
    media:
      external: true   # the network your Navidrome and slskd are on
  ```

- **Published on the host's ports**: `http://host.docker.internal:4533`. The reference compose
  file maps that name to the host (`extra_hosts`).

Bears itself serves on port 4545 inside its container (`BEARS_PORT`). Running it inside another
container's network (`network_mode: container:<your VPN container>`, beside an slskd behind a
VPN), that port must be free there, and you publish it on the VPN container, not on Bears. If something
there already uses 4545, set `BEARS_PORT` to another port and publish that one instead.

## Settings

Every setting is an environment variable named `BEARS_*`, and is read only under that name.
At start Bears refuses to start without a required one, or with a name it no longer reads
(naming what to set instead), and logs a warning for a `BEARS_*` name it doesn't know, with the
closest real one. An invalid value also stops it from starting.

The settings below are Bears' public configuration: renaming or removing one, or changing what
it means, is a breaking change (see [Upgrading](#upgrading)).

| Setting | Default | What it does |
|---|---|---|
| `BEARS_NAVIDROME_URL` | (required) | Your Navidrome's address as Bears sees it, e.g. `http://navidrome:4533`. |
| `BEARS_NAVIDROME_USERNAME` | (required) | The Navidrome account Bears uses. A secret: put it in `.env`. |
| `BEARS_NAVIDROME_PASSWORD` | (required) | Its password. A secret. |
| `BEARS_SLSKD_URL` | empty | Your slskd's address, e.g. `http://slskd:5030`. Empty: no Soulseek, and downloads come from YouTube. |
| `BEARS_SLSKD_API_KEY` | empty | An API key configured in your slskd. A secret. |
| `BEARS_ACOUSTID_USER_KEY` | empty | Your free AcoustID user key, from [acoustid.org/api-key](https://acoustid.org/api-key). Optional but strongly recommended: with it Bears matches Incoming tracks by how they sound, and checks each Soulseek download is the right song. Bears ships its own application key; this one is yours. A secret. |
| `BEARS_DISCOGS_TOKEN` | empty | A Discogs personal access token (Discogs, Settings, Developers). With one, cover search also asks Discogs. A secret. |
| `BEARS_APP_CONTACT` | empty | Contact details (an email, your site) sent in the User-Agent to MusicBrainz, ListenBrainz and Discogs. Empty: Bears' project page. Add yours if you're a heavy user. |
| `BEARS_PORT` | `4545` | The port Bears serves on inside its container. Change the container side of `ports:` with it. |
| `BEARS_ALLOWED_HOSTS` | empty | The names you reach Bears by, besides an IP address or `localhost`, comma-separated. See [Reverse proxies](#reverse-proxies). |
| `BEARS_DISABLED_MODULES` | empty | Modules to turn off, comma-separated: any of `discovery`, `downloader`, `importer`, `library`, `audio_editor`. See below. |
| `BEARS_LIBRARY_SCAN_INTERVAL` | `3600` | Seconds between Bears' scans of your library folder (one also runs at start). `0`: only the one at start, and when you ask. |
| `BEARS_DISCOVERY_CHECK_INTERVAL` | `86400` | Seconds between checks of ListenBrainz for new playlists (one also runs at start). `0`: only the one at start, and on Refresh. |
| `BEARS_PID_TRACK_EXPR`, `BEARS_PID_ALBUM_EXPR`, `BEARS_NAVIDROME_ARTIST_SPLIT` | Navidrome's defaults | See [If you've customised Navidrome's config](#if-youve-customised-navidromes-config). |

**Turning modules off.** A module listed in `BEARS_DISABLED_MODULES` has no page or navigation
entry, its API answers 404, and its background jobs and timers don't run. Its data stays, so
taking it out of the list carries on where it was. With `downloader` off, the Download buttons
in the Library and Discovery go; with `importer` off, downloads wait in the import folder and
the Downloader page says so. A folder only a module that's off uses needn't be mounted: with
`downloader` off, the downloads folder; with both `importer` and `downloader` off, the import
folder too. The library folder is always needed. Any combination works, all five included.

## Set in the app

Some settings are your own data rather than configuration, and are set only on Bears' Settings
page: the library layout (where Accept puts each file), Windows-compatible file names, where
covers go (inside each file or as an image in the album folder), ReplayGain, your ListenBrainz
username, and the Downloader's limits, quality range, source order and YouTube cookies file.
They live in Bears' database, upgrades keep them, and no environment variable sets or
overrides them.

## If you've customised Navidrome's config

Bears warns you before a change that would give a track a new Navidrome ID. To get that right
it mirrors the parts of Navidrome's config that decide those IDs and how artists are split, and
assumes Navidrome's defaults. If you changed any of these in Navidrome, set the same in Bears:

- `BEARS_PID_TRACK_EXPR`: Navidrome's `PID.Track`. Default
  `musicbrainz_trackid|albumid,discnumber,tracknumber,title`.
- `BEARS_PID_ALBUM_EXPR`: Navidrome's `PID.Album`. Default
  `musicbrainz_albumid|albumartistid,album,albumversion`.
- `BEARS_NAVIDROME_ARTIST_SPLIT`: the separators Navidrome splits a single artist or album
  artist string on, as JSON, e.g. `'[" / ", "; "]'`. Default
  `[" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]`.

Navidrome 0.65 and later also let you set the ID expressions per library (Settings, Libraries,
Persistent IDs), and Bears doesn't read those. One of them may be set without you having done
it: when 0.65 dropped `releasedate` from the default album expression, it kept the old one,
`musicbrainz_albumid|albumartistid,album,albumversion,releasedate`, on libraries scanned before
0.65. If that's yours, set `BEARS_PID_ALBUM_EXPR` to it. How Navidrome's IDs work, and what
Bears checks: [navidrome-pid.md](navidrome-pid.md).

## Upgrading

```sh
docker compose pull
docker compose up -d
```

`:latest` follows each release. To choose when you update, pin a version in the image line
(`ghcr.io/vidariondr/bears:0.1.0`, or `:0.1` for its patch releases) and change it when you're
ready.

Before you upgrade, read the [changelog](../CHANGELOG.md) section of every version you skip,
and do what its **Breaking** part says. Before 1.0, a breaking change only comes in a minor
version (0.3 to 0.4); a patch version (0.3.1 to 0.3.2) never breaks anything. A change is
breaking when you have to do something by hand: a setting renamed or removed, a mount moved, a
required change to the compose file. A renamed or removed setting stops Bears from starting,
and the message names what to set instead.

What happens at start:

- Bears logs its version, and migrates its database when the new version needs it. Before it
  migrates, it copies the database to `/app/state/backups/bears-<old version>-<time>.db`,
  keeping the newest 3; if that copy fails, it migrates nothing and refuses to start.
- Skipping versions works: 0.3 straight to 0.7 in one pull migrates through every step.
- Going back to an older version isn't supported. An older Bears refuses to start on a database
  a newer one wrote; run the newer version again, or restore the backup from before the
  upgrade.

Upgrades never touch your music folders. Back up `/app/state` (Bears' database and settings)
yourself too, along with your music.

## Reverse proxies

Bears has no login, so if anything beyond your own network can reach it, put it behind a
reverse proxy that does authentication (and see [SECURITY.md](../SECURITY.md)).

Bears only answers requests whose `Host` is an IP address, `localhost`, or a name listed in
`BEARS_ALLOWED_HOSTS`, and answers any other name with 400. That's what stops a web page
elsewhere from reaching Bears through DNS rebinding. So:

- List every name you reach Bears by, comma-separated: the name your proxy serves it under
  (`bears.example.org`), and a LAN name like `nas.local` if you use one. Names are exact,
  compared ignoring case and port, with no wildcards: list each subdomain.
- The proxy must pass the browser's `Host` header on. Caddy and Traefik do by default; nginx
  needs `proxy_set_header Host $host;`. Bears doesn't read `X-Forwarded-Host`.
- Bears also refuses changes (anything other than reading) sent from another site's page, by
  the `Origin` and `Sec-Fetch-Site` headers: the proxy should leave them as they are.

Bears doesn't care whether the proxy serves it over https; it serves plain http on port 4545
(`BEARS_PORT`) itself.

## Services Bears calls

Your instance calls these services on your behalf, under your own responsibility for their
terms. The project publishes code and doesn't call any of them itself.

| Service | What Bears uses it for | Key |
|---|---|---|
| [ListenBrainz](https://listenbrainz.org/) | Discovery's playlists for the ListenBrainz username you set in the app. | None |
| [MusicBrainz](https://musicbrainz.org/) ([API rules](https://musicbrainz.org/doc/MusicBrainz_API)) | Matching Incoming tracks, and linking Library albums to a release. | None |
| [Cover Art Archive](https://coverartarchive.org/) | Covers for MusicBrainz releases. | None |
| [AcoustID](https://acoustid.org/) ([terms](https://acoustid.org/webservice)) | Matching Incoming tracks by how they sound, and checking Soulseek downloads. | Your user key (`BEARS_ACOUSTID_USER_KEY`); off without it |
| [Deezer](https://www.deezer.com/) ([terms](https://developers.deezer.com/termsofuse)) | Discovery search and its 30-second previews, matching Incoming tracks, linking Library albums, covers. | None |
| [iTunes Search API](https://performance-partners.apple.com/search-api) | Matching Incoming tracks, covers. | None |
| [Discogs](https://www.discogs.com/) ([API terms](https://support.discogs.com/hc/en-us/articles/360009334593-API-Terms-of-Use)) | Cover search. | Your token (`BEARS_DISCOGS_TOKEN`); off without it |
| Soulseek, through your [slskd](https://github.com/slskd/slskd) | Downloads. | Your slskd's API key; off without `BEARS_SLSKD_URL` |
| [YouTube](https://www.youtube.com/) ([terms](https://www.youtube.com/t/terms)), through yt-dlp | Downloads, in the source order set in the app (after Soulseek by default). | None (an optional cookies file, set in the app) |

Things to know:

- **Deezer**: Deezer's terms require an approved application, and forbid keeping local copies
  of its content and playing previews outside Deezer's own widget. Bears calls Deezer's public
  API without a key, plays previews in its own player, and saves Deezer covers into your files.
- **iTunes**: Apple licenses its album art for promoting the store only.
- **Discogs**: Bears only calls Discogs with your own token, so you've agreed to its terms under
  your own account. A cover you pick from Discogs is saved into your own files. Discogs results
  in cover search carry "Data provided by Discogs", linked to the release's page.

  This application uses Discogs' API but is not affiliated with, sponsored or endorsed by
  Discogs. "Discogs" is a trademark of Zink Media, LLC.

Bears isn't affiliated with, sponsored or endorsed by any of these services.

## Troubleshooting

Bears' log is where every refusal and failure shows up: `docker compose logs bears`.

- **"Bears can't start: set BEARS_..."**: a required setting is missing. The three Navidrome
  ones must all be set.
- **"Bears can't start: X is no longer read; set Y instead."**: a setting was renamed or
  removed. Set the new one in compose or `.env` and remove the old one.
- **"Bears can't write to ..." or "... doesn't exist"**: a folder is missing, or owned by
  someone other than Bears' `user:`. The message ends with the fix; see
  [User and folder ownership](#user-and-folder-ownership).
- **"Bears can't start: /data/... isn't mounted from the host"**: that folder has no `volumes:`
  line in Bears' compose service (or a typo in its path inside the container). Add the mount
  the message names; what Bears wrote there would otherwise have stayed inside the container.
- **"This database was written by a newer Bears"**: you went back to an older version. Run the
  newer one again, or restore a backup from `/app/state/backups`.
- **The page says "Bears doesn't answer to this address"** (400): you reached Bears by a name
  not in `BEARS_ALLOWED_HOSTS`, or a proxy didn't pass `Host` on. See
  [Reverse proxies](#reverse-proxies).
- **A change fails with "Bears only takes changes from its own pages."** (403): the request came
  from another site's page, or a proxy rewrote `Origin`. Reach Bears by the name the page is
  served under.
- **A Soulseek download fails with "slskd finished the file, but it isn't in ..."**: slskd's
  downloads folder isn't the same host folder as Bears' `/data/downloads`. See
  [Sharing folders with slskd](#sharing-folders-with-slskd).
- **"AcoustID isn't set up"**: set `BEARS_ACOUSTID_USER_KEY`. Without it, Incoming tracks are
  matched by their tags only, and Soulseek downloads aren't checked. "AcoustID refused your
  user key" means the key is wrong: check it at acoustid.org/api-key.
- **A Library edit says it's waiting for Navidrome**: Bears can't reach Navidrome at
  `BEARS_NAVIDROME_URL`, or the account was refused. An edit that also moves files waits for a
  Navidrome rescan between its two steps, so Navidrome keeps each track's ID; it carries on once
  Navidrome answers.
- **Navidrome doesn't show what you just accepted**: Bears asks Navidrome to rescan after each
  change. Check the log for a failed rescan, and that Navidrome's music folder is the same host
  folder as Bears' `/data/library`.
