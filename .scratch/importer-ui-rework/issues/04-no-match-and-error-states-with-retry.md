# 04: "No match found" and error states, with Retry

**What to build:** Two distinct detail-panel states. (1) "No match found": when an Incoming track's only Candidates are the tags-only / filename fallbacks, the panel says so plainly and puts manual entry and search front and centre. (2) Error: when matching crashed, the panel shows the error message with Retry and Reject. Retry re-enqueues matching for that Incoming track (back to still-matching in the list). Manual tagging is not offered for errored Incoming tracks — the file most likely can't be read or written.

See spec: `.scratch/importer-ui-rework/spec.md`, slices 3–4.

**Blocked by:** 02 (List + detail layout with the Candidate list)

**Status:** ready-for-agent

- [ ] "No match found" state shown iff no Candidate comes from a real source (only tags-only/filename)
- [ ] Error state shows the stored error message, Retry, and Reject
- [ ] New Retry action: only valid for errored Incoming tracks; clears the error and re-enqueues matching
- [ ] HTTP-seam tests: retry on an errored Incoming track re-enqueues and changes state; retry on a non-errored one is refused
- [ ] `uv run pytest` and `pnpm build` green
