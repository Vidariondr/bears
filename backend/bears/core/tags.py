"""An audio file's tags in one vocabulary.

Everything in Bears that reads or writes a file's tags goes through here, so there is exactly one
place that knows how Bears' field names map onto mutagen's per-container "easy" keys and onto the
field names Navidrome's PID expressions use. The vocabulary is `TrackTags`' field names, which
are also the Candidate field names the importer uses.

`pid_impact` is the single place the Navidrome PID rule is enforced for tag writes (see
docs/navidrome-pid.md): call it before `write_tags` on any file that is, or is about to replace,
a library track.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

import mutagen
from mutagen.aiff import AIFF
from mutagen.easyid3 import EasyID3
from mutagen.easymp4 import EasyMP4Tags
from mutagen.wave import WAVE

from bears.config import settings
from bears.core.pid import PidImpact, check_pid_impact, parse_pid_expression

# Vorbis comments (FLAC/OGG/Opus) accept arbitrary string keys natively, so the MusicBrainz id
# keys already round-trip there with no extra setup. ID3 (MP3) and MP4 restrict the easy
# interface to a known key set, so register the same freeform mappings Picard uses —
# TXXX:"MusicBrainz ... Id" for ID3, and the matching "----:com.apple.iTunes:..." freeform atom
# for MP4 — so other taggers/players (and Navidrome, see docs/navidrome-tags.md) recognize them.
# Registration is idempotent, safe to call at import time.
_MUSICBRAINZ_FREEFORM = {
    "musicbrainz_trackid": "MusicBrainz Track Id",
    "musicbrainz_releasetrackid": "MusicBrainz Release Track Id",
    "musicbrainz_albumid": "MusicBrainz Album Id",
}
for _key, _description in _MUSICBRAINZ_FREEFORM.items():
    EasyID3.RegisterTXXXKey(_key, _description)
    EasyMP4Tags.RegisterFreeformKey(_key, _description)


@dataclass(frozen=True)
class TrackTags:
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    track: int | None = None
    disc: int | None = None
    year: int | None = None
    # The MusicBrainz *recording* id, under Picard's "MusicBrainz Track Id" tag names. Navidrome
    # reads it as musicbrainz_recordingid, which no default PID expression uses.
    musicbrainz_trackid: str | None = None
    # The MusicBrainz *release track* id: what Navidrome calls musicbrainz_trackid, the track
    # PID's priority field. Bears reads it but nothing sets it yet (docs/navidrome-tags.md).
    musicbrainz_releasetrackid: str | None = None
    musicbrainz_albumid: str | None = None

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> "TrackTags":
        """Build from any mapping in this vocabulary (e.g. a Candidate dict plus user overrides).
        Unknown keys are ignored; blank values count as absent; numeric fields are coerced."""
        kwargs: dict[str, Any] = {}
        for f in fields(cls):
            value = values.get(f.name)
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            kwargs[f.name] = (
                _leading_int(str(value)) if f.name in _INT_FIELDS else str(value).strip()
            )
        return cls(**kwargs)

    def as_dict(self) -> dict[str, Any]:
        """Only the fields that are set."""
        return {k: v for k, v in asdict(self).items() if v is not None}

    def merged_with(self, other: "TrackTags") -> "TrackTags":
        """`self` with every field `other` sets taking precedence."""
        return replace(self, **other.as_dict())


_INT_FIELDS = {"track", "disc", "year"}

# TrackTags field -> mutagen easy key.
_EASY_KEYS = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "album_artist": "albumartist",
    "track": "tracknumber",
    "disc": "discnumber",
    "year": "date",
    "musicbrainz_trackid": "musicbrainz_trackid",
    "musicbrainz_releasetrackid": "musicbrainz_releasetrackid",
    "musicbrainz_albumid": "musicbrainz_albumid",
}


class UnsupportedTagFormatError(Exception):
    """The file isn't audio mutagen can open, or its container has no easy tag interface
    (WAVE/AIFF: mutagen never gives those an easy wrapper, so tags can't be read or written)."""


def _leading_int(value: str) -> int | None:
    # "3/12" (track/total) -> 3; "1989-04-17" -> 1989.
    digits = ""
    for ch in value.strip():
        if not ch.isdigit():
            break
        digits += ch
    return int(digits) if digits else None


def open_audio(path: Path, *, easy: bool = True) -> Any:
    """Open a taggable audio file with mutagen: its "easy" interface by default, or with
    `easy=False` the raw tag frames/atoms/comments. Raises UnsupportedTagFormatError for a file
    mutagen can't read and for files without tag support (WAV/AIFF)."""
    try:
        audio = mutagen.File(path, easy=easy)
    except Exception as exc:
        # Technical on purpose: routers map this error to plain copy for the user.
        reason = f"cannot read audio file {path}: {exc}"  # exc-text-ok: never shown as copy
        raise UnsupportedTagFormatError(reason) from exc
    if audio is None:
        raise UnsupportedTagFormatError(f"unsupported or unreadable audio file: {path}")
    if isinstance(audio, (WAVE, AIFF)):
        raise UnsupportedTagFormatError(
            f"{type(audio).__name__} files have no supported tag interface: {path}"
        )
    return audio


def read_tags(path: Path) -> TrackTags:
    audio = open_audio(path)
    raw: dict[str, str] = {}
    for field, easy_key in _EASY_KEYS.items():
        values = audio.get(easy_key)
        if values:
            raw[field] = str(values[0])
    return TrackTags.from_mapping(raw)


def write_tags(path: Path, tags: TrackTags) -> None:
    """Write every field `tags` sets; fields it leaves as None are left untouched in the file."""
    audio = open_audio(path)
    if audio.tags is None:
        audio.add_tags()
    for field, value in tags.as_dict().items():
        audio[_EASY_KEYS[field]] = str(value)
    audio.save()


# Navidrome PID expression field name -> TrackTags field. Navidrome's names are not the file's
# tag names: its musicbrainz_trackid is the release track id, not the recording id Bears keeps in
# TrackTags.musicbrainz_trackid (docs/navidrome-tags.md). Names Bears doesn't model (e.g.
# "albumversion", "musicbrainz_recordingid") are simply never seen as present or edited.
# "albumid" is special: it is the album's own PID, so it counts as edited exactly when the album
# PID expression says so.
_PID_FIELDS = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "albumartist": "album_artist",
    "albumartistid": "album_artist",
    "tracknumber": "track",
    "discnumber": "disc",
    "date": "year",
    "year": "year",
    "releasedate": "year",
    "originaldate": "year",
    "musicbrainz_trackid": "musicbrainz_releasetrackid",
    "musicbrainz_albumid": "musicbrainz_albumid",
}
_ALBUM_PID_FIELD = "albumid"


def _pid_view(tags: TrackTags) -> dict[str, str | None]:
    values = asdict(tags)
    return {
        pid_name: (str(values[field]) if values[field] is not None else None)
        for pid_name, field in _PID_FIELDS.items()
    }


def _edited_pid_fields(current: TrackTags, proposed: TrackTags) -> set[str]:
    current_values = asdict(current)
    edited = {
        field for field, value in proposed.as_dict().items() if current_values[field] != value
    }
    return {pid_name for pid_name, field in _PID_FIELDS.items() if field in edited}


def _changed_pid_fields(current: TrackTags, result: TrackTags) -> set[str]:
    """Like `_edited_pid_fields`, but `result` is the whole tag set the file will end up with,
    so a field it lacks counts as removed rather than untouched."""
    current_values, result_values = asdict(current), asdict(result)
    changed = {field for field in current_values if current_values[field] != result_values[field]}
    return {pid_name for pid_name, field in _PID_FIELDS.items() if field in changed}


def _pid_verdict(
    current: TrackTags, edited: set[str], track_expr: str | None, album_expr: str | None
) -> PidImpact:
    current_view = _pid_view(current)

    album_impact = check_pid_impact(
        parse_pid_expression(album_expr or settings.pid_album_expr), current_view, edited
    )
    if album_impact.changes:
        edited.add(_ALBUM_PID_FIELD)
    # Navidrome always has an album PID, so the "albumid" fallback field is never absent.
    current_view[_ALBUM_PID_FIELD] = "present"

    return check_pid_impact(
        parse_pid_expression(track_expr or settings.pid_track_expr), current_view, edited
    )


def pid_impact(
    path: Path,
    proposed: TrackTags,
    track_expr: str | None = None,
    album_expr: str | None = None,
) -> PidImpact:
    """Would writing `proposed` onto the file at `path` change its Navidrome track PID?

    Fields `proposed` leaves as None are treated as untouched (that's what `write_tags` does
    with them). Expressions default to the configured `pid_track_expr` / `pid_album_expr`.
    Raises UnsupportedTagFormatError if the file's current tags can't be read.
    """
    current = read_tags(path)
    return _pid_verdict(current, _edited_pid_fields(current, proposed), track_expr, album_expr)


def replacement_pid_impact(
    target: Path,
    source: Path,
    proposed: TrackTags,
    track_expr: str | None = None,
    album_expr: str | None = None,
) -> PidImpact:
    """Would retagging `source` with `proposed` and moving it over the library file at `target`
    change that track's Navidrome PID?

    Unlike `pid_impact`, a field `proposed` leaves as None isn't untouched: it ends up with
    whatever `source` holds, or absent, since `target`'s own tags don't survive the move. A
    `source` whose tags can't be read counts as untagged (writing to it will fail anyway).
    Raises UnsupportedTagFormatError if `target`'s tags can't be read.
    """
    current = read_tags(target)
    try:
        source_tags = read_tags(source)
    except UnsupportedTagFormatError:
        source_tags = TrackTags()
    result = source_tags.merged_with(proposed)
    return _pid_verdict(current, _changed_pid_fields(current, result), track_expr, album_expr)
