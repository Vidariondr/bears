"""Spelled two ways (library-backlog 03): artists the Library credits under names that differ
only in case, accents, hyphen or dash variants, or punctuation ("All-4-One" and "All‐4‐One"),
so Navidrome shows two artists. The names are every artist Navidrome makes of the Library's
tags (`service.track_artists`, its split rules), so a whole credit like "AronChupa & Little Sis
Nora" is one name. Computed from the Library tables on request; Rename artist keeps one
spelling, and "Not the same artist" hides a group (`SpellingDismissal`) until a new spelling
joins it."""

import json
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library import LibraryTrack
from bears.modules.library import service
from bears.modules.library.models import SpellingDismissal

_MINUS = "−"


def spelling_key(name: str) -> str:
    """The name with case, accents, hyphens and dashes, underscores and other punctuation set
    aside: two names with one key are one artist Spelled two ways. A name made only of
    punctuation ("!!!") keeps it, so it isn't one artist with every other such name."""
    folded = unicodedata.normalize("NFKC", name).casefold()
    decomposed = unicodedata.normalize("NFD", folded)
    letters = "".join(
        c
        for c in decomposed
        if not unicodedata.combining(c)
        and not unicodedata.category(c).startswith("P")
        and c != _MINUS
    )
    key = " ".join(letters.split())
    return key or " ".join(folded.split())


@dataclass(frozen=True)
class Spelling:
    name: str
    tracks: int  # tracks crediting it, as artist or album artist


@dataclass(frozen=True)
class SpellingGroup:
    key: str
    spellings: list[Spelling]  # most tracks first; on a tie, an ASCII-only spelling first


def _order(spelling: Spelling) -> tuple:
    return (-spelling.tracks, not spelling.name.isascii(), spelling.name)


def _group_order(group: SpellingGroup) -> tuple:
    return (-sum(s.tracks for s in group.spellings), group.key)


def _stored(spellings) -> str:
    return json.dumps(sorted(spellings), ensure_ascii=False)


async def spelling_groups(session: AsyncSession) -> tuple[list[SpellingGroup], list[SpellingGroup]]:
    """Every artist Spelled two ways in the Library: (shown, hidden by Not the same artist).
    A hidden group shows again once its set of spellings changes."""
    counts: Counter[str] = Counter()
    for track in await session.scalars(select(LibraryTrack)):
        counts.update(service.track_artists(track))
    by_key: dict[str, list[Spelling]] = {}
    for name, tracks in counts.items():
        by_key.setdefault(spelling_key(name), []).append(Spelling(name, tracks))
    dismissed = {
        (row.key, row.spellings) for row in await session.scalars(select(SpellingDismissal))
    }
    shown: list[SpellingGroup] = []
    hidden: list[SpellingGroup] = []
    for key, spellings in by_key.items():
        if len(spellings) < 2:
            continue
        group = SpellingGroup(key, sorted(spellings, key=_order))
        names = [s.name for s in spellings]
        (hidden if (key, _stored(names)) in dismissed else shown).append(group)
    return sorted(shown, key=_group_order), sorted(hidden, key=_group_order)


def _matching(spellings: list[str]):
    key, stored = spelling_key(spellings[0]), _stored(set(spellings))
    return SpellingDismissal.key == key, SpellingDismissal.spellings == stored


async def dismiss(session: AsyncSession, spellings: list[str]) -> None:
    """Not the same artist: hide the group of exactly these spellings."""
    await session.execute(delete(SpellingDismissal).where(*_matching(spellings)))
    session.add(
        SpellingDismissal(
            key=spelling_key(spellings[0]),
            spellings=_stored(set(spellings)),
            created_at=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    await session.commit()


async def undismiss(session: AsyncSession, spellings: list[str]) -> None:
    """Flag again: show the group of these spellings again."""
    await session.execute(delete(SpellingDismissal).where(*_matching(spellings)))
    await session.commit()
