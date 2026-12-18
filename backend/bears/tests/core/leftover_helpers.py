"""Planting and finding Leftover tags (GLOSSARY.md) with raw mutagen, under the names download
sites and other taggers use, so tests don't trust Bears' own key mappings."""

from pathlib import Path

import mutagen
from mutagen.id3 import (
    COMM,
    ID3,
    SYLT,
    TBPM,
    TCMP,
    TCOM,
    TCON,
    TCOP,
    TDOR,
    TKEY,
    TPUB,
    TSRC,
    TSSE,
    TXXX,
    USLT,
    WOAR,
    WXXX,
    Encoding,
)
from mutagen.mp4 import MP4, MP4FreeForm

FREEFORM = "----:com.apple.iTunes:"
URL_COMMENT = "URL: http://freemusicarchive.org/music/Komiku/Its_time_for_a"
KEPT = {"genre": "Folk", "composer": "Erik Satie", "lyrics": "la la la"}


def plant_download_tags(path: Path) -> None:
    """What a download site and other taggers leave behind, plus genre/lyrics/composer."""
    audio = mutagen.File(path)
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    if isinstance(tags, ID3):
        tags.add(COMM(encoding=Encoding.UTF8, lang="eng", desc="", text=[URL_COMMENT]))
        tags.add(WXXX(encoding=Encoding.UTF8, desc="", url="http://freemusicarchive.org/"))
        tags.add(WOAR(url="http://komiku.example/"))
        tags.add(TSSE(encoding=Encoding.UTF8, text=["Logic Pro 9.1.3"]))
        tags.add(TBPM(encoding=Encoding.UTF8, text=["120"]))
        tags.add(TKEY(encoding=Encoding.UTF8, text=["Am"]))
        tags.add(TCOP(encoding=Encoding.UTF8, text=["CC BY-NC-SA 3.0"]))
        tags.add(TSRC(encoding=Encoding.UTF8, text=["USABC1234567"]))
        tags.add(TPUB(encoding=Encoding.UTF8, text=["Free Music Label"]))
        tags.add(TDOR(encoding=Encoding.UTF8, text=["2016"]))
        tags.add(TCMP(encoding=Encoding.UTF8, text=["1"]))
        tags.add(TXXX(encoding=Encoding.UTF8, desc="MusicBrainz Artist Id", text=["x"]))
        tags.add(TXXX(encoding=Encoding.UTF8, desc="ARTISTS", text=["Someone Else"]))
        tags.add(COMM(encoding=Encoding.UTF8, lang="eng", desc="iTunNORM", text=[" 0000"]))
        tags.add(TCON(encoding=Encoding.UTF8, text=[KEPT["genre"]]))
        tags.add(TCOM(encoding=Encoding.UTF8, text=[KEPT["composer"]]))
        tags.add(USLT(encoding=Encoding.UTF8, lang="eng", desc="", text=KEPT["lyrics"]))
        tags.add(SYLT(encoding=Encoding.UTF8, lang="eng", format=2, type=1, text=[("la", 0)]))
    elif isinstance(audio, MP4):
        tags["©cmt"] = [URL_COMMENT]
        tags["©too"] = ["Lavf58"]
        tags["tmpo"] = [120]
        tags["cprt"] = ["CC BY-NC-SA 3.0"]
        tags["cpil"] = True
        tags[FREEFORM + "ISRC"] = [MP4FreeForm(b"USABC1234567")]
        tags[FREEFORM + "LABEL"] = [MP4FreeForm(b"Free Music Label")]
        tags[FREEFORM + "MusicBrainz Artist Id"] = [MP4FreeForm(b"x")]
        tags[FREEFORM + "ARTISTS"] = [MP4FreeForm(b"Someone Else")]
        tags[FREEFORM + "iTunNORM"] = [MP4FreeForm(b" 0000")]
        tags["©gen"] = [KEPT["genre"]]
        tags["©wrt"] = [KEPT["composer"]]
        tags["©lyr"] = [KEPT["lyrics"]]
    else:  # Vorbis comments: FLAC, Ogg Vorbis, Opus
        tags["COMMENT"] = [URL_COMMENT]
        tags["DESCRIPTION"] = ["Downloaded from freemusicarchive.org"]
        tags["WWWAUDIOFILE"] = ["http://freemusicarchive.org/"]
        tags["ENCODER"] = ["Lavf58"]
        tags["BPM"] = ["120"]
        tags["INITIALKEY"] = ["Am"]
        tags["COPYRIGHT"] = ["CC BY-NC-SA 3.0"]
        tags["ISRC"] = ["USABC1234567"]
        tags["LABEL"] = ["Free Music Label"]
        tags["ORIGINALDATE"] = ["2016"]
        tags["COMPILATION"] = ["1"]
        tags["DISCTOTAL"] = ["2"]
        tags["MUSICBRAINZ_ARTISTID"] = ["x"]
        tags["ARTISTS"] = ["Someone Else"]
        tags["TRACKTOTAL"] = ["12"]
        tags["GENRE"] = [KEPT["genre"]]
        tags["COMPOSER"] = [KEPT["composer"]]
        tags["LYRICS"] = [KEPT["lyrics"]]
    audio.save()


def raw_tags(path: Path) -> dict[str, str]:
    """Every tag in the file by a format-neutral, lower-cased name (pictures left out)."""
    audio = mutagen.File(path)
    found: dict[str, str] = {}
    if isinstance(audio.tags, ID3):
        for key, frame in audio.tags.items():
            if frame.FrameID != "APIC":
                found[key.lower()] = str(getattr(frame, "text", getattr(frame, "url", "")))
    elif isinstance(audio, MP4):
        for key, values in (audio.tags or {}).items():
            if key != "covr":
                found[key.lower()] = str(values[0] if isinstance(values, list) else values)
    else:
        for key, value in audio.tags or []:
            if key.lower() != "metadata_block_picture":
                found[key.lower()] = value
    return found


def kept_extras(path: Path) -> dict[str, str]:
    audio = mutagen.File(path)
    if isinstance(audio.tags, ID3):
        return {
            "genre": str(audio.tags["TCON"].text[0]),
            "composer": str(audio.tags["TCOM"].text[0]),
            "lyrics": audio.tags.getall("USLT")[0].text,
        }
    if isinstance(audio, MP4):
        names = {"genre": "©gen", "composer": "©wrt", "lyrics": "©lyr"}
        return {field: audio.tags[name][0] for field, name in names.items()}
    return {field: audio.tags[field][0] for field in KEPT}


def leftovers(path: Path) -> list[str]:
    """The tags `plant_download_tags` leaves that should be gone, by raw name."""
    found = raw_tags(path)
    gone_names = {
        *("comm", "©cmt", "comment", "description"),
        *("wxxx", "woar", "wwwaudiofile"),
        *("tsse", "©too", "encoder", "tbpm", "tmpo", "bpm", "tracktotal"),
        *("tkey", "initialkey", "tcop", "cprt", "copyright", "tsrc", "isrc", "tpub", "label"),
        *("tdor", "originaldate", "tcmp", "cpil", "compilation", "disctotal"),
    }
    return [
        key
        for key, value in found.items()
        if key.split(":")[0] in gone_names  # "comm::eng" -> "comm"
        or key.removeprefix(FREEFORM.lower()) in gone_names
        or "itunnorm" in key
        or "artist id" in key
        or key == "musicbrainz_artistid"
        or "freemusicarchive" in value
        or "Someone Else" in value  # the stray ARTISTS
    ]
