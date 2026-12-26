"""An audio file's tags in one vocabulary.

Everything in Bears that reads or writes a file's tags goes through here, so there is exactly one
place that knows how Bears' field names map onto mutagen's per-container "easy" keys and onto the
field names Navidrome's PID expressions use. The vocabulary is `TrackTags`' field names, which
are also the Candidate field names the importer uses.

`pid_impact` is the single place the Navidrome PID rule is enforced for tag writes (see
docs/navidrome-pid.md): call it before `write_tags` on any file that is, or is about to replace,
a library track.
"""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

import mutagen
from mutagen.aiff import AIFF
from mutagen.apev2 import APENoHeaderError, APEv2
from mutagen.easyid3 import EasyID3
from mutagen.easymp4 import EasyMP4Tags
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TCOM, TCON, TDRC, TSRC, USLT
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4FreeForm, MP4Tags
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
    # The Release's disambiguation comment ("Streaming release"): Navidrome's `albumversion`.
    "musicbrainz_albumcomment": "MusicBrainz Album Comment",
}
# Separate artists (GLOSSARY.md) as the multi-valued tags Navidrome reads instead of splitting the
# single artist string: TXXX:ARTISTS / TXXX:ALBUMARTISTS, the same names as freeform MP4 atoms,
# and Vorbis ARTISTS / ALBUMARTISTS. Navidrome reads TXXX and freeform atoms by their name alone,
# so "ALBUM ARTISTS" (with a space) wouldn't match its `albumartists` (docs/navidrome-tags.md).
_SEPARATE_ARTISTS_FREEFORM = {"artists": "ARTISTS", "albumartists": "ALBUMARTISTS"}
for _key, _description in {**_MUSICBRAINZ_FREEFORM, **_SEPARATE_ARTISTS_FREEFORM}.items():
    EasyID3.RegisterTXXXKey(_key, _description)
    EasyMP4Tags.RegisterFreeformKey(_key, _description)
# ISRC: EasyID3 maps "isrc" to TSRC and Vorbis comments use ISRC natively; MP4 needs the freeform
# atom other taggers write.
EasyMP4Tags.RegisterFreeformKey("isrc", "ISRC")

# The audio files Bears looks at, by extension; anything else in a folder is ignored.
AUDIO_EXTENSIONS = {".mp3", ".flac", ".m4a", ".ogg", ".oga", ".opus", ".wav", ".aiff", ".aif"}

# Explicit rather than `mimetypes`, whose answers vary with the host's /etc/mime.types.
_AUDIO_MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".wav": "audio/wav",
    ".aif": "audio/aiff",
    ".aiff": "audio/aiff",
    ".wma": "audio/x-ms-wma",
}


def audio_media_type(path: Path) -> str:
    """The Content-Type to stream an audio file with, for the in-browser preview player."""
    return _AUDIO_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


@dataclass(frozen=True)
class TrackTags:
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    track: int | None = None
    disc: int | None = None
    # How many discs the album has: the `/M` of the disc tag (`2/2`), or Vorbis DISCTOTAL /
    # TOTALDISCS. Written with `disc`; in no PID.
    disc_total: int | None = None
    year: int | None = None
    # The Release's disambiguation comment ("Streaming release"), Picard's MusicBrainz Album
    # Comment. Navidrome reads it as `albumversion`, a field of the default album PID.
    album_comment: str | None = None
    # The MusicBrainz *recording* id, under Picard's "MusicBrainz Track Id" tag names. Navidrome
    # reads it as musicbrainz_recordingid, which no default PID expression uses.
    musicbrainz_trackid: str | None = None
    # The MusicBrainz *release track* id: what Navidrome calls musicbrainz_trackid, the track
    # PID's priority field (docs/navidrome-tags.md). MusicBrainz-backed Candidates set it.
    musicbrainz_releasetrackid: str | None = None
    musicbrainz_albumid: str | None = None
    # Separate artists (GLOSSARY.md): the names Navidrome makes artists of, while `artist` /
    # `album_artist` stay the display strings ("Calvin Harris feat. Rihanna"). None leaves the
    # file's list alone; an empty tuple means no list, so writing it removes the file's.
    artists: tuple[str, ...] | None = None
    album_artists: tuple[str, ...] | None = None
    # Every genre the file names (a multi-valued tag), like the lists above. In no PID.
    genre: tuple[str, ...] | None = None
    # Read-only: read and stored (the Library matches Releases on it), never written by
    # `write_tags`, since no Candidate carries one.
    isrc: str | None = None

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> "TrackTags":
        """Build from any mapping in this vocabulary (e.g. a Candidate dict plus user overrides).
        Unknown keys are ignored; blank values count as absent; numeric fields are coerced. A list
        field takes a list of names, blank ones dropped; present but empty, it means no list."""
        kwargs: dict[str, Any] = {}
        for f in fields(cls):
            value = values.get(f.name)
            if f.name in _LIST_FIELDS:
                if value is not None:
                    names = [value] if isinstance(value, str) else value
                    kwargs[f.name] = tuple(str(n).strip() for n in names if str(n).strip())
                continue
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            kwargs[f.name] = (
                _leading_int(str(value)) if f.name in _INT_FIELDS else str(value).strip()
            )
        return cls(**kwargs)

    def as_dict(self) -> dict[str, Any]:
        """Only the fields that are set (lists as JSON-ready lists, an empty one included)."""
        return {
            k: list(v) if isinstance(v, tuple) else v
            for k, v in asdict(self).items()
            if v is not None
        }

    def merged_with(self, other: "TrackTags") -> "TrackTags":
        """`self` with every field `other` sets taking precedence."""
        return replace(
            self, **{f.name: v for f in fields(other) if (v := getattr(other, f.name)) is not None}
        )


_INT_FIELDS = {"track", "disc", "disc_total", "year"}
_LIST_FIELDS = {"artists", "album_artists", "genre"}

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
    "album_comment": "musicbrainz_albumcomment",
    "artists": "artists",
    "album_artists": "albumartists",
    "genre": "genre",
}
# Vorbis comments may hold the disc total in a tag of its own; the disc tag's `/M` is read
# first. Bears writes it as DISCTOTAL, as Picard does.
_VORBIS_DISC_TOTAL_KEYS = ("disctotal", "totaldiscs")
# Read like _EASY_KEYS, never written.
_READ_ONLY_EASY_KEYS = {"isrc": "isrc"}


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


def has_tag_interface(path: Path) -> bool:
    """False for an audio file Bears reads as untagged (WAV/AIFF: `open_audio` refuses them, the
    scan reads them as untagged); True for anything else, unreadable files included."""
    try:
        return not isinstance(mutagen.File(path), (WAVE, AIFF))
    except Exception:  # mutagen raises its own error per format
        return True


def read_tags(path: Path) -> TrackTags:
    return tags_of(open_audio(path))


def tags_of(audio: Any) -> TrackTags:
    """The tags of a file `open_audio` (or `mutagen.File(..., easy=True)`) opened."""
    raw: dict[str, Any] = {}
    for field, easy_key in {**_EASY_KEYS, **_READ_ONLY_EASY_KEYS}.items():
        values = audio.get(easy_key)
        if values:
            raw[field] = [str(v) for v in values] if field in _LIST_FIELDS else str(values[0])
    raw["disc_total"] = _disc_total(audio)
    return TrackTags.from_mapping(raw)


def _disc_total(audio: Any) -> str | None:
    """The `M` of a `N/M` disc tag, else a Vorbis comment's own disc total."""
    _, _, total = str((audio.get("discnumber") or [""])[0]).partition("/")
    if total.strip():
        return total
    if _is_vorbis(audio):
        for key in _VORBIS_DISC_TOTAL_KEYS:
            if audio.get(key):
                return str(audio[key][0])
    return None


def _is_vorbis(audio: Any) -> bool:
    """A file whose easy keys are its raw Vorbis comment keys (FLAC, Ogg Vorbis, Opus)."""
    return not isinstance(audio.tags, (EasyID3, EasyMP4Tags))


def tags_after_write(
    current: TrackTags, tags: TrackTags, *, clear: Collection[str] = ()
) -> TrackTags:
    """The tags a file holding `current` ends up with after `write_tags(path, tags,
    clear=clear)`: `tags`, with the file's own value wherever `tags` leaves a field None and
    doesn't clear it."""
    return replace(current, **{f: None for f in clear}).merged_with(tags)


def write_tags(
    path: Path, tags: TrackTags, *, exact: bool = False, clear: Collection[str] = ()
) -> None:
    """Write every field `tags` sets; fields it leaves as None are left untouched in the file,
    or with `exact`, removed from it, so the file ends up with exactly `tags` (how a Library edit
    puts a file's "before" back). `clear`: fields removed when `tags` leaves them None, the rest
    left untouched. A list is written as a multi-valued tag, and an empty one removes the
    file's."""
    audio = open_audio(path)
    if audio.tags is None:
        audio.add_tags()
    current = tags_of(audio)
    values = tags.as_dict()
    for field, key in _EASY_KEYS.items():
        if (exact or field in clear) and field not in values and key in audio:
            del audio[key]
    _write_disc(audio, current, tags, exact=exact, clear=clear)
    for field, value in values.items():
        if field in _READ_ONLY_EASY_KEYS or field in _DISC_FIELDS:
            continue
        key = _EASY_KEYS[field]
        if field not in _LIST_FIELDS:
            audio[key] = str(value)
        elif value:
            audio[key] = value
        elif key in audio:
            del audio[key]
    audio.save()


_DISC_FIELDS = {"disc", "disc_total"}


def _write_disc(
    audio: Any, current: TrackTags, tags: TrackTags, *, exact: bool, clear: Collection[str]
) -> None:
    """The disc tag as `write_tags` leaves it: `N/M` (Vorbis: DISCNUMBER `N`, DISCTOTAL `M`),
    each part `tags`' or, where it leaves one None, the file's own unless removed. A total
    without a disc number isn't written."""
    kept = {f: None if exact or f in clear else getattr(current, f) for f in _DISC_FIELDS}
    disc = tags.disc if tags.disc is not None else kept["disc"]
    total = tags.disc_total if tags.disc_total is not None else kept["disc_total"]
    if (disc, total) == (current.disc, current.disc_total):
        return  # untouched, so a file's own spelling (`02/02`, TOTALDISCS) stays
    vorbis = _is_vorbis(audio)
    for key in ("discnumber", *(_VORBIS_DISC_TOTAL_KEYS if vorbis else ())):
        if key in audio:
            del audio[key]
    if disc is None:
        return
    if vorbis:
        audio["discnumber"] = str(disc)
        if total is not None:
            audio["disctotal"] = str(total)
    else:
        audio["discnumber"] = f"{disc}/{total}" if total is not None else str(disc)


# ReplayGain tag names, as every container spells them once upper-cased. bears.core.replaygain
# writes them; Leftover-tag removal keeps them.
REPLAYGAIN_TAGS = frozenset(
    {
        "REPLAYGAIN_TRACK_GAIN",
        "REPLAYGAIN_TRACK_PEAK",
        "REPLAYGAIN_ALBUM_GAIN",
        "REPLAYGAIN_ALBUM_PEAK",
        "R128_TRACK_GAIN",
        "R128_ALBUM_GAIN",
    }
)
# The MP4 freeform atom prefix for tags other taggers write, e.g. replaygain_track_gain.
MP4_FREEFORM_PREFIX = "----:com.apple.iTunes:"

# Besides what Bears writes, Accept keeps genre, composer, lyrics (plain and synced), ReplayGain
# and embedded pictures, which the Cover art mode step owns (GLOSSARY.md, Leftover tag).
_KEPT_ID3_FRAMES = {"TCON", "TCOM", "USLT", "SYLT", "APIC", "RVA2"}  # RVA2: ID3's ReplayGain
_KEPT_MP4_KEYS = {"©gen", "gnre", "©wrt", "©lyr", "covr"}  # gnre: the legacy numeric genre
_KEPT_VORBIS_KEYS = {
    *_EASY_KEYS.values(),  # Vorbis comment keys are the easy keys
    *_VORBIS_DISC_TOTAL_KEYS,
    "genre",
    "composer",
    "lyrics",
    "unsyncedlyrics",
    "metadata_block_picture",
    "coverart",
    "coverartmime",
    *(name.lower() for name in REPLAYGAIN_TAGS),
}
# APEv2 items (on an MP3) worth keeping; Bears' own fields aren't among them, since Bears writes
# those to ID3 and a stale APEv2 copy would contradict it.
_KEPT_APE_KEYS = {"genre", "composer", "lyrics", *(name.lower() for name in REPLAYGAIN_TAGS)}


def _raw_keys_written(setters: Mapping[str, Any], empty_tags: Any) -> set[str]:
    """The raw keys `write_tags` writes, found by writing each of `_EASY_KEYS` into an empty tag
    object, so the keep list follows what Bears writes rather than copying it."""
    for key in _EASY_KEYS.values():
        setters[key](empty_tags, key, ["1"])
    return set(empty_tags.keys())


_KEPT_ID3_KEYS = _raw_keys_written(EasyID3.Set, ID3())
_KEPT_MP4_EASY_KEYS = _raw_keys_written(EasyMP4Tags.Set, MP4Tags())


def is_replaygain_id3_frame(frame: Any) -> bool:
    """An ID3 TXXX frame holding a ReplayGain tag, in any spelling."""
    return frame.FrameID == "TXXX" and frame.desc.upper() in REPLAYGAIN_TAGS


def is_replaygain_mp4_key(key: str) -> bool:
    """An MP4 freeform atom key holding a ReplayGain tag, in any spelling."""
    name = key.removeprefix(MP4_FREEFORM_PREFIX)
    return name != key and name.upper() in REPLAYGAIN_TAGS


def _keeps_id3(key: str, frame: Any) -> bool:
    return (
        key in _KEPT_ID3_KEYS or frame.FrameID in _KEPT_ID3_FRAMES or is_replaygain_id3_frame(frame)
    )


def _keeps_mp4(key: str) -> bool:
    return key in _KEPT_MP4_EASY_KEYS or key in _KEPT_MP4_KEYS or is_replaygain_mp4_key(key)


# A date that says more than its year: `2016-07`, `2016-07-21`, `2016-07-21 12:35:21`, ...
_DATE_WITH_MORE_THAN_A_YEAR = re.compile(r"(\d{4})-\d")


def _years_of(dates: Iterable[str]) -> list[str]:
    """Each date as just its year; a date that's already a year, or has no year Bears can read,
    stays as it is."""
    years = []
    for date in dates:
        match = _DATE_WITH_MORE_THAN_A_YEAR.match(date.strip())
        years.append(match.group(1) if match else date)
    return years


def remove_leftover_tags(path: Path) -> None:
    """Remove every Leftover tag (GLOSSARY.md): keep only the fields Bears writes (`TrackTags`,
    with whatever values the file holds now), genre, lyrics, composer, ReplayGain and embedded
    pictures. Tag blocks Bears never writes go too: an MP3's ID3v1 tag and the leftovers in its
    APEv2 tag, a FLAC's ID3 tag. A kept date keeps only its year (`2016-07-21 12:35:21` ->
    `2016`), like the year Bears writes itself (issue 31).

    Call it before `write_tags`, so a field the written `TrackTags` leaves as None keeps the
    file's value. Every tag it removes is outside the fields `pid_impact` and
    `replacement_pid_impact` model, and they read the date as its year, so their verdicts
    already describe the cleared file.
    Raises UnsupportedTagFormatError like `open_audio`."""
    audio = open_audio(path, easy=False)
    tags = audio.tags
    if isinstance(tags, ID3):
        for key, frame in list(tags.items()):
            if not _keeps_id3(key, frame):
                del tags[key]
        if "TDRC" in tags:
            date = tags["TDRC"]
            tags.add(TDRC(encoding=date.encoding, text=_years_of(str(t) for t in date.text)))
    elif isinstance(audio, MP4):
        for key in list(tags or {}):
            if not _keeps_mp4(key):
                del tags[key]
        if tags and "©day" in tags:
            tags["©day"] = _years_of(tags["©day"])
    elif tags is not None:
        # Vorbis comments (FLAC, Ogg Vorbis, Opus): keys are case-insensitive. Iterating the
        # comments themselves yields (key, value) pairs, hence keys().
        for key in {key.lower() for key in tags.keys()}:  # noqa: SIM118
            if key not in _KEPT_VORBIS_KEYS:
                del tags[key]
        if "date" in tags:
            tags["date"] = _years_of(tags["date"])
    if isinstance(audio, MP3):
        if tags is not None:
            audio.save(v1=0)  # v1=0 removes the ID3v1 tag
        _remove_apev2_leftovers(path)
    elif isinstance(audio, FLAC):
        audio.save(deleteid3=True)
    elif tags is not None:
        audio.save()


# The fields besides Bears' own that Accept keeps (genre, composer, plain lyrics), by container.
_KEPT_FIELDS_ID3 = {"genre": "TCON", "composer": "TCOM", "lyrics": "USLT"}
_KEPT_FIELDS_MP4 = {"genre": "©gen", "composer": "©wrt", "lyrics": "©lyr"}
_KEPT_FIELDS_VORBIS = {"genre": "genre", "composer": "composer", "lyrics": "lyrics"}


def _kept_fields(path: Path) -> tuple[Any, dict[str, list[str]]]:
    audio = open_audio(path, easy=False)
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    values: dict[str, list[str]] = {}
    if isinstance(tags, ID3):
        for name, frame_id in _KEPT_FIELDS_ID3.items():
            texts = [str(t) for f in tags.getall(frame_id) for t in _as_list(f.text)]
            if texts:
                values[name] = texts
    elif isinstance(audio, MP4):
        for name, key in _KEPT_FIELDS_MP4.items():
            if tags.get(key):
                values[name] = [str(v) for v in tags[key]]
    else:
        for name, key in _KEPT_FIELDS_VORBIS.items():
            if tags.get(key):
                values[name] = [str(v) for v in tags[key]]
    return audio, values


def _as_list(text: Any) -> list[Any]:
    return text if isinstance(text, list) else [text]


def copy_kept_tags(src: Path, dst: Path) -> None:
    """Make `dst`'s genre, composer, (plain) lyrics and ISRC `src`'s, across formats too: a field
    `src` lacks is removed from `dst`. Synced lyrics (ID3 SYLT) go along between MP3s; other
    formats keep synced lyrics as `.lrc` sidecars or in the plain lyrics. For a file that
    replaces another's audio under its tags (`write_tags` never writes the ISRC).
    Raises UnsupportedTagFormatError like `open_audio`."""
    src_audio, values = _kept_fields(src)
    isrc = tags_of(open_audio(src)).isrc
    audio, _ = _kept_fields(dst)
    tags = audio.tags
    if isinstance(tags, ID3):
        for frame_id in (*_KEPT_FIELDS_ID3.values(), "TSRC"):
            tags.delall(frame_id)
        if "genre" in values:
            tags.add(TCON(encoding=3, text=values["genre"]))
        if "composer" in values:
            tags.add(TCOM(encoding=3, text=values["composer"]))
        if "lyrics" in values:
            tags.add(USLT(encoding=3, lang="eng", desc="", text="\n".join(values["lyrics"])))
        if isrc:
            tags.add(TSRC(encoding=3, text=[isrc]))
        if isinstance(src_audio.tags, ID3):
            tags.delall("SYLT")
            for frame in src_audio.tags.getall("SYLT"):
                tags.add(frame)
    else:
        mp4 = isinstance(audio, MP4)
        keys = _KEPT_FIELDS_MP4 if mp4 else _KEPT_FIELDS_VORBIS
        for name, key in keys.items():
            if name in values:
                tags[key] = values[name]
            elif key in tags:
                del tags[key]
        isrc_key = MP4_FREEFORM_PREFIX + "ISRC" if mp4 else "isrc"
        if isrc:
            tags[isrc_key] = [MP4FreeForm(isrc.encode())] if mp4 else [isrc]
        elif isrc_key in tags:
            del tags[isrc_key]
    audio.save()


def _remove_apev2_leftovers(path: Path) -> None:
    """An MP3's APEv2 tag isn't loaded by mutagen.File, but players and Navidrome may read it:
    remove its Leftover tags (pictures stay), and the whole tag if nothing is left."""
    try:
        ape = APEv2(path)
    except APENoHeaderError:
        return
    leftovers = [
        key
        for key in ape
        if key.lower() not in _KEPT_APE_KEYS and not key.lower().startswith("cover art")
    ]
    if not leftovers:
        return
    for key in leftovers:
        del ape[key]
    if len(ape) == 0:
        ape.delete(path)
    else:
        ape.save(path)


# Navidrome PID expression field name -> TrackTags field. Navidrome's names are not the file's
# tag names: its musicbrainz_trackid is the release track id, not the recording id Bears keeps in
# TrackTags.musicbrainz_trackid (docs/navidrome-tags.md). Its `albumversion` is the MusicBrainz
# Album Comment (`album_comment`). Names Bears doesn't model (e.g. "musicbrainz_recordingid")
# are simply never seen as present or edited.
# "albumid" is special: it is the album's own PID, so it counts as edited exactly when the album
# PID expression says so. The album artist fields are `_album_artist_view`'s.
_PID_FIELDS = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "tracknumber": "track",
    "discnumber": "disc",
    "date": "year",
    "year": "year",
    "releasedate": "year",
    "originaldate": "year",
    "musicbrainz_trackid": "musicbrainz_releasetrackid",
    "musicbrainz_albumid": "musicbrainz_albumid",
    "albumversion": "album_comment",
}
_ALBUM_ARTIST_PID_FIELDS = ("albumartist", "albumartistid")
_ALBUM_PID_FIELD = "albumid"


def _album_artist_view(tags: TrackTags) -> str | None:
    """The album artist Navidrome hashes into `albumartistid` (`album_artist_name`: the album
    artist tag, else the Separate album artists, else the first track artist), so on a file
    without an album artist an artist edit re-keys the album. One exception: when the first
    track artist has to be cut out of the artist tag, the whole tag stands in, since the split
    rules Bears knows may not be Navidrome's (a needless prompt beats a lost star)."""
    from bears.core.library.grouping import album_artist_name  # core.library imports this module

    if not (tags.album_artist and tags.album_artist.strip()) and not (
        tags.album_artists or tags.artists
    ):
        return tags.artist or None
    return album_artist_name(tags)


def _pid_view(tags: TrackTags) -> dict[str, str | None]:
    values = asdict(tags)
    view = {
        pid_name: (str(values[field]) if values[field] is not None else None)
        for pid_name, field in _PID_FIELDS.items()
    }
    view.update(dict.fromkeys(_ALBUM_ARTIST_PID_FIELDS, _album_artist_view(tags)))
    return view


def _changed_pid_fields(current: TrackTags, result: TrackTags) -> set[str]:
    """The PID fields whose value differs between a file tagged `current` and the same file
    tagged exactly `result` (a field `result` lacks counts as removed)."""
    before, after = _pid_view(current), _pid_view(result)
    return {name for name in before if before[name] != after[name]}


def _edited_pid_fields(current: TrackTags, proposed: TrackTags) -> set[str]:
    """Like `_changed_pid_fields`, but the fields `proposed` leaves as None stay untouched."""
    return _changed_pid_fields(current, current.merged_with(proposed))


@dataclass(frozen=True)
class ReplacementPidImpact:
    """`replacement_pid_impact`'s verdicts: the track PID's, and the album PID's that feeds it."""

    track: PidImpact
    album: PidImpact


def _pid_verdict(
    current: TrackTags, edited: set[str], track_expr: str | None, album_expr: str | None
) -> ReplacementPidImpact:
    current_view = _pid_view(current)

    album_impact = check_pid_impact(
        parse_pid_expression(album_expr or settings.pid_album_expr), current_view, edited
    )
    if album_impact.changes:
        edited.add(_ALBUM_PID_FIELD)
    # Navidrome always has an album PID, so the "albumid" fallback field is never absent.
    current_view[_ALBUM_PID_FIELD] = "present"

    track_impact = check_pid_impact(
        parse_pid_expression(track_expr or settings.pid_track_expr), current_view, edited
    )
    return ReplacementPidImpact(track=track_impact, album=album_impact)


def retag_pid_impact(
    current: TrackTags,
    result: TrackTags,
    track_expr: str | None = None,
    album_expr: str | None = None,
) -> ReplacementPidImpact:
    """Would a file tagged `current` that ends up tagged exactly `result` (a field `result`
    lacks counts as removed) get a new Navidrome track PID, and album PID? The Library edit
    engine's check: unlike `pid_impact`, it sees a cleared field."""
    return _pid_verdict(current, _changed_pid_fields(current, result), track_expr, album_expr)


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
    return _pid_verdict(
        current, _edited_pid_fields(current, proposed), track_expr, album_expr
    ).track


def replacement_pid_impact(
    target: Path,
    source: Path,
    proposed: TrackTags,
    track_expr: str | None = None,
    album_expr: str | None = None,
    clear: Collection[str] = (),
) -> ReplacementPidImpact:
    """Would retagging `source` with `proposed` and moving it over the library file at `target`
    change that track's Navidrome PID, and its album's?

    Unlike `pid_impact`, a field `proposed` leaves as None isn't untouched: it ends up with
    whatever `source` holds, or absent, since `target`'s own tags don't survive the move.
    `clear`: as `write_tags`'s, the fields `proposed` leaves None that end up absent instead.
    `remove_leftover_tags` keeps every field read here, so Accept clearing `source` first
    doesn't change the verdict. A `source` whose tags can't be read counts as untagged
    (writing to it will fail anyway).
    Raises UnsupportedTagFormatError if `target`'s tags can't be read.
    """
    current = read_tags(target)
    try:
        source_tags = read_tags(source)
    except UnsupportedTagFormatError:
        source_tags = TrackTags()
    result = tags_after_write(source_tags, proposed, clear=clear)
    return _pid_verdict(current, _changed_pid_fields(current, result), track_expr, album_expr)
