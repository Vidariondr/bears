# 03: The "–" for "No preview found" isn't clear

**What's wanted:** when a track has no preview, the user should be told plainly. Today the ▶
quietly becomes a muted "–" (`PlayCell` in `frontend/src/modules/discovery/PlaylistPage.tsx`:
`title="No preview found"`, so the words only show as a hover tooltip, which a phone never shows).

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

## Found at /manual-test

Commit tested: `24496dd`. Case "No preview found" (steps quoted in discovery-backlog 02):

> Expected: **Piercing Light**: after a moment, the button becomes a "–" whose tooltip says "No
> preview found". [...] It stays a "–" until you leave the page.

Result: fail. The user's note:

> no preview for yeah!. Also - is not really intuitive to mean no preview. Maybe a toast notificatiion?

Open questions for triage: a toast (does the app have one yet?) or a visible label on the row,
and does the "–" stay after it?
