from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.db import get_session
from bears.modules.importer import service
from bears.modules.importer.schemas import AcceptRequest, PendingImportOut, SearchRequest
from bears.modules.importer.service import PidCollisionError, RetryNotAllowedError

router = APIRouter(prefix="/api/importer", tags=["importer"])


@router.get("/status")
async def status() -> dict[str, str | bool]:
    return {
        "module": "importer",
        "status": "ok",
        "acoustid_enabled": bool(settings.acoustid_api_key),
    }


@router.post("/rescan")
async def rescan(request: Request) -> dict[str, str]:
    await request.app.state.import_watcher.poll_once()
    return {"status": "ok"}


@router.get("/pending")
async def list_pending(
    status_filter: str | None = None, session: AsyncSession = Depends(get_session)
) -> list[PendingImportOut]:
    return await service.list_pending(session, status_filter)


@router.get("/pending/{pending_id}")
async def get_pending(pending_id: str, session: AsyncSession = Depends(get_session)) -> PendingImportOut:
    result = await service.get_pending(session, pending_id)
    if result is None:
        raise HTTPException(status_code=404, detail="pending import not found")
    return result


@router.post("/pending/{pending_id}/accept")
async def accept_pending(
    pending_id: str, body: AcceptRequest, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    try:
        result = await service.accept_pending(session, pending_id, body)
    except PidCollisionError as exc:
        raise HTTPException(status_code=409, detail=exc.reason) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="pending import not found")
    return result


@router.post("/pending/{pending_id}/search")
async def search_pending(
    pending_id: str, body: SearchRequest, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    result = await service.search_candidates(session, pending_id, body.query)
    if result is None:
        raise HTTPException(status_code=404, detail="pending import not found")
    return result


@router.post("/pending/{pending_id}/reject")
async def reject_pending(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    result = await service.reject_pending(session, pending_id)
    if result is None:
        raise HTTPException(status_code=404, detail="pending import not found")
    return result


@router.post("/pending/{pending_id}/retry")
async def retry_pending(
    pending_id: str, request: Request, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    try:
        result = await service.retry_pending(session, pending_id, request.app.state.job_queue)
    except RetryNotAllowedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="pending import not found")
    return result
