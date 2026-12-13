# 02: List + detail layout with the Candidate list

**What to build:** Replace the stacked importer cards with a list + detail layout. A compact list of Incoming tracks (cover, title or filename, state) ordered errors → awaiting review (oldest first) → still matching; still-matching and errored Incoming tracks are visible in the list instead of hidden. Selecting one opens a detail panel with a scrollable Candidate list (cover, title/artist/album, year/track, source, confidence) replacing the dropdown, the current-vs-proposed tag comparison, and the actions. Manual search is an empty box at the bottom of the Candidate list; results are appended (selection never jumps). "Edit manually" stays a form seeded from the selected Candidate ending in "Save & Accept". The browser `confirm()` on a PID conflict becomes an in-page "Replace anyway" confirmation. Accept/Reject auto-advance to the next Incoming track awaiting review. On narrow screens the detail panel stacks under the list.

Uses the existing endpoints only. UI wording follows `GLOSSARY.md` (Incoming track / "incoming", Candidate, Accept, Reject). See spec: `.scratch/importer-ui-rework/spec.md`, slice 4.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] List shows every non-terminal Incoming track in the agreed order; still-matching and errored ones are visible (detail for those can be minimal until 03/04)
- [ ] Selecting a list row opens its detail panel; selection survives the periodic refresh
- [ ] Candidates render as a scrollable list of clickable rows; clicking one updates the tag comparison
- [ ] Search box at the bottom of the Candidate list, empty by default; appended results don't change the current selection's identity, and the first new Candidate is selected after a search
- [ ] Edit manually → form seeded from the selected Candidate → Save & Accept
- [ ] PID conflict on Accept shows an in-page "Replace anyway" confirmation instead of `window.confirm`
- [ ] After Accept or Reject, the next Incoming track awaiting review opens automatically
- [ ] Detail panel stacks under the list at phone width
- [ ] AcoustID-not-configured notice and manual Rescan button still present
- [ ] `pnpm build` green; manually verified against a real import folder
