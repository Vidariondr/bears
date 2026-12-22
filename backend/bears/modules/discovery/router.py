from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import get_session
from bears.modules.discovery import playlists

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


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


@router.post("/refresh", status_code=202)
async def refresh(request: Request) -> dict:
    """Check ListenBrainz for new Playlists now (Refresh, or a changed username)."""
    job_id, started = await playlists.request_refresh(request.app.state.job_queue)
    return {"job_id": job_id, "started": started}
