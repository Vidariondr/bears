"""The downloader's clock: what time it is, and waiting between polls of slskd. Swappable
(`set_clock`) so tests can run the supervisor without real waits and jump time forward (a
transfer stuck for 10 minutes)."""

import asyncio
from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """The current time, in UTC (timezone-aware)."""
        ...

    async def sleep(self, seconds: float) -> None: ...


class RealClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


_clock: Clock = RealClock()


def set_clock(clock: Clock | None) -> None:
    """Use `clock` from now on; None goes back to the real one."""
    global _clock
    _clock = clock or RealClock()


def now() -> datetime:
    return _clock.now()


async def sleep(seconds: float) -> None:
    await _clock.sleep(seconds)


def elapsed(began: datetime, paused: float) -> float:
    """Seconds a wait that began at `began` and has paused `paused` seconds in all has taken: the
    pauses, or the time gone by when the calls between them took longer (timing out)."""
    return max(paused, (now() - began).total_seconds())
