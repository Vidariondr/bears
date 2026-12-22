from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import get_session
from bears.modules.discovery import playlists

router = APIRouter(prefix="/api/discovery", tags=["discovery"])

_GONE = "This playlist isn't in Bears any more."


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "discovery", "status": "ok"}


@router.get("/rows")
async def rows(request: Request, session: AsyncSession = Depends(get_session)) -> dict:
    """Discovery's home: one row of Playlists per series (`playlists.home_rows`)."""
    return await playlists.home_rows(session, request.app.state.job_queue)


class RowLayout(BaseModel):
    order: list[str]
    hidden: list[str]


@router.put("/rows")
async def edit_rows(
    body: RowLayout, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """Edit rows: store the row order and hidden set; showing a hidden series starts a check.
    Returns the home as `GET /rows` does."""
    queue = request.app.state.job_queue
    try:
        await playlists.save_row_layout(session, queue, body.order, body.hidden)
    except playlists.InvalidRows as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await playlists.home_rows(session, queue)


@router.delete("/rows/{series}/opened")
async def delete_opened(
    series: str, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """A row's "Delete opened": delete that series' opened Playlists for good. Returns the home
    as `GET /rows` does."""
    try:
        await playlists.delete_opened(session, series)
    except playlists.UnknownSeries:
        raise HTTPException(status_code=404, detail="Discovery has no such row.") from None
    return await playlists.home_rows(session, request.app.state.job_queue)


@router.post("/refresh", status_code=202)
async def refresh(request: Request) -> dict:
    """Check ListenBrainz for new Playlists now (Refresh, or a changed username)."""
    job_id, started = await playlists.request_refresh(request.app.state.job_queue)
    return {"job_id": job_id, "started": started}


@router.get("/playlists/{playlist_id}")
async def playlist(playlist_id: int, session: AsyncSession = Depends(get_session)) -> dict:
    """A Playlist's page: its tracks, each marked when the Library has it."""
    try:
        return await playlists.playlist_page(session, playlist_id)
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None


@router.post("/playlists/{playlist_id}/opened", status_code=204)
async def opened(playlist_id: int, session: AsyncSession = Depends(get_session)) -> None:
    """The Playlist page was opened: clear its "New" mark."""
    try:
        await playlists.mark_opened(session, playlist_id)
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None


@router.delete("/playlists/{playlist_id}", status_code=204)
async def delete_playlist(playlist_id: int, session: AsyncSession = Depends(get_session)) -> None:
    """Delete a Playlist for good: a later check doesn't bring it back."""
    try:
        await playlists.delete_playlist(session, playlist_id)
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None
