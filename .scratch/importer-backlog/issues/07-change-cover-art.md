# 07: Cover art on Accept, and changing it

**What to build:** Accept writes cover art, which nothing does today, following a library-wide **Cover art mode**, and the detail panel lets the user pick a **Chosen cover** first. Terms are in `GLOSSARY.md`.

**Blocked by:** None (can start immediately)

**Status:** resolved (implemented 2026-12-17, see `.scratch/cover-art/issues/`)

## Cover art mode (global setting, default: embedded)

A new setting next to `library.layout_template`, changeable in Settings.

**Embedded mode**, without a Chosen cover:
- If the file already has an Embedded cover, Accept keeps it.
- If it has none, Accept embeds the selected Candidate's cover.

**Embedded mode**, with a Chosen cover: Accept replaces the front-cover picture with it and leaves any other embedded pictures (back cover, booklet) alone.

Embedded mode never touches Folder covers. If the album folder already has one, the caption warns "Navidrome will show the folder cover", because Navidrome's default priority puts `cover.*`/`folder.*`/`front.*` before embedded art.

**File mode**, without a Chosen cover:
- If the album folder already has a Folder cover (`cover.*`, `folder.*` or `front.*`, any case), Accept leaves it alone.
- Otherwise Accept writes `cover.<ext>`, taking the image from the first of these that exists: the selected Candidate's cover, then the file's own Embedded cover.

**File mode**, with a Chosen cover: Accept writes it as the album's Folder cover and overwrites an existing one. This changes the cover for every track in the album, and the UI labels it "Replace album cover".

In file mode the Embedded cover is cleared every time: all embedded pictures, back covers and booklet scans included. This happens only after the Folder cover exists (or when there was no art at all), so art is never lost.

## Images

- Bears accepts only JPEG and PNG, detected by magic bytes. It does no re-encoding and adds no Pillow. Anything else is turned away with a clear message.
- The Folder cover is named `cover.jpg` or `cover.png`, to match the bytes.
- Candidate covers use high-res URLs: iTunes `100x100bb` → `1200x1200bb`, and Deezer `cover_xl`. MusicBrainz and AcoustID Candidates get a cover from the Cover Art Archive, using the release id.

## UI

- **The detail band shows the cover Accept will produce**, not the Candidate's cover. A caption gives the source, the resolution (from the browser's `naturalWidth`/`naturalHeight`) and the action. Examples: "Embedded · 1000×1000 · kept", "From iTunes · 1200×1200 · will embed", "Folder cover · already in album · embedded will be cleared", "Will replace album cover". By default nothing existing is replaced.
- **"Change cover" modal**. Every tile shows its source and resolution. The tiles are:
  - the current Embedded cover, shown as an empty tile when there is none
  - the album's current Folder cover, shown as an empty tile when there is none or the album is new
  - every Candidate's cover
  - cover search results: iTunes album search, Deezer album search, and the Cover Art Archive through a MusicBrainz release search, with no API keys. The query is pre-filled with album artist + album from the selected Candidate and can be edited.
  - an upload drop zone
  - a URL box
  - "Use default", which clears the Chosen cover

## Behaviour

- **A Chosen cover is downloaded and checked when it's picked**, then stored in Bears' data folder until the track is accepted or purged. A bad URL or format fails right there in the modal.
- **A Chosen cover stays when the user selects a different Candidate**, until they press "Use default".
- **A cover failure never blocks Accept.** If the default cover can't be downloaded, Accept falls back per the rules above and shows a warning.
- Recently handled doesn't record a cover outcome.

## Acceptance

- [ ] Cover art mode setting (embedded/file), default embedded, editable in Settings
- [ ] Embedded mode: an existing Embedded cover is kept; a missing one is filled from the Candidate; a Chosen cover replaces it
- [ ] File mode: an existing Folder cover is kept; otherwise `cover.<ext>` is written from the Candidate cover, falling back to the Embedded cover; a Chosen cover overwrites it; the Embedded cover is always cleared, and only after the Folder cover exists
- [ ] High-res Candidate covers; MusicBrainz and AcoustID Candidates get Cover Art Archive covers
- [ ] The detail band previews the resulting cover with source, resolution and action caption
- [ ] The Change cover modal includes current Embedded and Folder covers (empty tiles when missing), Candidate covers, search, upload, URL, and Use default
- [ ] Smoke check covers the modal with fake cover-search sources (no network)

Discogs as a search source: issue 12.
