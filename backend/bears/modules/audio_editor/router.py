import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core import library_edits
from bears.core.db import get_session
from bears.core.library.audio import track_file
from bears.core.library.models import LibraryTrack
from bears.core.library_edits import track_for_editing
from bears.core.tags import audio_media_type
from bears.modules.audio_editor import service, trim

router = APIRouter(prefix="/api/audio-editor", tags=["audio-editor"])

_GONE = "This track isn't in the Library."


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "audio_editor", "status": "ok"}


class EditorTrackOut(BaseModel):
    id: int
    title: str | None
    artist: str | None
    format: str
    bitrate: int | None  # bits per second
    sample_rate: int | None
    channels: int | None
    length: float | None  # seconds
    editable: bool
    reason: str | None  # why it isn't editable (a Pending move)


@router.get("/tracks/{track_id}")
async def get_track(track_id: int, session: AsyncSession = Depends(get_session)) -> EditorTrackOut:
    """What the editor needs to open a Library track. 404 for a track not in the Library."""
    editing = await track_for_editing(track_id)
    row = await session.get(LibraryTrack, track_id)
    if editing is None or row is None:
        raise HTTPException(status_code=404, detail=_GONE)
    info = await asyncio.to_thread(service.audio_info, editing.path)
    return EditorTrackOut(
        id=track_id,
        title=row.title,
        artist=row.artist,
        format=row.format,
        bitrate=info.bitrate or row.bitrate,
        sample_rate=info.sample_rate,
        channels=info.channels,
        length=info.length or row.length,
        editable=editing.editable,
        reason=editing.reason,
    )


@router.get("/tracks/{track_id}/peaks")
async def get_peaks(track_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    """The whole-track waveform as signed bytes: min, max pairs at 100 per second."""
    path = await track_file(session, track_id)
    if path is None:
        raise HTTPException(status_code=404, detail=_GONE)
    try:
        body = await asyncio.to_thread(service.peaks, path)
    except service.PeaksError as exc:
        # exc-text-ok: PeaksError messages are written for the user
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return Response(
        body,
        media_type="application/octet-stream",
        headers={"X-Peaks-Per-Second": str(service.PEAKS_PER_SECOND)},
    )


@router.get("/tracks/{track_id}/audio")
async def get_audio(track_id: int, session: AsyncSession = Depends(get_session)) -> FileResponse:
    """The preview stream, with Range support (206) so the player can seek. AIFF, which browsers
    can't play, comes as FLAC; every other format is sent as is."""
    path = await track_file(session, track_id)
    if path is None:
        raise HTTPException(status_code=404, detail=_GONE)
    try:
        playable = await asyncio.to_thread(service.preview_file, path, settings.state_dir)
    except service.PreviewError as exc:
        # exc-text-ok: PreviewError messages are written for the user
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return FileResponse(playable, media_type=audio_media_type(playable))


class SilenceOut(BaseModel):
    start: float  # seconds
    end: float


@router.get("/tracks/{track_id}/silence")
async def get_silence(track_id: int, session: AsyncSession = Depends(get_session)) -> SilenceOut:
    """Trim silence's suggestion: where the audio actually begins and ends (the whole track when
    there's no silence to cut). Only a suggestion: nothing is saved."""
    path = await track_file(session, track_id)
    if path is None:
        raise HTTPException(status_code=404, detail=_GONE)
    try:
        start, end = await asyncio.to_thread(service.silence, path)
    except service.SilenceError as exc:
        # exc-text-ok: SilenceError messages are written for the user
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return SilenceOut(start=start, end=end)


# --- Saving a Trim, and its Undo --------------------------------------------------------------


class TrimRequest(BaseModel):
    start: float  # seconds: the kept part starts here
    end: float  # ... and ends here
    fade_in: float = 0.0  # seconds from `start`
    fade_out: float = 0.0  # seconds up to `end`


class TrimmedOut(BaseModel):
    entry_id: int  # the edit, for Undo
    length: float | None  # seconds: the trimmed track's length


class EditPreviewOut(BaseModel):
    verdict: Literal["unchanged", "changes", "unknown"]
    messages: list[str]  # plain words: what the edit does to Navidrome's favorites and stars
    blocked: list[str]  # plain words: why it would be refused
    confirm: str | None


class UndoRequest(BaseModel):
    dry_run: bool = False
    confirm: str | None = None


class UndoneOut(BaseModel):
    entry_id: int


def _refused(exc: Exception) -> JSONResponse:
    """409 for an edit the engine refused (code `confirmation_needed` when it only wants the
    preview's `confirm`), 500 for one whose write failed and was put back. As the Library's."""
    if isinstance(exc, library_edits.ConfirmationNeeded):
        status, code = 409, "confirmation_needed"
    elif isinstance(exc, library_edits.EditRefused):
        status, code = 409, "edit_refused"
    else:
        status, code = 500, "edit_failed"
    return JSONResponse({"detail": str(exc)}, status_code=status, headers={"X-Error-Code": code})


_EDIT_ERRORS = (library_edits.EditRefused, library_edits.EditFailed)


@router.post("/tracks/{track_id}/trim", response_model=None)
async def save_trim(track_id: int, body: TrimRequest) -> TrimmedOut | JSONResponse:
    """Save a Trim: render the cut and fades in the same format, keep every tag, re-measure track
    gain and swap it in as an undoable edit. 422 when the cut breaks a rule or changes nothing;
    409 when the edit is refused (a Pending move, changed outside Bears); 500 when rendering or
    the write failed (the track is left as it was)."""
    editing = await track_for_editing(track_id)
    if editing is None:
        raise HTTPException(status_code=404, detail=_GONE)
    if not editing.editable:
        return _refused(library_edits.EditRefused(editing.reason or ""))
    info = await asyncio.to_thread(service.audio_info, editing.path)
    if info.length is None:
        raise HTTPException(status_code=500, detail="Couldn't read the track's length.")
    cut = trim.Cut(body.start, body.end, body.fade_in, body.fade_out)
    try:
        trim.check_cut(cut, info.length)
    except trim.CutRefused as exc:
        # exc-text-ok: CutRefused messages are written for the user
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        entry_id = await trim.save(
            track_id, editing.path, cut, trim.label(cut, info.length), settings.state_dir
        )
    except trim.RenderError as exc:
        # exc-text-ok: RenderError messages are written for the user
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except _EDIT_ERRORS as exc:
        return _refused(exc)
    after = await asyncio.to_thread(service.audio_info, editing.path)
    return TrimmedOut(entry_id=entry_id, length=after.length)


@router.post("/edits/{entry_id}/undo", response_model=None)
async def undo_edit(
    entry_id: int, body: UndoRequest | None = None
) -> UndoneOut | EditPreviewOut | JSONResponse:
    """The "Trimmed" notice's Undo, as the Library's Recent edits: with `dry_run`, its preview.
    409 when it can't be undone (code `edit_refused`) or wants the preview's `confirm` back (code
    `confirmation_needed`); 500 when a write failed."""
    body = body or UndoRequest()
    try:
        if body.dry_run:
            preview = await library_edits.preview_undo(entry_id)
            return EditPreviewOut(
                verdict=preview.verdict,
                messages=preview.messages,
                blocked=preview.blocked,
                confirm=preview.confirm,
            )
        result = await library_edits.undo(entry_id, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return _refused(exc)
    return UndoneOut(entry_id=result.entry_id)
