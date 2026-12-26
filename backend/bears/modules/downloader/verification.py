"""Verification: whether a downloaded Soulseek file is the requested track, by what it sounds like.

The file is fingerprinted (fpcalc; swappable with `set_fingerprinter`, as the importer's AcoustID
source takes it) and looked up through the core AcoustID client. It's confirmed when any recording
AcoustID returns has the request's recording MBID, or the request's artist and title (by
`same_track`'s `match_key`, compared on their own: the user's "Without You" has one MBID in the
file and another in ListenBrainz). Otherwise it's "another recording" (AcoustID named recordings;
the best one's "Artist – Title" is kept to show) or "unknown" (it named none, or the check
couldn't run). Without an AcoustID key nothing is checked and every file is confirmed."""

import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from bears.config import settings
from bears.core import http
from bears.core.library.same_track import match_key, same_track
from bears.core.metadata_apis import acoustid
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

ANOTHER_RECORDING = "another-recording"
UNKNOWN = "unknown"

Fingerprinter = Callable[[Path], tuple[int, str]]
_fingerprint: Fingerprinter = acoustid.fingerprint_file


def set_fingerprinter(fingerprinter: Fingerprinter | None) -> None:
    """Fingerprint files with `fingerprinter` from now on; None goes back to fpcalc."""
    global _fingerprint
    _fingerprint = fingerprinter or acoustid.fingerprint_file


@dataclass(frozen=True)
class Verdict:
    confirmed: bool
    reason: str | None = None  # ANOTHER_RECORDING or UNKNOWN, when not confirmed
    heard_as: str | None = None  # "Artist – Title", for another recording

    @property
    def outcome(self) -> str:
        """How the attempt ended, for "What was tried"."""
        if self.heard_as:
            return f"it sounds like “{self.heard_as}”"
        return "couldn't tell what song it is"


def enabled() -> bool:
    return bool(settings.acoustid_api_key)


# Dashes MusicBrainz uses in names ("a‐ha") that `normalised` keeps apart from "-".
_DASHES = re.compile(r"[‐‑‒–—−]")


def _key(artist: str | None, title: str | None) -> str:
    return match_key(_DASHES.sub("-", artist or ""), _DASHES.sub("-", title or ""))


def _credit(artists: list[dict]) -> str:
    return "".join(f"{a.get('name', '')}{a.get('joinphrase', '')}" for a in artists)


def _confirmed_by(target: Target, recording: dict) -> str | None:
    """Which rule makes `recording` the requested track ("recording id", "artist and title"),
    or None."""
    if target.recording_id and recording.get("id") == target.recording_id:
        return "recording id"
    artists = recording.get("artists") or []
    # The whole credit ("Avicii feat. Sandro Cavazza") or any one artist in it.
    names = [_credit(artists), *(a.get("name", "") for a in artists)]
    wanted = _key(target.artist, target.title)
    if any(same_track(None, wanted, None, _key(name, recording.get("title"))) for name in names):
        return "artist and title"
    return None


def _heard(recording: dict) -> str:
    return f"{_credit(recording.get('artists') or [])} – {recording['title']}".removeprefix(" – ")


async def verify(target: Target, path: Path) -> Verdict:
    """Whether the file at `path` is what `target` asks for."""
    if not enabled():
        return Verdict(confirmed=True)
    try:
        duration, fingerprint = await asyncio.to_thread(_fingerprint, path)
    except Exception:
        log.warning("Couldn't fingerprint %s", path, exc_info=True)
        return Verdict(confirmed=False, reason=UNKNOWN)
    try:
        reply = await acoustid.lookup_fingerprint(fingerprint, duration)
    except Exception as exc:
        log.warning("AcoustID lookup for %s failed: %s", path.name, http.describe_error(exc))
        return Verdict(confirmed=False, reason=UNKNOWN)
    linked = [r for r in reply.get("results") or [] if r.get("recordings")]
    recordings = [rec for r in linked for rec in r["recordings"]]
    # One line per verdict, naming the rule: the two checks of a file (this one and the
    # importer's) can be compared from Bears' log alone.
    wanted = f"{target.artist} – {target.title}, recording {target.recording_id or '-'}"
    for rec in recordings:
        rule = _confirmed_by(target, rec)
        if rule is not None:
            log.info(
                "Verified %s as %s by %s: AcoustID's recording %s (%s), of %d it named",
                path.name, wanted, rule, rec.get("id"), _heard(rec) if rec.get("title") else "-",
                len(recordings),
            )  # fmt: skip
            return Verdict(confirmed=True)
    named = [
        rec
        for r in sorted(linked, key=lambda r: r.get("score", 0), reverse=True)
        for rec in r["recordings"]
        if rec.get("title")
    ]
    if not named:
        log.info("Not verified %s as %s: AcoustID named no recording", path.name, wanted)
        return Verdict(confirmed=False, reason=UNKNOWN)
    heard = _heard(named[0])
    log.info(
        "Not verified %s as %s: heard as %s (recording %s), of %d AcoustID named",
        path.name, wanted, heard, named[0].get("id"), len(recordings),
    )  # fmt: skip
    return Verdict(confirmed=False, reason=ANOTHER_RECORDING, heard_as=heard)
