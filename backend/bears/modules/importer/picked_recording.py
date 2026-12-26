"""A file downloaded for a Discovery request (issue 40): the Download request carries the
MusicBrainz recording the user picked, and that recording's Candidate is served first, not
pinned. Matching looks the recording up when no source proposed it (`matcher`); when AcoustID
heard the audio as other recordings only, the list keeps its usual order and the review page
warns instead. Computed each time the row is served, like `requested_files`, so a request closed
or cancelled since leaves an ordinary Incoming track."""

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library.download_requests import arrived_request
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import TrackCandidate

NOT_PICKED_WARNING = "This doesn't sound like the recording you picked in Discovery."
# The source whose Candidates are the recordings AcoustID heard in the audio.
_HEARD_SOURCE = "acoustid+musicbrainz"


async def picked_recording(session: AsyncSession, pending: PendingImport) -> str | None:
    """The recording the user picked in Discovery, while the Incoming track's Download request
    for it is open; None for any other file (a Library request, no recording id)."""
    if pending.download_request_id is None:
        return None
    request = await arrived_request(session, pending.download_request_id)
    if request is None or request.track_id is not None or request.album_key is not None:
        return None
    return request.recording_id or None


async def picked_first(
    session: AsyncSession, pending: PendingImport, stored: list[TrackCandidate]
) -> tuple[TrackCandidate | None, str | None]:
    """The picked recording's best Candidate among `stored`, to serve first, and the review's
    warning: when AcoustID heard only other recordings, no Candidate goes first and the warning
    says so. Without an AcoustID answer, the picked one goes first."""
    picked = await picked_recording(session, pending)
    if picked is None:
        return None, None
    heard = {c.musicbrainz_trackid for c in stored if c.source == _HEARD_SOURCE}
    heard.discard(None)
    if heard and picked not in heard:
        return None, NOT_PICKED_WARNING
    return next((c for c in stored if c.musicbrainz_trackid == picked), None), None
