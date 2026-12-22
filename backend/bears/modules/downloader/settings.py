"""The Downloader's settings, kept in the core settings store and checked here: the order of the
Download sources."""

from bears.core import db
from bears.core.settings_store import get_setting, set_setting

SOULSEEK, YOUTUBE = "soulseek", "youtube"
SOURCES = (SOULSEEK, YOUTUBE)

SOURCE_ORDER_KEY = "downloader.source_order"
DEFAULT_SOURCE_ORDER = [SOULSEEK, YOUTUBE]


class InvalidSetting(ValueError):
    """A setting value that can't be stored; the message is for the user."""


async def source_order() -> list[str]:
    """The Download sources, in the order requests try them."""
    async with db.async_session() as session:
        stored = await get_setting(session, SOURCE_ORDER_KEY, ",".join(DEFAULT_SOURCE_ORDER))
    order = [s for s in stored.split(",") if s in SOURCES]
    return order or list(DEFAULT_SOURCE_ORDER)


async def set_source_order(order: list[str]) -> None:
    if not order:
        raise InvalidSetting("Keep at least one of Soulseek and YouTube.")
    if any(s not in SOURCES for s in order) or len(set(order)) != len(order):
        raise InvalidSetting("The order can only list Soulseek and YouTube, each once.")
    async with db.async_session() as session:
        await set_setting(session, SOURCE_ORDER_KEY, ",".join(order))
