"""Cross-cutting settings API. Not a content module — no enable flag, mounted unconditionally
in main.py, same as /healthz. See docs/architecture.md for why this lives in core rather than
under modules/."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import get_session
from bears.core.settings_store import InvalidSettingError, get_all_settings, set_setting

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingUpdate(BaseModel):
    value: str


@router.get("")
async def list_settings(session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    return await get_all_settings(session)


@router.put("/{key}")
async def update_setting(
    key: str, body: SettingUpdate, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    try:
        await set_setting(session, key, body.value)
    except InvalidSettingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await get_all_settings(session)
