# 04: Downloader reacts to a Reject

**What to build:** Rejecting an Incoming track means "wrong file". The downloader should react — redownload from another source, or offer a manual download search. Handoff must go through the jobs table or filesystem (module boundary rule), not a direct call.

**Blocked by:** None — not yet triaged; came out of the importer UI rework grilling (`.scratch/importer-ui-rework/spec.md`, Out of Scope).

**Status:** needs-triage
