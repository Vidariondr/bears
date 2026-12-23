# 05: Save a Trim (lossless formats)

**What to build:** Save turns the cut and fades into a Trim of a FLAC, WAV, AIFF or ALAC track:
same format and quality, same place, every tag and picture kept, track gain measured again, an
undoable edit in Recent edits. The editor then shows a "Trimmed" notice with Undo and reloads
on the trimmed track. Spec: `.scratch/audio-editor/spec.md` (stories 41–56; "API": `/trim` and
`/edits/{entry_id}/undo`; "Rendering a Trim").

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] `POST /api/audio-editor/tracks/{id}/trim` `{start, end, fade_in, fade_out}` (seconds),
      handled in the request (ffmpeg timeout 10 minutes): 422 when the result would be shorter
      than 1 s, the fades don't fit, a value is out of range, or nothing changes; 409 for
      `EditRefused` (Pending move, file changed outside Bears); 500 for `EditFailed` or a render
      failure, the track left as it was and the scratch file removed.
- [x] Render to a scratch file of the module's own, outside the music folder, same container and
      extension: sample-accurate cut (`atrim` on decoded audio), `afade curve=qsin` fades, no
      ffmpeg metadata (`-map_metadata -1`), same codec, sample rate, channels and bit depth.
- [x] Copy the original file's whole tag block onto it: every frame or field, pictures included
      (ID3 for WAV/AIFF, Vorbis comments + FLAC pictures, MP4 atoms for ALAC). Needed because
      `replace_track_audio` writes back only Bears' own fields (`TrackTags`).
- [x] Measure and write track gain on it with `bears.core.replaygain` (as Accept does); album
      gain, if present, stays as copied.
- [x] Swap it in with `replace_track_audio(track_id, scratch, label)`. The label starts with
      "Trim" and says what was done (e.g. "Trim: 0:04.2 off the start, 3 s fade out"); first check
      what in the Library reads labels (Recent edits, `editOutcome`) and quote it under
      `## Comments`.
- [x] `POST /api/audio-editor/edits/{entry_id}/undo` with the same dry-run/confirm pair as the
      Library's Undo, through the engine's `preview_undo` / `undo`.
- [x] Page: Save in the footer bar, enabled only when changed; spinner and disabled Save while
      saving; an error leaves the editor as it was. After saving: the notice "Trimmed: now m:ss
      long" with Undo (same warnings as Recent edits' Undo) and "Back to the Library"; track
      info, peaks and audio reload; the cut resets to the whole new length; both close-ups
      re-centre.
- [x] The module README's "Editing a Library track" section is updated (a Pending move doesn't
      open; full tag copy; track gain re-measured; the label).
- [x] Backend HTTP tests with real ffmpeg, for FLAC, WAV, AIFF and ALAC: new length = `end −
      start`; codec, sample rate, channels and bit depth match; every tag, including a non-Bears
      one (lyrics or a custom field) and the Embedded cover, reads back identical; track gain
      changed when loudness did; path unchanged; Recent edits shows the Trim; Undo restores the
      original bytes. Refusals: < 1 s, fades that don't fit, unchanged cut (422); Pending move
      (409, file untouched).

## Comments

- Who reads labels (checked before choosing the format): only the Library's Recent edits,
  `frontend/src/modules/library/RecentEdits.tsx`: `<p className="break-words">{e.label}</p>`.
  `editOutcome.ts` never reads the label, and the backend only stores it (`LibraryEdit.label`,
  no length limit) and prefixes "Undo: ". So the label is "Trim: 0:04.2 off the start, 0:01.5
  off the end, 3 s fade out" (parts left out when zero).
- Core fixes: the edit engine reads WAV/AIFF as untagged (like the scan) and writes the track's
  tags onto swapped-in audio only when it doesn't already carry them, so a WAV/AIFF Trim and its
  Undo work and Undo gives back the original bytes for every format.
  `write_track_gain(..., keep_album=True, id3_chunk=True)` keeps album gain and writes into a
  WAV/AIFF ID3 chunk (Accept's call is unchanged).
- Smoke: a seeded FLAC (`TRIM_TRACK`, album "Splices") is trimmed and undone by
  `check_save`.
