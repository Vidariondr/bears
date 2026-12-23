import asyncio

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.db import get_session
from bears.core.library.audio import track_file
from bears.core.library.models import LibraryTrack
from bears.core.library_edits import track_for_editing
from bears.core.tags import audio_media_type
from bears.modules.audio_editor import service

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
