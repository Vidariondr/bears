"""The states an Incoming track (a `PendingImport` row) moves through. Stored as plain strings in
the `pending_imports.status` column and served as-is to the frontend."""

from enum import StrEnum


class IncomingStatus(StrEnum):
    SCANNING = "scanning"  # still matching (see `matching_step`)
    NEEDS_REVIEW = "needs_review"  # awaiting review
    ERROR = "error"  # matching failed; can be retried or rejected
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    MISSING = "missing"  # source file disappeared from the import folder


# Statuses listed in Recently handled.
HANDLED_STATUSES = (IncomingStatus.ACCEPTED, IncomingStatus.REJECTED)
# Statuses the watcher no longer tracks: the file is gone from (or set aside in) the import folder.
TERMINAL_STATUSES = frozenset(
    {IncomingStatus.ACCEPTED, IncomingStatus.REJECTED, IncomingStatus.MISSING}
)
# Statuses Reject is allowed from.
REJECTABLE_STATUSES = frozenset({IncomingStatus.NEEDS_REVIEW, IncomingStatus.ERROR})
