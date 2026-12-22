"""The downloader's settings the user changes on the Settings page, stored through the core
settings store and checked here: each is a whole number within its limits. They are read when
they're needed (downloads at once each time a slot frees, the stuck timeout when an attempt
starts), so a change takes effect without a restart."""

from dataclasses import dataclass

from bears.core import db
from bears.core.settings_store import get_setting, set_setting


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

# By the name the endpoints use.
NUMBERS: dict[str, NumberSetting] = {
    "downloads_at_once": DOWNLOADS_AT_ONCE,
    "stuck_timeout_minutes": STUCK_TIMEOUT_MINUTES,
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
