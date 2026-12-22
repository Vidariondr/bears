# 40: A file downloaded from Discovery gets its picked recording's Candidate first

**What's wanted:** a Download request made from Discovery carries the MusicBrainz recording id
of the track the user picked (`.scratch/discovery/spec.md`, issue discovery 06). When its file
arrives, the importer could look up that recording and put its MusicBrainz Candidate first, so
the user doesn't have to find the right Release by hand. Today such a request is a plain Incoming
track (`requested_candidate` returns None when the request has no Library target).

**Blocked by:** None (but needs Discovery's "Tick tracks and send them to the downloader" issue built first: until then no request carries a recording id)

**Category:** enhancement

**Status:** needs-triage

Open questions for triage: should the Candidate be pinned like a Replacement Candidate, or only
sorted first? What happens when the file's audio identifies as a different recording (the
downloader fetched the wrong song)?
