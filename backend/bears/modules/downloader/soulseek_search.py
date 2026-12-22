"""The Soulseek search: search slskd, keep the files that qualify for the request, best first.

Deliberately simple for now (ticket 02): search `artist title`; a file qualifies when its name
(without folder and extension) contains every word of the title, ignoring case and accents, and
its length, when slskd reports one and the request has a duration, is within 10 s of it. Files
are kept in slskd's order. Ticket 03 replaces the rules and the ranking."""

import logging
import re
import unicodedata
from dataclasses import dataclass

from bears.modules.downloader import clock, slskd
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

# How often to ask slskd whether the search is done, and how long to wait at most.
_POLL_S = 1.0
_LONGEST_S = 60.0
LENGTH_TOLERANCE_S = 10
# What a downloaded track can be; anything else (cover images, .lrc, .cue, .m3u...) is ignored.
AUDIO_EXTENSIONS = {
    "flac", "mp3", "m4a", "aac", "alac", "ogg", "opus", "wav", "aiff", "aif", "wma", "ape", "wv",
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


def _fold(text: str) -> str:
    """Lower case without accents: "Café" -> "cafe"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", _fold(text))


def qualifies(candidate: Candidate, target: Target) -> bool:
    if candidate.extension not in AUDIO_EXTENSIONS:
        return False
    stem = candidate.name.rsplit(".", 1)[0]
    name_words = set(_words(stem))
    if not all(word in name_words for word in _words(target.title)):
        return False
    if candidate.length is not None and target.duration is not None:
        return abs(candidate.length - target.duration) <= LENGTH_TOLERANCE_S
    return True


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


async def search(text: str) -> list[Candidate]:
    """Every file slskd found for `text` (the search is deleted from slskd afterwards)."""
    started = await slskd.start_search(text)
    search_id = started["id"]
    waited = 0.0
    while not (await slskd.get_search(search_id)).get("isComplete") and waited < _LONGEST_S:
        await clock.sleep(_POLL_S)
        waited += _POLL_S
    responses = await slskd.search_responses(search_id)
    await slskd.delete_search(search_id)
    return _candidates(responses)


async def find_candidates(target: Target, tried: set[tuple[str, str]]) -> list[Candidate]:
    """The files worth downloading for `target`, best first, leaving out the ones in `tried`
    (peer, filename)."""
    found = await search(f"{target.artist} {target.title}")
    usable = [c for c in found if (c.peer, c.filename) not in tried and qualifies(c, target)]
    log.info("Soulseek: %d of %d files qualify for %r", len(usable), len(found), target.title)
    return usable
