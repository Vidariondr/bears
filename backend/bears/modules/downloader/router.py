from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from bears.config import settings
from bears.modules.downloader import service
from bears.modules.downloader.slskd import SlskdState, slskd_status

router = APIRouter(prefix="/api/downloader", tags=["downloader"])


class Connection(BaseModel):
    slskd: SlskdState
    # The slskd status in plain words, for the Settings page.
    message: str
    # Whether downloads are checked against AcoustID: only with a key set.
    verification: bool


@router.get("/requests")
async def requests() -> service.Sections:
    """The Downloader page: Needs you, Active, Queued and Finished in the last 7 days."""
    return await service.sections()


@router.post("/requests/{row_id}/cancel", status_code=204)
async def cancel(row_id: int) -> None:
    try:
        await service.cancel(row_id)
    except service.NotFound:
        raise HTTPException(404, "This download isn't there any more.") from None
    except service.AlreadyFinished:
        raise HTTPException(409, "This download has already ended.") from None


@router.get("/connection")
async def connection() -> Connection:
    """For the Settings page's Downloader section: slskd reachable and logged in to Soulseek."""
    slskd = await slskd_status()
    return Connection(
        slskd=slskd.state,
        message=slskd.message,
        verification=bool(settings.acoustid_api_key),
    )
