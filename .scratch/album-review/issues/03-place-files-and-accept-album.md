# 03: Place files by hand, then Accept album or Reject album

**What to build:** the album panel becomes actionable. A file's track can be picked by hand
(from its row or under Not on this Release); a member can be taken out or Rejected; **Break up**
dissolves the Incoming album; **Accept album** puts every member into the library in one
background job; **Reject album** Rejects them all, with Undo. Spec:
`.scratch/album-review/spec.md` (Decisions "Accept album", "It runs as a background job",
"The library check", "After Accept album, the dropped folder is deleted", "No album
ReplayGain", "Reject album"; Layout "The album panel").

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-25; manual check pending)

- [x] Clicking a file in the tracklist opens, inline, its track picker ("Not on this Release"
      or any Release track) and its detail: path, format, length, player, "In the file | Will
      be" (title, artist, album, track), **Take out of album**, **Reject**. The user's
      placements are stored with the Incoming album and survive reloads; choosing another
      Release drops them.
- [x] Take out of album makes the member a single Incoming track; an Incoming album left with
      one member dissolves; **Break up** dissolves it and every member is single.
- [x] **Accept album** is enabled only when every member sits on a track, no track has two
      files, and no member is still matching; otherwise the band says what's holding it back.
- [x] Before Accept album, the library check runs once for all members (today's
      `library-target`, through `bears.core.pid.check_pid_impact`, Navidrome PID rule): files
      whose library path holds a track are listed with their PID verdicts, and Accept album
      becomes **Replace anyway**. Joining an Existing album flags a taken track number per row.
- [x] Accept album runs as a job: each file gets the Release's album-wide tags plus its own
      track's title, artist, Separate artists, disc and number, Leftover tags removed, track
      ReplayGain as today, no album gain; then it moves into one album folder. The panel
      shows "Adding 5 of 14…".
- [x] A failure part-way: the files already moved stay accepted; the rest stay in the
      Incoming album with the error and **Try again**, which resumes; Recently handled says
      "Accepted *Doolittle*, 8 of 14 tracks". Test it at the HTTP seam with a failing move.
- [x] Afterwards the dropped folder is deleted once it holds no audio (its cover, `.cue`,
      `.log`, `.nfo`, `.m3u` with it); a folder still holding audio stays. Only ever inside
      the import folder.
- [x] **Reject album** Rejects every member; Recently handled shows one entry for the Incoming
      album; **Undo** brings the whole Incoming album back.
- [x] Navidrome is asked to rescan once per Accept album, not once per file.
- [x] Smoke: place a file by hand, Accept album, see it in Recently handled; one audio player.
- [x] `docs/importer.md` gains an "Incoming albums" section; `docs/manual-test-cases.md` gains
      cases for Accept album, a file placed by hand, and Reject album with Undo.
- [x] The full pre-commit hook passes.
