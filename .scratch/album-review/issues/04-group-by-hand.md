# 04: Put single Incoming tracks together by hand

**What to build:** every row under **Single tracks** gets a tick box. With two or more ticked,
a bar shows "N picked · **Review as an album**", which makes them an Incoming album "grouped by
hand" and opens its panel. Spec: `.scratch/album-review/spec.md` (Decisions "By hand",
"Requested files never join"; Layout "The list is split by folder").

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-26; manual check pending)

- [x] Ticking two or more single Incoming tracks and **Review as an album** makes an Incoming
      album of them, stored like a folder's (with no folder), shown in the list as its own box
      ("grouped by hand"), and opens it.
- [x] A requested file (one with a Download request: Replacement or pinned Library Candidate)
      can't be ticked; its tick box is disabled with a tooltip saying it already knows where it
      goes.
- [x] A hand-grouped Incoming album behaves like a folder's: album Candidates, placing, Take out,
      Break up, Accept album, Reject album. After Accept album there's no folder to delete.
- [x] HTTP-seam tests: grouping by hand, a requested file refused (4xx), and a hand-grouped
      album accepted.
- [x] A pasted YouTube playlist's files (downloader-backlog 03) can be grouped by hand like any
      loose files; nothing here depends on that issue being built.
- [x] The full pre-commit hook passes.
