"""The Soulseek search: search slskd, keep the files that qualify for the request, best first
(spec "Soulseek search and choice").

The search text is `artist title` with credits ("feat. X") and bracketed or dashed suffixes taken
out of the title; when no file qualifies, one more search with the title alone (the Soulseek
server answers some artists' names with nothing at all: "Adele Hello" got no responses, "Hello"
250).

A file qualifies when it's an audio file within the quality floor and ceiling, wasn't tried yet,
its length (when slskd reports one and the request has a duration) is within 10 s, its name
names the requested song (`names_the_song`) and its path names the artist (`by_the_artist`).
The rule was checked against real search results for three `test_music/` tracks: ticket 03's
`## Comments`.

Qualifying files are ranked by quality; then the same peer and folder as an earlier request of
the same album; then a free upload slot; then upload speed; then length closer to the duration."""

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from bears.core import http
from bears.modules.downloader import clock, quality, slskd, store, user_settings
from bears.modules.downloader.search_text import (
    clean_artist,
    clean_title,
    search_text,
    without_credits,
    words,
)
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

# Run on each poll of a running search; raises to stop it (the request's cancellation check).
Poll = Callable[[], Awaitable[None]]

# How often to ask slskd whether the search is done, and how long to wait at most.
_POLL_S = 1.0
_LONGEST_S = 60.0
LENGTH_TOLERANCE_S = 10
# What a downloaded track can be; anything else (cover images, .lrc, .cue, .m3u...) is ignored.
AUDIO_EXTENSIONS = {
    "flac", "mp3", "m4a", "aac", "alac", "ogg", "opus", "wav", "aiff", "aif", "wma", "ape", "wv",
}  # fmt: skip
# Words that mark another version of a song: a file carrying one is ruled out unless the
# requested title has it too (and a title that has one wants a file that has it).
NEAR_MISS_WORDS = {"live", "remix", "instrumental", "acoustic", "karaoke", "cover", "edit"}
# Words a file name may carry besides the title, the artist and numbers (track numbers, years)
# without being another song: "Hey [2004 remaster]" is still "Hey", "Hyperballad (Brodsky
# Quartet)" isn't "Hyperballad". "Clean" (a censored version) isn't one of them.
HARMLESS_WORDS = {
    "remaster", "remastered", "explicit", "dirty", "uncensored", "album", "single", "original",
    "version", "mix", "mono", "stereo", "deluxe", "edition", "bonus", "track", "disc", "cd",
    "digital", "flac", "mp3", "kbps", "hq",
}  # fmt: skip


@dataclass(frozen=True)
class Candidate:
    """A file a peer shares, as the search reported it."""

    peer: str
    filename: str  # the peer's full path, usually with backslashes
    size: int
    extension: str  # lower case, from the file name when slskd's is empty
    length: int | None  # seconds
    bit_rate: int | None  # kbps
    bit_depth: int | None
    sample_rate: int | None
    variable_bit_rate: bool | None
    free_upload_slot: bool
    upload_speed: int
    queue_length: int

    @property
    def name(self) -> str:
        """The file name, without the peer's folders."""
        return re.split(r"[\\/]", self.filename)[-1]

    @property
    def folder(self) -> str:
        """The peer's folder the file is in."""
        return self.filename[: len(self.filename) - len(self.name)]

    @property
    def position(self) -> int:
        """Its place on the quality scale (0 = best)."""
        return quality.place(self.extension, self.bit_rate, self.bit_depth, self.variable_bit_rate)

    @property
    def quality(self) -> str:
        """The quality in words, e.g. "FLAC 16-bit", "MP3 320", "MP3 VBR"."""
        kind = self.extension.upper() or "?"
        if self.bit_depth:
            return f"{kind} {self.bit_depth}-bit"
        if self.variable_bit_rate:
            return f"{kind} VBR"
        if self.bit_rate:
            return f"{kind} {self.bit_rate}"
        return kind


# --- Which files qualify ----------------------------------------------------------------------

# Web addresses and @tags sharers add to file names.
_URL = re.compile(r"\bwww\.\S+|\S+\.(?:com|org|net)\b|@\S+", re.I)


def names_the_song(stem: str, target: Target) -> bool:
    """Whether a file name (without folder and extension) names the requested song.

    Some stretch of it between dashes holds every word of the cleaned title and nothing else
    but the title's own words (bracketed ones too: "Belly Dancer (Bananza)" names "Bananza
    (Belly Dancer)"), the artist's, the album's, numbers and `HARMLESS_WORDS`; credits, web
    addresses and @tags are left out first. And it carries no near-miss word the title doesn't
    have, nor lacks one the title has."""
    stem = stem.replace("_", " ")  # "i_wanna_love_you_(remix)_(with_snoop_dogg)"
    title_words = set(words(target.title))
    name_words = set(words(stem))
    if (name_words ^ title_words) & NEAR_MISS_WORDS:
        return False
    needed = set(words(clean_title(target.title)))
    allowed = (
        title_words | set(words(target.artist)) | set(words(target.album or "")) | HARMLESS_WORDS
    )
    segments = re.split(r"[-–—]", _URL.sub(" ", without_credits(stem)))
    for start in range(len(segments)):
        for end in range(start + 1, len(segments) + 1):
            stretch = words(" ".join(segments[start:end]))
            if needed <= set(stretch) and all(w in allowed or w.isdigit() for w in stretch):
                return True
    return False


def by_the_artist(path: str, target: Target) -> bool:
    """Whether the file's full path (folders included) has the words of the request's first
    artist ("The" aside). A search with the artist already only finds such files (Soulseek
    matches every word against the path); a search with the title alone finds every song
    called that: "Hello" brought Adele's and Eldredge Jackson's "04 - Hello" (both ~5 min)."""
    first = re.split(r",|&|;|\s(?:x|vs\.?|and)\s", clean_artist(target.artist), maxsplit=1)[0]
    needed = set(words(first)) - {"the"}
    return needed <= set(words(path.replace("_", " ")))


@dataclass(frozen=True)
class QualityRange:
    floor: str
    ceiling: str


def qualifies(candidate: Candidate, target: Target, quality_range: QualityRange) -> bool:
    if candidate.extension not in AUDIO_EXTENSIONS:
        return False
    if not quality.within(candidate.position, quality_range.floor, quality_range.ceiling):
        return False
    lengths = (candidate.length, target.duration)
    if None not in lengths and abs(lengths[0] - lengths[1]) > LENGTH_TOLERANCE_S:
        return False
    stem = candidate.name.rsplit(".", 1)[0]
    return names_the_song(stem, target) and by_the_artist(candidate.filename, target)


def rank(
    candidates: list[Candidate], target: Target, album_sources: set[tuple[str, str]]
) -> list[Candidate]:
    """Best first. `album_sources`: (peer, folder) pairs earlier requests of the same album
    downloaded from."""

    def key(c: Candidate):
        off_by = abs(c.length - target.duration) if c.length and target.duration else 1e9
        return (
            c.position,
            (c.peer, c.folder) not in album_sources,
            not c.free_upload_slot,
            -c.upload_speed,
            off_by,
        )

    return sorted(candidates, key=key)


# --- Searching --------------------------------------------------------------------------------


def _candidates(responses: list[dict]) -> list[Candidate]:
    found = []
    for response in responses:
        for file in response.get("files") or []:
            filename = file.get("filename") or ""
            name = re.split(r"[\\/]", filename)[-1]
            extension = (file.get("extension") or "").lower().lstrip(".")
            if not extension and "." in name:
                extension = name.rsplit(".", 1)[1].lower()
            found.append(
                Candidate(
                    peer=response.get("username") or "",
                    filename=filename,
                    size=int(file.get("size") or 0),
                    extension=extension,
                    length=file.get("length"),
                    bit_rate=file.get("bitRate"),
                    bit_depth=file.get("bitDepth"),
                    sample_rate=file.get("sampleRate"),
                    variable_bit_rate=file.get("isVariableBitRate"),
                    free_upload_slot=bool(response.get("hasFreeUploadSlot")),
                    upload_speed=int(response.get("uploadSpeed") or 0),
                    queue_length=int(response.get("queueLength") or 0),
                )
            )
    return found


async def search(text: str, on_poll: Poll | None = None) -> list[Candidate]:
    """Every file slskd found for `text`. The search is deleted from slskd afterwards, however
    it ended; `on_poll` runs each time slskd is asked whether it's done, and may raise to stop
    it.

    A poll slskd doesn't answer (in time) counts as "not done yet". Raises `slskd.SlskdTrouble`
    when slskd can't start the search (slskd 0.26.2 answers 409 while it isn't logged in:
    `search_refused_logged_out.json`), answers none of the polls, fails the responses fetch (a
    timeout twice), or finds nothing while it isn't logged in (a lapse mid-search ends it at once,
    empty: `search_disconnected_midway.json`)."""
    try:
        started = await slskd.start_search(text)
    except httpx.HTTPError as exc:
        log.warning("slskd couldn't start a search: %s", http.describe_error(exc))
        raise slskd.SlskdTrouble from exc
    search_id = started["id"]
    try:
        began = clock.now()
        waited = 0.0
        answered = False
        while True:
            if on_poll is not None:
                await on_poll()
            try:
                done = bool((await slskd.get_search(search_id)).get("isComplete"))
                answered = True
            except httpx.HTTPError as exc:
                log.info("slskd didn't say how the search goes: %s", http.describe_error(exc))
                done = False
            # The polls' pauses, or the time gone by when polls took longer (timing out).
            longest = max(waited, (clock.now() - began).total_seconds()) >= _LONGEST_S
            if done or longest:
                break
            await clock.sleep(_POLL_S)
            waited += _POLL_S
        if not answered:
            raise slskd.SlskdTrouble
        try:
            responses = await slskd.search_responses(search_id)
        except httpx.HTTPError as exc:
            log.warning("slskd couldn't hand over a search's results: %s",
                        http.describe_error(exc))  # fmt: skip
            raise slskd.SlskdTrouble from exc
    finally:
        try:
            await slskd.delete_search(search_id)
        except Exception:  # slskd keeps it; nothing else depends on it
            log.warning("Couldn't delete the slskd search %s", search_id, exc_info=True)
    if not responses and not await slskd.logged_in():
        raise slskd.SlskdTrouble
    return _candidates(responses)


async def _search_through_trouble(
    text: str, on_poll: Poll | None, trouble: slskd.TroubleWait
) -> list[Candidate]:
    """`search`, with slskd trouble waited out: once slskd is back, the same text is searched
    again. Raises `slskd.OutOfReach` when it isn't."""
    while True:
        try:
            found = await search(text, on_poll)
        except slskd.SlskdTrouble:
            await trouble.wait()
            continue
        trouble.over()
        return found


async def find_candidates(
    target: Target, tried: set[tuple[str, str]], on_poll: Poll | None = None
) -> list[Candidate]:
    """The files worth downloading for `target`, best first, leaving out the ones in `tried`
    (peer, filename); `on_poll` as for `search`. slskd trouble is waited out; raises
    `slskd.OutOfReach` when slskd doesn't come back."""
    floor, ceiling = await user_settings.quality_range()
    quality_range = QualityRange(floor, ceiling)
    texts = [search_text(target)]
    if (title_alone := clean_title(target.title)) != texts[0]:
        texts.append(title_alone)
    usable: list[Candidate] = []
    trouble = slskd.TroubleWait(on_poll)
    for text in texts:
        found = await _search_through_trouble(text, on_poll, trouble)
        usable = [
            c
            for c in found
            if (c.peer, c.filename) not in tried and qualifies(c, target, quality_range)
        ]
        log.info("Soulseek: %d of %d files for %r qualify", len(usable), len(found), text)
        if usable:
            break
    album_sources = {
        (peer, file[: len(file) - len(re.split(r"[\\/]", file)[-1])])
        for peer, file in await store.album_sources(target)
    }
    return rank(usable, target, album_sources)
