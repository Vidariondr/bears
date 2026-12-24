# 02: "Discard your changes?" should be a centred dialog over a dimmed page

**What's wrong:** the editor asks "Discard your changes?" (leaving with unsaved changes, and the
"Trimmed" notice's Undo with unsaved changes) in an inline alert row: inside the sticky Save bar
at the bottom (`frontend/src/modules/audio-editor/index.tsx:420-423`) or inside the notice
(`index.tsx:207-208`). Clicking a link at the top of the page puts the question at the bottom,
where the user has to look for it. The app already has centred modal dialogs that dim the page
(`frontend/src/shared/dialog.ts`, used by `discovery/ConfirmDelete.tsx` and the Library's
modals); the question belongs in one, with **Discard** and **Keep editing**.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Found at `/manual-test` of `.scratch/audio-editor/` on 2026-12-24, commit `0ca5832`, case
"Leaving with unsaved changes": change **Start**, click **Library** in the navigation, then
**Back (discard changes)**. Expected: "Discard your changes?" with **Keep editing** and
**Discard**. Everything worked; user's note, verbatim:

> the keep editing discard window should open in the middle, while dimming the background. It
> took me a second to find where the button was. The rest works as intended

Regression case: "Audio editor: Discard your changes? is a dialog" in
`docs/manual-test-cases.md`.
