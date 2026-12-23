"""The downloader's settings the user changes on the Settings page, stored through the core
settings store and checked here: whole numbers within their limits, the Soulseek quality range
(a floor no better than the ceiling) and the order of the Download sources. They are read when
they're needed (downloads at once each time a slot frees, the stuck timeout when an attempt
starts, the quality range when Soulseek is searched, the source order when a request starts on
its sources, the number of YouTube options when a request reaches YouTube), so a change takes
effect without a restart. The YouTube cookies file is kept in the state folder (`cookies_file`)."""

from dataclasses import dataclass
from pathlib import Path

from bears.config import settings
from bears.core import db
from bears.core.settings_store import get_setting, set_setting
from bears.modules.downloader import quality


@dataclass(frozen=True)
class NumberSetting:
    key: str
    label: str  # for messages the user reads
    default: int
    low: int
    high: int


DOWNLOADS_AT_ONCE = NumberSetting("downloader.downloads_at_once", "Downloads at once", 3, 1, 10)
STUCK_TIMEOUT_MINUTES = NumberSetting(
    "downloader.stuck_timeout_minutes", "Give up on a stuck download after", 10, 1, 120
)
YOUTUBE_OPTION_COUNT = NumberSetting("downloader.youtube_option_count", "YouTube options", 5, 1, 10)

# By the name the endpoints use.
NUMBERS: dict[str, NumberSetting] = {
    "downloads_at_once": DOWNLOADS_AT_ONCE,
    "stuck_timeout_minutes": STUCK_TIMEOUT_MINUTES,
    "youtube_option_count": YOUTUBE_OPTION_COUNT,
}


class InvalidValue(ValueError):
    """The message says what's allowed, in words the user reads."""


def _parse(setting: NumberSetting, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int | str):
        number = None
    else:
        try:
            number = int(value)
        except ValueError:
            number = None
    if number is None or not setting.low <= number <= setting.high:
        raise InvalidValue(
            f"{setting.label} takes a whole number from {setting.low} to {setting.high}."
        )
    return number


async def get_number(setting: NumberSetting) -> int:
    async with db.async_session() as session:
        stored = await get_setting(session, setting.key, str(setting.default))
    try:
        return _parse(setting, stored)
    except InvalidValue:
        return setting.default


async def downloads_at_once() -> int:
    return await get_number(DOWNLOADS_AT_ONCE)


async def stuck_timeout_minutes() -> int:
    return await get_number(STUCK_TIMEOUT_MINUTES)


async def youtube_option_count() -> int:
    return await get_number(YOUTUBE_OPTION_COUNT)


async def numbers() -> dict[str, int]:
    """Every number setting by its endpoint name."""
    return {name: await get_number(setting) for name, setting in NUMBERS.items()}


async def set_numbers(values: dict[str, object]) -> None:
    """Store the given settings; raises `InvalidValue` (storing none of them) when one is out of
    its limits."""
    parsed = {NUMBERS[name]: _parse(NUMBERS[name], value) for name, value in values.items()}
    async with db.async_session() as session:
        for setting, number in parsed.items():
            await set_setting(session, setting.key, str(number))


# --- The quality range: two points on `quality.SCALE` ---------------------------------------

QUALITY_FLOOR = "downloader.quality_floor"
QUALITY_CEILING = "downloader.quality_ceiling"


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
    """Store both ends; raises `InvalidValue` (storing neither) for a point not on the scale,
    or a floor above the ceiling."""
    if floor not in quality.IDS or ceiling not in quality.IDS:
        raise InvalidValue("That quality isn't one of the choices.")
    if quality.IDS.index(floor) < quality.IDS.index(ceiling):
        raise InvalidValue("The lowest quality can't be better than the highest quality.")
    async with db.async_session() as session:
        await set_setting(session, QUALITY_FLOOR, floor)
        await set_setting(session, QUALITY_CEILING, ceiling)


# --- The order of the Download sources -------------------------------------------------------

SOULSEEK, YOUTUBE = "soulseek", "youtube"
SOURCES = (SOULSEEK, YOUTUBE)
SOURCE_ORDER_KEY = "downloader.source_order"
DEFAULT_SOURCE_ORDER = [SOULSEEK, YOUTUBE]


async def source_order() -> list[str]:
    """The Download sources, in the order requests try them (either may be left out)."""
    async with db.async_session() as session:
        stored = await get_setting(session, SOURCE_ORDER_KEY, ",".join(DEFAULT_SOURCE_ORDER))
    order = [s for s in stored.split(",") if s in SOURCES]
    return order or list(DEFAULT_SOURCE_ORDER)


def check_source_order(order: list[str]) -> None:
    """Raises `InvalidValue` unless `order` lists Soulseek and/or YouTube, each once."""
    if not order:
        raise InvalidValue("Keep at least one of Soulseek and YouTube.")
    if any(s not in SOURCES for s in order) or len(set(order)) != len(order):
        raise InvalidValue("The order can only list Soulseek and YouTube, each once.")


async def set_source_order(order: list[str]) -> None:
    check_source_order(order)
    async with db.async_session() as session:
        await set_setting(session, SOURCE_ORDER_KEY, ",".join(order))


# --- The YouTube cookies file ---------------------------------------------------------------

COOKIES_FILE_NAME = "youtube-cookies.txt"
# A browser's export for youtube.com is a few kilobytes; this is far above any real one.
MAX_COOKIES_BYTES = 1024 * 1024
_NOT_COOKIES = (
    "That isn't a cookies file. Export your youtube.com cookies in the Netscape format "
    "(cookies.txt) and upload that."
)


def cookies_file() -> Path | None:
    """The uploaded YouTube cookies file, passed to yt-dlp; None when there isn't one."""
    path = settings.state_dir / COOKIES_FILE_NAME
    return path if path.is_file() else None


def _is_cookies_file(data: bytes) -> bool:
    """A Netscape cookies file: text whose lines are comments, blank, or seven tab-separated
    fields, at least one of them a cookie."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    cookies = 0
    for line in text.splitlines():
        line = line.removeprefix("#HttpOnly_")
        if not line.strip() or line.startswith("#"):
            continue
        if len(line.split("\t")) != 7:
            return False
        cookies += 1
    return cookies > 0


def save_cookies_file(data: bytes) -> None:
    """Keep `data` as the YouTube cookies file (replacing any before); raises `InvalidValue`
    when it isn't a Netscape cookies file or is too large."""
    if len(data) > MAX_COOKIES_BYTES:
        raise InvalidValue("That file is too large to be a cookies file.")
    if not _is_cookies_file(data):
        raise InvalidValue(_NOT_COOKIES)
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    path = settings.state_dir / COOKIES_FILE_NAME
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(data)
    partial.chmod(0o600)  # it signs in to the user's YouTube account
    partial.replace(path)


def remove_cookies_file() -> None:
    (settings.state_dir / COOKIES_FILE_NAME).unlink(missing_ok=True)
