from fastapi import APIRouter
from pydantic import BaseModel

from bears.config import settings
from bears.modules.downloader.slskd import SlskdState, slskd_status

router = APIRouter(prefix="/api/downloader", tags=["downloader"])


@router.get("/status")
async def status() -> dict[str, str]:
    """The module placeholder page's ping (`ModulePage`), until the Downloader page replaces it."""
    return {"module": "downloader", "status": "ok"}


class Connection(BaseModel):
    slskd: SlskdState
    # The slskd status in plain words, for the Settings page.
    message: str
    # Whether downloads are checked against AcoustID: only with a key set.
    verification: bool


@router.get("/connection")
async def connection() -> Connection:
    """For the Settings page's Downloader section: slskd reachable and logged in to Soulseek."""
    slskd = await slskd_status()
    return Connection(
        slskd=slskd.state,
        message=slskd.message,
        verification=bool(settings.acoustid_api_key),
    )
