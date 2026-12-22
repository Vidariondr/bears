"""The Playlist series Discovery shows (GLOSSARY.md "Playlist series") and the home's row layout:
their order and which are hidden (Edit rows). A hidden series is neither checked nor shown."""

import json
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.settings_store import get_setting, set_setting

# The home's row order and hidden series (Edit rows), as JSON {"order": [key], "hidden": [key]}.
# Not in settings_store.DEFAULTS: Settings has no field for it, and no value means SERIES' order.
ROWS_KEY = "discovery.rows"


@dataclass(frozen=True)
class Series:
    """A Playlist series: `key` is ListenBrainz's `source_patch` for it."""

    key: str
    name: str
    blurb: str


# The series Discovery shows, in their default row order.
SERIES: tuple[Series, ...] = (
    Series(
        "weekly-exploration",
        "Weekly Exploration",
        "Tracks you have not heard, picked from your listening. New every Monday.",
    ),
    Series("weekly-jams", "Weekly Jams", "Tracks you already like, mixed up. New every Monday."),
    Series(
        "daily-jams", "Daily Jams", "A short daily mix of your favourites and their neighbours."
    ),
)
SERIES_BY_KEY: dict[str, Series] = {s.key: s for s in SERIES}


class InvalidRows(ValueError):
    """An Edit rows save that doesn't list each series once; the message is for the user."""


async def row_layout(session: AsyncSession) -> list[tuple[Series, bool]]:
    """Every series in row order, each with whether it's hidden. A series the stored order
    doesn't name (none stored yet, or one added later) goes at the end, shown."""
    try:
        stored = json.loads(await get_setting(session, ROWS_KEY, "{}"))
    except ValueError:
        stored = {}
    order = [key for key in dict.fromkeys(stored.get("order") or []) if key in SERIES_BY_KEY]
    order += [s.key for s in SERIES if s.key not in order]
    hidden = set(stored.get("hidden") or [])
    return [(SERIES_BY_KEY[key], key in hidden) for key in order]


async def save_row_layout(session: AsyncSession, order: list[str], hidden: list[str]) -> bool:
    """Store the row order and hidden set; returns whether a hidden series is shown again (its
    stored Playlists were kept while it was hidden, and it wants a check)."""
    if sorted(order) != sorted(SERIES_BY_KEY) or not set(hidden) <= SERIES_BY_KEY.keys():
        raise InvalidRows("Each row must be listed once, by its name.")
    was_hidden = {s.key for s, is_hidden in await row_layout(session) if is_hidden}
    await set_setting(
        session, ROWS_KEY, json.dumps({"order": order, "hidden": sorted(set(hidden))})
    )
    return bool(was_hidden - set(hidden))


async def checked_series(session: AsyncSession) -> tuple[Series, ...]:
    """The series a check stores and the home shows, in row order: hidden ones are left out."""
    return tuple(s for s, hidden in await row_layout(session) if not hidden)
