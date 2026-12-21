# 01: Folder names Bears renders don't match a Picard-tagged library's Windows-safe names

**What's wrong:** the user's library was laid out by Picard with Windows-compatible names: `:`,
`"` and `?` become `_` (`The Hits_ Chapter One`, `Do I Wanna Know_.flac`). Bears'
`sanitize_component` (`backend/bears/core/library_layout.py:27`) only replaces `/`, `\` and NUL
and keeps the rest, so the default layout renders `The Hits: Chapter One`. A Library edit that
re-lays out a track moves its file whenever the rendered path differs
(`backend/bears/core/library_edits/engine.py:310-332`: `moves_file = new_path != path`), so
editing any track in such an album moves it into a second folder for no reason the user asked
for. The importer's Accept puts new tracks of those albums in the `:` folder too.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Found while picking tracks for `.scratch/manual-env-real-music/` (2026-12-21): the user's library
copy in `test_music/`, rendered with the default template
`{album_artist}/{album}/{track:02d} - {title}.{ext}` through `layout_tags` +
`render_library_path`. 18 of 203 tracks differ only by these characters, e.g.:

```
Backstreet Boys/The Hits_ Chapter One/01 - …   => Backstreet Boys/The Hits: Chapter One/01 - …
Arctic Monkeys/…/01 - Do I Wanna Know_.flac    => …/01 - Do I Wanna Know?.flac
Ansoland Studio/WWE (The Rock _Final Boss XL_ Entrance Theme)/…
                                               => …/WWE (The Rock "Final Boss XL" Entrance Theme)/…
```

`/` already agrees (`AC_DC`), and so does a trailing dot (album artist `Alter.` → folder
`Alter`).

**Proposal (from the grilling):** a setting, "Windows-compatible file names", that replaces
`: * ? " < > |` (and a trailing `.`) with `_` as Picard does; on by default for this user.

Not yet confirmed by hand: that the Library's edit preview shows the move for an otherwise
harmless edit. The manual env seeds a `The Hits_ Chapter One` track for it
(`.scratch/manual-env-real-music/spec.md`).
