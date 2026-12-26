# 49: Cancel an upload keeps the files finished before it

**What's wrong:** clicking **Cancel** in the upload panel stops the file being sent and deletes
its partial copy, but the files of that upload that finished before Cancel stay in the import
folder and the Incoming list. The user expects Cancel to undo the whole upload: none of its
files should be added.

This is what issue 43 asked for ("Cancel, or leaving the page, stops what's left, deletes any
partial file, and keeps the ones already finished", `43-*.md:76-77`) and what
`useUpload` does (`frontend/src/modules/importer/UploadControls.tsx:23`: "Cancel (or leaving
the page) aborts the file being sent, and the server deletes its partial copy. Finished files
stay."). So it's a change of the rule, not a slip: open whether leaving the page mid-upload
should drop the finished files too, and how finished files already matching (or picked up by
the watcher) are taken back.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

## Found at /manual-test

Commit tested: `6927003` (branch `backlog-run`). Case "Importer: Cancel an upload":

> Upload a large folder or several big FLAC files (a few hundred MB in all, so it takes a
> while), and click **Cancel** in the panel while it's partway through (issue 43). [...]

> Expected: the upload stops right away and the panel goes. The files finished before Cancel are
> in the import folder and the Incoming list; the one being sent is not there at all [...]

Result: feels wrong. The user's note:

> I think the canceled ones shouldn't be added to import at all.

The regression case "Importer: Cancel drops the whole upload" checks the new rule; once this is
built, the old case "Importer: Cancel an upload" (which expects the finished files to stay)
gets rewritten or dropped.
