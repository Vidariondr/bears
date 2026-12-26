"""Cross-cutting settings API. Not a content module — no enable flag, mounted unconditionally
in main.py, same as /healthz. See docs/architecture.md for why this lives in core rather than
under modules/."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import get_session
from bears.core.library_layout import UnusableLayoutError, layout_fields
from bears.core.settings_store import InvalidSettingError, get_all_settings, set_setting

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _unusable_layout_detail(kind: str, field: str | None) -> str:
    """The plain words for a layout template refused on save, by what's wrong with it."""
    if kind == UnusableLayoutError.UNKNOWN_FIELD:
        usable = ", ".join(f"{{{name}}}" for name in layout_fields())
        return f"Unknown field {{{field}}} in the layout template. Usable fields: {usable}."
    if kind == UnusableLayoutError.OUTSIDE_LIBRARY:
        return "The layout template must stay inside your music library folder."
    if kind == UnusableLayoutError.NO_FILE_NAME:
        return "The layout template must end in a file name, such as {title}.{ext}."
    return "The layout template has a formatting mistake. Check its braces and brackets."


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
        # The message names the setting's key and choices: fine for the log, not for the user.
        logger.warning("setting refused: %s", exc)
        raise HTTPException(
            status_code=400, detail="That isn't one of the choices for this setting."
        ) from exc
    except UnusableLayoutError as exc:
        logger.warning("layout template refused: %s", exc)
        detail = _unusable_layout_detail(exc.kind, exc.field)
        raise HTTPException(status_code=422, detail=detail) from exc
    return await get_all_settings(session)
