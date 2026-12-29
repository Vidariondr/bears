# 04: Importer layout: header band, two columns, list rows, Recently handled modal

**What to build:** the importer page gets its new layout, with functionality unchanged. See `docs/specs/ui-rework.md`.

- The detail panel's top becomes a header band that stays visible while you scroll, holding the cover thumbnail, title, source path, a compact player (seekbar about 20rem at most) and the action buttons (Accept / Reject / Edit, plus whatever appears today).
- The page content is capped at about 80rem and centred.
- On wide screens the detail body splits into two columns: the Candidate list on one side, the tag comparison and Existing album on the other. It stacks into one column on narrow screens.
- Incoming list rows show a cover thumbnail (or a placeholder) and a colored status dot for matching / awaiting review / error / no match.
- Recently handled moves into a modal opened by a button in the importer's page header. Undo works inside it, and the modal closes with Esc, the close button or a click outside it.

The user isn't sure about the header band that stays visible while you scroll; keep it easy to revert.

**Blocked by:** 01

**Status:** resolved

- [x] Accept and Reject stay visible while scrolling a long Candidate list
- [x] The seekbar never exceeds about 20rem, even on a wide monitor
- [x] Two columns on wide screens, one on narrow screens, and no sideways scrolling at phone width
  (the importer itself fits at 390px; the module nav row in the app header still overflows by
  ~26px there, left for the header/nav work in 06)
- [x] Every Incoming list row shows a thumbnail and a status dot matching its state
- [x] Recently handled is only reachable through the modal; Undo from the modal restores the track for review
- [x] Every existing flow still works when walked through in the browser: select/switch track, switch Candidate, play, manual search, manual edit, Accept, Replace anyway, Reject, Retry, Rescan
- [x] Never more than one audio player on the page after switching tracks
- [x] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [x] `pnpm lint` and `pnpm build` pass
