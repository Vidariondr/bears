# 07: Playback

**What to build:** The detail panel gets a player (play/pause, seek bar) so the user can listen to an Incoming track before Accepting or Rejecting. The backend streams the file from the import folder with HTTP range support so seeking works, and only serves files that belong to a known Incoming track — never an arbitrary path. Formats the browser can't play (AIFF) show "preview not available".

See spec: `.scratch/importer-ui-rework/spec.md`, slices 3–4.

**Blocked by:** 02 (List + detail layout with the Candidate list)

**Status:** ready-for-agent

- [ ] Streaming endpoint keyed by Incoming track id, with correct content type and range (206) support
- [ ] Unknown id → 404; no path parameter that could escape the import folder
- [ ] Player in the detail panel; switching Incoming track stops the previous playback
- [ ] AIFF shows "preview not available" instead of a broken player
- [ ] HTTP-seam tests: full response, range response, unknown id
- [ ] `uv run pytest` and `pnpm build` green; manually verified in a browser with FLAC and MP3
