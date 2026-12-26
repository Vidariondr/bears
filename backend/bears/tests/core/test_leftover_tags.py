"""`remove_leftover_tags`: an Incoming track keeps only what Bears writes, genre, lyrics, composer,
ReplayGain and its pictures; every other tag it arrived with is a Leftover tag (GLOSSARY.md).

Tags are planted and checked with raw mutagen, under the names other taggers and download sites
use, so the tests don't trust Bears' own key mappings."""

from dataclasses import replace
from pathlib import Path

import mutagen
import pytest
from mutagen.apev2 import APEv2
from mutagen.id3 import ID3
from mutagen.mp4 import MP4

from bears.core.tags import TrackTags, read_tags, remove_leftover_tags, write_tags
from bears.tests.core.leftover_helpers import (
    KEPT,
    URL_COMMENT,
    kept_extras,
    leftovers,
    plant_download_tags,
)
from bears.tests.core.picture_helpers import add_back_cover, back_covers
from bears.tests.core.replaygain_helpers import plant, replaygain_tags

FORMATS = ["mp3", "flac", "ogg", "opus", "m4a"]

BEARS_TAGS = TrackTags(
    title="Le Grand Village",
    artist="Komiku",
    album="It's time for adventure",
    album_artist="Komiku",
    track=2,
    disc=1,
    disc_total=2,
    album_comment="Streaming release",
    year=2017,
    musicbrainz_trackid="9a2a7e8c-0000-4000-8000-000000000001",
    musicbrainz_releasetrackid="9a2a7e8c-0000-4000-8000-000000000003",
    musicbrainz_albumid="9a2a7e8c-0000-4000-8000-000000000002",
    artists=("Komiku",),
    album_artists=("Komiku",),
)
# What reads back once the Leftover tags are gone: Bears' own tags and the kept genre.
AFTER_REMOVAL = replace(BEARS_TAGS, genre=(KEPT["genre"],))


@pytest.fixture
def download(audio_file):
    def _make(ext: str) -> Path:
        path = audio_file(ext)
        write_tags(path, BEARS_TAGS)
        plant_download_tags(path)
        return path

    return _make


@pytest.mark.parametrize("ext", FORMATS)
def test_comments_urls_encoder_bpm_and_stray_artists_are_removed(download, ext):
    path = download(ext)

    remove_leftover_tags(path)

    assert leftovers(path) == []
    assert read_tags(path) == AFTER_REMOVAL  # something is still there to compare against


@pytest.mark.parametrize("ext", FORMATS)
@pytest.mark.parametrize("written", [(), ("Calvin Harris", "Rihanna")])
def test_a_downloads_separate_artists_never_outlive_accepts_write(audio_file, ext, written):
    # A stray ARTISTS in Bears' own spelling is a tag Bears writes, so the removal keeps it; what
    # Accept writes next (a Candidate always carries its lists) replaces or removes it.
    path = audio_file(ext)
    write_tags(path, TrackTags(artist="Someone", artists=("Someone Else",), album_artists=("X",)))

    remove_leftover_tags(path)
    write_tags(
        path, TrackTags(artist="Calvin Harris feat. Rihanna", artists=written, album_artists=())
    )

    after = read_tags(path)
    assert (after.artists, after.album_artists) == ((written or None), None)


@pytest.mark.parametrize("ext", FORMATS)
def test_bears_tags_genre_lyrics_and_composer_survive(download, ext):
    path = download(ext)

    remove_leftover_tags(path)

    assert read_tags(path) == AFTER_REMOVAL
    assert kept_extras(path) == KEPT


def test_synced_lyrics_survive_on_mp3(download):
    path = download("mp3")

    remove_leftover_tags(path)

    assert mutagen.File(path).tags.getall("SYLT")


@pytest.mark.parametrize("ext", FORMATS)
def test_replaygain_survives(audio_file, ext):
    path = audio_file(ext)
    gains = {"replaygain_track_gain": "-3.00 dB", "replaygain_album_peak": "0.900000"}
    if ext == "opus":
        gains["r128_track_gain"] = "-512"
    plant(path, gains)

    remove_leftover_tags(path)

    assert replaygain_tags(path) == {name.upper(): value for name, value in gains.items()}


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_pictures_are_not_touched(download, ext):
    path = download(ext)
    add_back_cover(path, b"\x89PNG\r\n\x1a\nback")

    remove_leftover_tags(path)

    assert back_covers(path) == [b"\x89PNG\r\n\x1a\nback"]


def test_mp4_cover_is_not_touched(download):
    path = download("m4a")
    audio = MP4(path)
    audio.tags["covr"] = [b"\xff\xd8\xffcover"]
    audio.save()

    remove_leftover_tags(path)

    assert bytes(MP4(path).tags["covr"][0]) == b"\xff\xd8\xffcover"


def test_an_mp3s_apev2_comment_is_removed_but_its_replaygain_kept(download):
    path = download("mp3")
    ape = APEv2()
    ape["Comment"] = URL_COMMENT
    ape["Title"] = "Some Other Title"
    ape["REPLAYGAIN_TRACK_GAIN"] = "-3.00 dB"
    ape.save(path)

    remove_leftover_tags(path)

    assert dict(APEv2(path)) == {"REPLAYGAIN_TRACK_GAIN": APEv2(path)["REPLAYGAIN_TRACK_GAIN"]}
    assert str(APEv2(path)["REPLAYGAIN_TRACK_GAIN"]) == "-3.00 dB"


def test_an_mp3s_apev2_tag_with_only_leftovers_is_removed(download):
    path = download("mp3")
    ape = APEv2()
    ape["Comment"] = URL_COMMENT
    ape.save(path)

    remove_leftover_tags(path)

    with pytest.raises(mutagen.apev2.APENoHeaderError):
        APEv2(path)


def test_an_mp3s_id3v1_tag_is_removed(download):
    path = download("mp3")
    mutagen.File(path).save(v1=2)  # write an ID3v1 copy, as old rippers do
    assert path.read_bytes()[-128:].startswith(b"TAG")

    remove_leftover_tags(path)

    assert not path.read_bytes()[-128:].startswith(b"TAG")
    assert read_tags(path) == AFTER_REMOVAL


def test_a_flacs_id3_tag_is_removed(download):
    path = download("flac")
    ID3().save(path)  # some rippers prepend an ID3v2 tag to a FLAC
    assert path.read_bytes().startswith(b"ID3")

    remove_leftover_tags(path)

    assert path.read_bytes().startswith(b"fLaC")
    assert read_tags(path) == AFTER_REMOVAL


def test_an_untagged_file_is_left_untagged(audio_file):
    path = audio_file("mp3")

    remove_leftover_tags(path)

    assert read_tags(path) == TrackTags()
