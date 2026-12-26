# 48: A member's own Reject or Retry, and Undo of Reject album, aren't refused while Accept album runs

**What's wrong:** while an Accept album job runs, the album's own actions get a 409 (album-review
review fix, `importer/album_state.py`), but a member's single-track Reject or Retry
(`service.reject_pending`, `service.retry_pending`) and Undo of a Reject album
(`album_accept.undo_reject_album`) still go through. The album row's version column prevents
lost updates to its state, but a member rejected mid-run may still be in the job's plan.
Deferred by the review fix on 2026-12-26.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage
