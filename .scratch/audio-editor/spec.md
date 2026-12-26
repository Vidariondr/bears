# Spec: Audio editor — Trim a Library track

Status: resolved (implemented, merged 2026-12-24, manual-tested)

## Problem Statement

Some tracks in the user's Library have audio they don't want: dead air before the song starts, a
long silent tail, a false start, a DJ's talk-over, or an end that cuts off abruptly. Today Bears
can only replace a bad track as a whole (Redownload); trimming it means leaving Bears for a
separate audio tool. That tool may change the format or bitrate, drop or rewrite tags and cover
art, or move the file, and Navidrome may lose the track's favorites and playlist entries as a
result. The Audio editor exists only as a placeholder page, and the Library's "Send to audio
editor" button leads nowhere useful.

## Solution

An **Audio editor** (GLOSSARY.md) where the user makes a **Trim** of one Library track:

- It opens only Library tracks, from the Library track modal's "Send to audio editor" button.
  The nav entry stays; without a track, the page points the user to the Library.
- The user cuts from the start and/or the end, and adds a fade in from the new start and/or a
  fade out to the new end.
- A waveform of the whole track shows the result. Two close-ups, one for Start and one for End,
  are where cuts and fades are set precisely.
- The user hears the result before saving. Play follows the cut and fades live. "Play the start"
  and "Play the end" audition the cuts. Trim silence suggests cut points where the audio starts
  and ends.
- Saving keeps the format, the quality settings, the file's place, and every tag and picture.
  Only the track gain is measured again. A Trim is a Library edit like any other: it appears in
  Recent edits and can be undone for 7 days.

The layout was chosen from prototypes. Variant B, "Edges first", was tried in four rounds and is
captured on the branch `prototype/audio-editor-layout` (commit `87ee468`). Run it with
`pnpm dev` and open `/audio-editor?track=<id>`; it is the default variant.

## User Stories

Opening a track

1. As a Library user, I want a "Send to audio editor" button in a track's modal, so that I can
   trim the track I'm looking at.
2. As a Library user, I want that button disabled with "Waiting for Navidrome to rescan" while
   the track has a Pending move, so that I don't start an edit that can't be saved.
3. As a user who opens the editor's link for a track with a Pending move anyway (an old tab, a
   bookmark), I want to be told it's waiting for Navidrome to rescan, with a way back to the
   Library, rather than an editor that can't save.
4. As a user, I want the Audio editor entry in the navigation to tell me to open a track from the
   Library when no track is chosen, so that I know where editing starts.
5. As a user, I want a clear message when the track no longer exists, so that a stale link
   doesn't show a broken editor.
6. As a user, I want the editor to show the track's title, artist, format and bitrate, so that I
   know what I'm editing.
7. As a user, I want the Library's floating preview player to close when the editor opens, so
   that only one thing is playing.
8. As a user with the audio editor module turned off, I want no "Send to audio editor" button,
   so that I'm not sent to a page that doesn't work.

The waveform

9. As a user, I want a waveform of the whole track across the top, so that I can see where the
   silence and the music are.
10. As a user, I want the parts I've cut away shown faded on every waveform, so that I can see
    what will be left.
11. As a user, I want the waveform drawn the way the result will sound, so that I can see a fade
    as the waveform shrinking towards the cut.
12. As a user, I want the waveform of a long track (an hour-long mix) to appear quickly, so that
    I'm not waiting on the editor.
13. As a user, I want two boxes on the whole-track waveform showing what the Start and End
    close-ups show, so that I know where each close-up is looking.
14. As a user, I want to drag a box from anywhere inside it, so that it is easy to grab.
15. As a user, I want a box to carry its cut point with it, keeping the cut's place in the
    close-up, so that I can make a rough cut by dragging a box.
16. As a user, I want a box to stop where its cut point has to stop (the track's ends, the
    shortest allowed result), and the Start box never to pass the End box, so that a box and
    its cut point never come apart.
17. As a user, I want a click inside a box that doesn't drag to move the playhead, so that the
    boxes don't get in the way of seeking.
18. As a user, I want grips on the edges of each box, so that I can see the boxes can be moved.
19. As a user, I want the cut points shown as markers on the whole-track waveform, so that I can
    see the whole cut at a glance.

The Start and End panels

20. As a user, I want a Start panel and an End panel side by side (stacked on a phone), each with
    its own close-up, so that I can work on each edge in detail.
21. As a user, I want to drag the cut point in a close-up by a thick yellow line with a grip tab,
    so that it is easy to see and grab.
22. As a user, I want to drag the fade length in a close-up by a round knob on the fade curve,
    with the faded stretch tinted, so that fades are easy to see and grab.
23. As a user, I want a handle to grow and show its value ("Start 0:02.45", "Fade in 3.0 s")
    while I hover or drag it, so that I know exactly where it is.
24. As a user, I want a close-up's handles to stop at the close-up's edges, so that I never drag
    a handle out of sight.
25. As a user, I want a close-up to show only what its box shows, so that it moves only when I
    move its box (and after Trim silence, Reset or Save).
26. As a user, I want to type the cut point (m:ss.cc) and the fade length (seconds) in each panel,
    so that I can set exact values.
27. As a user, I want −/+ buttons that nudge each value by 0.1 s, so that I can fine-tune without
    dragging.
28. As a user, I want a click on a close-up away from its handles to move the playhead, so that I
    can listen from a particular moment.

Limits

29. As a user, I want the result never to be shorter than 1 second, so that I can't cut a track
    to nothing by accident.
30. As a user, I want the fades together never to be longer than what's left, so that the
    fades never overlap.
31. As a user, I want handles, typed values and nudges to stop at those limits rather than show
    an error, so that editing stays smooth.

Listening

32. As a user, I want a Play/Pause button that plays the result as it will sound, cuts and fades
    included, so that I hear what I'll get before saving.
33. As a user, I want my changes to be heard immediately while playing, without waiting for
    anything to render, so that I can try things quickly.
34. As a user, I want the playhead shown on every waveform and the time shown next to Play, so
    that I know where I am.
35. As a user, I want "Play the start" to play the first few seconds from the new start, fade
    included, so that I can check the cut without scrubbing.
36. As a user, I want "Play the end" to play the last few seconds up to the new end, fade
    included, so that I can check the end too.
37. As a user editing an AIFF file, I want the preview to work even though browsers can't play
    AIFF, so that every Library format can be trimmed.

Trim silence and Reset

38. As a user, I want a Trim silence button that moves Start and End to where the audio actually
    begins and ends, so that removing dead air takes one click.
39. As a user, I want Trim silence only to suggest the cut points, so that I can check them and
    adjust before saving.
40. As a user, I want a Reset button that puts the cut back to the whole track, so that I can
    start over.
41. As a user, I want the footer to show the track's length now and after the Trim, so that I
    know how much I'm removing.

Saving

42. As a user, I want a Save button, enabled only when something has changed, so that I don't
    make empty edits.
43. As a user, I want the trimmed file in the same format with the same quality settings, so that
    my library stays consistent.
44. As a user, I want a lossless file to stay lossless, so that trimming costs nothing in
    quality.
45. As a user, I want a lossy file re-encoded only once, with the same codec, bitrate, sample rate
    and channels, so that the quality loss is as small as it can be.
46. As a user, I want every tag, including lyrics, composer, other taggers' tags and the Embedded
    cover, kept exactly, so that trimming never loses metadata.
47. As a user, I want the track gain measured again after a Trim, so that the volume levelling
    stays correct for the new audio.
48. As a user, I want the file to keep its name and folder, so that Navidrome keeps the track's
    favorites, ratings and playlist entries.
49. As a user, I want a spinner and a disabled Save while it saves, so that I know it's working,
    even on a long track.
50. As a user, I want a clear error if saving fails, with the track left as it was, so that a
    failure never damages my file.
51. As a user, I want a "Trimmed" notice with Undo and "Back to the Library" after saving, so that
    I can take it back or move on.
52. As a user, I want the editor to stay open on the trimmed track with a fresh waveform and the
    cut reset to the whole new length, so that I can trim again if I need to.
53. As a user, I want each further Trim to be its own edit with its own Undo, so that I can take
    back one step at a time.

Undo and history

54. As a user, I want a Trim listed in the Library's Recent edits as "Trim", with what was cut and
    faded, so that I can tell my edits apart.
55. As a user, I want to undo a Trim from Recent edits or from the editor's notice, with the same
    warnings as any Undo, so that the original audio comes back.
56. As a user, I want the original audio kept for 7 days like any edit's, so that I have time to
    notice a mistake.

Leaving

57. As a user, I want to be asked "Discard your changes?" when I leave the editor (a link, the
    nav, closing the tab) with unsaved changes, so that I don't lose work by accident.
58. As a user, I want the "Back to the Library" link to say it discards my changes when I have
    unsaved ones, so that I'm not surprised.

## Implementation Decisions

Module and boundaries

- The `audio_editor` module is built out from its stub. Its backend imports only from
  `bears.core` and itself (`docs/architecture.md`); its router stays behind
  `BEARS_MODULE_AUDIO_EDITOR_ENABLED` and its prefix stays `/api/audio-editor`.
- It reaches the Library through the core handoff the Library already built (Library ticket
  32): `track_for_editing(track_id)` for the file and whether it is editable, and
  `replace_track_audio(track_id, new_file, label)` to save. Undo goes through the core edit
  engine's `preview_undo` / `undo`, like the Library's Recent edits. Nothing from
  `bears.modules.library` is imported.
- The editor's frontend may use the shared frontend helpers (the module flags, the floating
  player's state). Its server calls go to its own router only.

API (all under `/api/audio-editor`)

- `GET /tracks/{id}`: what the editor needs to open the track. That is title, artist, format,
  bitrate, sample rate, channels and length (read from the file), and `editable` plus `reason`
  from `track_for_editing`. 404 for a track not in the Library. The frontend shows the reason
  ("Waiting for Navidrome to rescan") instead of the editor when it's not editable.
- `GET /tracks/{id}/peaks`: the waveform. Min/max pairs at a fixed 100 per second of audio,
  every channel folded into one, decoded with ffmpeg and sent compactly (a binary body of signed
  bytes, or an equivalent). The client draws both the overview (down-sampled) and the 10-second
  close-ups (about 1,000 pairs) from the same data. An hour-long track is about 720 kB.
- `GET /tracks/{id}/audio`: the preview stream, with Range support so the player can seek. AIFF
  (which browsers can't decode) is transcoded to FLAC for the preview. Every other format is
  sent as is.
- `GET /tracks/{id}/silence`: Trim silence's suggestion, `{start, end}`: where the audio first
  and last rises above −50 dBFS (ffmpeg `silencedetect`), padded by 0.05 s. The whole track when
  there's no silence to cut.
- `POST /tracks/{id}/trim` with `{start, end, fade_in, fade_out}` in seconds: saves a Trim and
  returns the edit's entry id and the new length. 422 when the cut breaks a rule (the result is
  shorter than 1 s, the fades don't fit, a value is out of range, or nothing changes). 409 for
  `EditRefused` (Pending move, file changed outside Bears). 500 for `EditFailed` or a render
  failure, in which case nothing changed.
- `POST /edits/{entry_id}/undo` (with a dry-run/confirm pair matching the Library's Undo): the
  notice's Undo, through the engine's `preview_undo` / `undo`.

The cut rules (prototyped)

- A cut is `{start, end, fadeIn, fadeOut}` in track seconds. Rules: `0 ≤ start`,
  `end ≤ length`, `end − start ≥ 1 s`, and `fadeIn + fadeOut ≤ end − start`. The backend checks
  them on save (422). The frontend keeps every handle, typed value and nudge within them, so the
  user never meets the error.
- Fades use one fixed quarter-sine curve (ffmpeg `afade curve=qsin`). The fade in starts at the
  new start and the fade out ends at the new end. The browser's preview uses the same curve. From
  the prototype:

  ```ts
  function gainAt(cut: Cut, t: number): number {
    if (t < cut.start || t > cut.end) return 0
    let g = 1
    if (cut.fadeIn > 0 && t < cut.start + cut.fadeIn) g *= Math.sin(((t - cut.start) / cut.fadeIn) * (Math.PI / 2))
    if (cut.fadeOut > 0 && t > cut.end - cut.fadeOut) g *= Math.sin(((cut.end - t) / cut.fadeOut) * (Math.PI / 2))
    return g
  }
  ```

- Moving a box moves its cut point by exactly the same amount, so they never come apart. The box
  stops where its cut has to, and the Start box can't pass the End box. From the prototype
  (`view` holds each box's left edge, `place` keeps a box inside the track):

  ```ts
  let delta = place(f) - view[edge]
  if (edge === 'start') {
    delta = Math.min(delta, c.end - MIN_LENGTH - c.start, view.end - view.start)
    delta = Math.max(delta, -c.start)
  } else {
    delta = Math.max(delta, c.start + MIN_LENGTH - c.end, view.start - view.end)
    delta = Math.min(delta, duration - c.end)
  }
  // then move both the box and the cut point by delta
  ```

- A close-up shows a 10-second window, or the whole track if it's shorter. The windows start
  centred on the cut points. A window moves only when its box is dragged, when Trim silence,
  Reset or Save sets a new cut (they re-centre both), or when a typed or nudged cut point lands
  outside it (that window re-centres on it). A drag inside a close-up clamps to what it
  shows.
- A press on a box starts moving it only after the pointer travels 4 px. A press that doesn't
  travel is a click, which seeks.

Rendering a Trim

- In the request, not a job. ffmpeg runs with a generous timeout (10 minutes). The frontend shows
  a spinner and disables Save until the request returns.
- ffmpeg writes to a scratch file of the module's own, outside the music folder, in the same
  container and extension. The cut is sample-accurate (`atrim` on decoded audio, not a
  keyframe seek), with `afade` for the fades and no metadata of ffmpeg's own (`-map_metadata -1`).
- Same quality, by format:
  - FLAC, WAV, AIFF and ALAC are lossless: the same codec, sample rate, channels and sample
    format/bit depth.
  - MP3, AAC (m4a), Vorbis and Opus are lossy: the same codec, sample rate and channels, and
    the bitrate matched to the source. A constant-bitrate source is encoded at the same rate. A
    variable-bitrate source stays variable, aimed at the source's average bitrate.
- Then the original file's whole tag block is copied onto the scratch file: every frame or
  field, pictures included, in the format's own tag container (ID3, Vorbis comments with FLAC
  pictures, MP4 atoms). This is needed because `replace_track_audio` rewrites only Bears' own
  fields (`TrackTags`); anything else on the new file survives only if the file already carries
  it.
- Then track gain is measured and written on the scratch file with `bears.core.replaygain`, as
  Accept does. Album gain, if the file has it, is kept as copied.
- Then `replace_track_audio(track_id, scratch, label)` swaps the file in. The path is unchanged
  and the old audio is set aside for 7 days. The track is re-registered, and the edit appears in
  Recent edits with Undo.
- The label starts with "Trim", names the track (its title, else its file name) and says what
  was done, e.g. "Trim “Debaser”: 0:04.2 off the start, 3 s fade out" (audio-editor-backlog 03). The implementer checks what in the Library reads the label (Recent edits,
  `editOutcome`) before choosing the format.
- Navidrome PID rule: a Trim changes no PID-contributing tag and doesn't move the file, and
  ReplayGain is exempt (`docs/navidrome-pid.md`), so no `check_pid_impact` result needs showing.
  This matches the module README. Tags are copied unchanged, so a different tag couldn't slip in
  either.
- Scratch files are removed when a render fails. On success the edit engine moves the scratch
  file into place.

The page (variant B, "Edges first", round 4 of the prototype)

- Header: the track's title, artist, format and bitrate, and a "Back to the Library" link, which
  reads "Back (discard changes)" when there are unsaved changes.
- The whole-track waveform at full width, about 96 px tall:
  - the cut points as thin yellow markers, and the cut-away parts faded;
  - the playhead;
  - two boxes labelled "Start close-up" and "End close-up", with dark grips on both edges of
    each. A box drags from anywhere inside it, and a click seeks.
  - The cut itself has no handles here.
- Under it: Play/Pause, the playhead time over the track length, and a one-line hint.
- Two panels, Start and End: side by side from `md` (768px), stacked below it. Each panel has:
  - its title and a "▶ Play the start" / "▶ Play the end" button (about 5 s from the new start,
    or the last 5 s up to the new end);
  - a 150 px close-up holding the yellow cut line with its grip tab and the round fade knob on
    the fade curve, with the faded stretch tinted;
  - the cut-point field (m:ss.cc) and the fade-length field (seconds), each with −/+ 0.1 s
    nudges.
- A Save bar that sticks to the bottom of the content column (not the window), so it never
  covers the side rail or its theme switcher. On phones it sits above the bottom navigation. It
  holds "<length now> → <length after>", Trim silence, Reset (when changed) and Save (when
  changed).
- After a save, a notice ("Trimmed: now m:ss long") with Undo and "Back to the Library".
- Colours come only from the named tokens (the pre-commit colour check). Waveforms are drawn on a
  canvas and redraw when the theme changes.
- Opening the editor closes the Library's floating player. The editor's own player is the page's
  only audio player (the smoke check fails on a second one).
- Leaving with unsaved changes asks first: in-app navigation through the router's blocker,
  closing or reloading the tab through `beforeunload`.

Preview playback

- The page plays the preview stream through one `<audio>` element routed through a Web Audio
  gain node. The gain follows the cut's `gainAt` curve for the current playback time. Playback
  starts at the new start, or the playhead if it's inside the cut, and stops at the new end.
  Changes to the cut apply while it plays.
- Trim silence calls the silence endpoint and sets Start and End from it. Nothing is saved.

Library side

- The track modal's existing "Send to audio editor" link is disabled while the track has a
  Pending move, with the reason as its title. Today its comment says the editor opens such
  tracks read-only; that's dropped (decision Q14: such a track doesn't open).

Docs

- The module README's "Editing a Library track" section is updated: a track with a Pending move
  doesn't open, tags are copied in full, track gain is re-measured, and the label carries the
  details.
- GLOSSARY.md already has **Audio editor** and **Trim** (added with this spec).

## Testing Decisions

- Good tests check what the user or another module sees through a seam: HTTP responses and the
  files on disk for the backend, return values for pure frontend logic. They never check private
  helpers or how ffmpeg was called.
- Backend, through the module's HTTP API, with real ffmpeg on generated audio (the `tone_file`
  fixture, extended or joined by a fixture that makes a tone with silence at each end). Prior
  art: the Library's `test_track_audio_http.py` and the "Audio replaced in place" tests in
  `tests/core/test_library_edits.py`. Cases:
  - opening: editable track, unknown track (404), track with a Pending move (not editable,
    with the reason);
  - peaks: about 100 pairs per second of audio, and louder audio gives larger values;
  - the preview stream: Range requests work, and AIFF comes back as FLAC;
  - silence: the suggestion finds the silent ends of a tone padded with silence;
  - saving, for each lossless format and for each lossy one:
    - the new length is `end − start` (within a frame for lossy formats);
    - the codec, sample rate, channels, and bit depth or bitrate match the source's;
    - every tag, including a non-Bears one (lyrics or a TXXX/custom field) and the Embedded
      cover, reads back identical;
    - the track gain changed when the loudness did;
    - the path is unchanged;
    - Recent edits shows the Trim;
    - Undo brings back the original bytes;
  - refusals: a cut shorter than 1 s, fades that don't fit, and an unchanged cut give 422. A
    Pending move gives 409, and the file is untouched.
- Frontend, Vitest on pure logic beside it (no DOM, no components). Prior art: the Library's
  `*.test.ts` files such as `trackForm.test.ts`. Cases:
  - the cut rules (each handle's and field's limits);
  - the box move (the cut rides along, boxes never cross, they stop at the cut's limits);
  - `gainAt`;
  - time parsing and formatting;
  - down-sampling peaks for the overview.
- Smoke check: a scenario that opens the editor on a seeded track and fails on a console error
  or a second audio player. Prior art: the Library scenarios in
  `backend/bears/tests/smoke/scenario.py`.
- No `-m live` test is needed: no outside service is involved.

## Out of Scope

- Cutting out the middle of a track, splitting a track in two, or joining tracks.
- Volume changes other than the fades: normalising, gain, EQ, effects.
- Choosing a fade's curve shape.
- Converting format or changing bitrate. The format and quality always stay the same.
- Editing a file that isn't in the Library (an Incoming track, a download).
- Editing several tracks at once.
- Rendering a server-side preview file. The preview is the live in-browser one.
- Zooming the waveform beyond the fixed 10-second close-ups.
- Running a Trim as a background job.
- Lossless trimming of lossy files by copying the untouched middle (decision Q2 chose one full
  re-encode).

## Further Notes

- Decisions came from a grilling session on 2026-12-23 (Q1–Q16) and four prototype rounds of
  variant B on `prototype/audio-editor-layout`. The prototype decodes the whole file in the
  browser, which the real editor replaces with server peaks (decision Q4). It is reference for
  look and interaction only, not code to promote.
- The Docker image already installs ffmpeg. The implementer confirms that the image's ffmpeg has
  the encoders this needs (libmp3lame, libopus, libvorbis, the native aac encoder, flac, alac)
  and quotes `ffmpeg -encoders` in the issue. The same goes for the dev shell's ffmpeg.
- An Undo of a Trim restores the old audio and, with it, the old track gain, since the gain is
  in the old file's tags.
