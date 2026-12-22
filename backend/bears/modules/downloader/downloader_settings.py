"""The downloader's settings (spec "Settings"), kept through the core settings store under
`downloader.*` keys and validated here: the generic `/api/settings` doesn't know their rules."""

from bears.core import db
from bears.core.settings_store import get_setting, set_setting
from bears.modules.downloader import quality

QUALITY_FLOOR = "downloader.quality_floor"
QUALITY_CEILING = "downloader.quality_ceiling"


class InvalidSettings(ValueError):
    """The message is what the user reads."""


async def quality_range() -> tuple[str, str]:
    """(floor, ceiling), as ids on `quality.SCALE`."""
    async with db.async_session() as session:
        floor = await get_setting(session, QUALITY_FLOOR, quality.DEFAULT_FLOOR)
        ceiling = await get_setting(session, QUALITY_CEILING, quality.DEFAULT_CEILING)
    if floor not in quality.IDS:
        floor = quality.DEFAULT_FLOOR
    if ceiling not in quality.IDS:
        ceiling = quality.DEFAULT_CEILING
    return floor, ceiling


async def set_quality_range(floor: str, ceiling: str) -> None:
    """Store both ends; raises `InvalidSettings` (nothing stored) for a point not on the scale,
    or a floor above the ceiling."""
    if floor not in quality.IDS or ceiling not in quality.IDS:
        raise InvalidSettings("That quality isn't one of the choices.")
    if quality.IDS.index(floor) < quality.IDS.index(ceiling):
        raise InvalidSettings("The lowest quality can't be better than the highest quality.")
    async with db.async_session() as session:
        await set_setting(session, QUALITY_FLOOR, floor)
        await set_setting(session, QUALITY_CEILING, ceiling)
