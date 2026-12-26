import mutagen
import pytest
from mutagen.id3 import ID3, SYLT, TDRC, TPOS, TXXX, Encoding
from mutagen.mp4 import MP4, MP4FreeForm

from bears.core.tags import (
    TrackTags,
    UnsupportedTagFormatError,
    copy_kept_tags,
    pid_impact,
    read_tags,
    replacement_pid_impact,
    write_tags,
)

SUPPORTED = ["flac", "mp3", "m4a", "ogg"]


@pytest.mark.parametrize("ext", SUPPORTED)
def test_fresh_file_reads_as_empty_tags(audio_file, ext):
    assert read_tags(audio_file(ext)) == TrackTags()


@pytest.mark.parametrize("ext", SUPPORTED)
def test_written_tags_read_back_including_musicbrainz_ids(audio_file, ext):
    path = audio_file(ext)
    tags = TrackTags(
        title="Wave of Mutilation",
        artist="Pixies",
        album="Doolittle",
        album_artist="Pixies",
        track=3,
        disc=1,
        year=1989,
        musicbrainz_trackid="9a2a7e8c-0000-4000-8000-000000000001",
        musicbrainz_releasetrackid="9a2a7e8c-0000-4000-8000-000000000003",
        musicbrainz_albumid="9a2a7e8c-0000-4000-8000-000000000002",
    )

    write_tags(path, tags)

    assert read_tags(path) == tags


FEATURED = TrackTags(
    title="This Is What You Came For",
    artist="Calvin Harris feat. Rihanna",
    album="Motion",
    album_artist="Calvin Harris",
    artists=("Calvin Harris", "Rihanna"),
    album_artists=("Calvin Harris",),
)


def _raw_values(path, name: str) -> list[str]:
    """A tag's values under the names Navidrome reads (docs/navidrome-tags.md), via raw mutagen
    so the test doesn't trust Bears' own key mapping."""
    audio = mutagen.File(path)
    if audio.tags is None:
        return []
    if isinstance(audio.tags, ID3):
        frame = audio.tags.get(f"TXXX:{name}")
        return list(frame.text) if frame else []
    if isinstance(audio, MP4):
        return [bytes(v).decode() for v in audio.tags.get(f"----:com.apple.iTunes:{name}", [])]
    return list(audio.tags.get(name, []))


@pytest.mark.parametrize("ext", SUPPORTED)
def test_separate_artists_are_written_as_multi_valued_tags_and_read_back(audio_file, ext):
    path = audio_file(ext)

    write_tags(path, FEATURED)

    assert _raw_values(path, "ARTISTS") == ["Calvin Harris", "Rihanna"]
    assert _raw_values(path, "ALBUMARTISTS") == ["Calvin Harris"]
    assert read_tags(path) == FEATURED


@pytest.mark.parametrize("ext", SUPPORTED)
def test_an_empty_list_writes_no_artists_tag_and_removes_one_already_there(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, FEATURED)

    write_tags(
        path, TrackTags(artist="Daft Punk & Pharrell Williams", artists=(), album_artists=())
    )

    assert _raw_values(path, "ARTISTS") == []
    assert _raw_values(path, "ALBUMARTISTS") == []
    assert read_tags(path).artists is None


@pytest.mark.parametrize("ext", SUPPORTED)
def test_lists_left_unset_leave_the_files_lists_alone(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, FEATURED)

    write_tags(path, TrackTags(title="Retitled"))

    assert read_tags(path).artists == ("Calvin Harris", "Rihanna")


def test_lists_come_from_a_mapping_without_blank_names():
    tags = TrackTags.from_mapping(
        {"artists": [" Calvin Harris ", "", "Rihanna"], "album_artists": []}
    )

    assert tags.artists == ("Calvin Harris", "Rihanna")
    assert tags.album_artists == ()
    assert tags.as_dict() == {"artists": ["Calvin Harris", "Rihanna"], "album_artists": []}


@pytest.mark.parametrize("ext", ["wav", "aiff"])
def test_wave_and_aiff_writes_fail_loudly_instead_of_silently_doing_nothing(audio_file, ext):
    path = audio_file(ext)
    before = path.read_bytes()

    with pytest.raises(UnsupportedTagFormatError):
        write_tags(path, TrackTags(title="Wave of Mutilation"))

    assert path.read_bytes() == before


@pytest.mark.parametrize("ext", ["wav", "aiff"])
def test_wave_and_aiff_reads_fail_loudly(audio_file, ext):
    with pytest.raises(UnsupportedTagFormatError):
        read_tags(audio_file(ext))


def test_non_audio_file_is_an_unsupported_format(tmp_path):
    path = tmp_path / "notes.mp3"
    path.write_bytes(b"not audio at all")

    with pytest.raises(UnsupportedTagFormatError):
        read_tags(path)


# What Accept writes from a MusicBrainz/AcoustID Candidate: the recording id (Picard's
# "MusicBrainz Track Id"), which Navidrome reads as musicbrainz_recordingid, in no PID expression.
RECORDING_TAGGED = TrackTags(
    title="Wave of Mutilation",
    artist="Pixies",
    album="Doolittle",
    album_artist="Pixies",
    track=3,
    disc=1,
    musicbrainz_trackid="9a2a7e8c-0000-4000-8000-000000000001",
)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_pid_flags_a_title_change_on_a_file_with_only_a_recording_id(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, RECORDING_TAGGED)

    impact = pid_impact(
        path, RECORDING_TAGGED.merged_with(TrackTags(title="Wave of Mutilation (UK Surf)"))
    )

    assert impact.changes


@pytest.mark.parametrize("ext", SUPPORTED)
def test_pid_ignores_a_recording_id_change(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, RECORDING_TAGGED)

    impact = pid_impact(
        path,
        RECORDING_TAGGED.merged_with(
            TrackTags(musicbrainz_trackid="ffffffff-0000-4000-8000-00000000000f")
        ),
    )

    assert not impact.changes


RELEASE_TRACK_ID = "9a2a7e8c-0000-4000-8000-000000000003"


def _write_release_track_id_like_picard(path, value):
    """The tag names Picard writes and Navidrome 0.65 maps to its musicbrainz_trackid, written
    with raw mutagen so the test doesn't trust Bears' own key registration."""
    audio = mutagen.File(path)
    if path.suffix == ".mp3":
        audio.tags.add(TXXX(encoding=3, desc="MusicBrainz Release Track Id", text=[value]))
    elif path.suffix == ".m4a":
        key = "----:com.apple.iTunes:MusicBrainz Release Track Id"
        audio.tags[key] = [MP4FreeForm(value.encode())]
    else:
        audio.tags["musicbrainz_releasetrackid"] = [value]
    audio.save()


@pytest.mark.parametrize("ext", SUPPORTED)
def test_pid_allows_a_title_only_change_on_a_file_with_a_release_track_id(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, RECORDING_TAGGED)
    _write_release_track_id_like_picard(path, RELEASE_TRACK_ID)

    impact = pid_impact(
        path, RECORDING_TAGGED.merged_with(TrackTags(title="Wave of Mutilation (UK Surf)"))
    )

    assert not impact.changes


@pytest.mark.parametrize("ext", SUPPORTED)
def test_pid_flags_a_changed_release_track_id(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, RECORDING_TAGGED)
    _write_release_track_id_like_picard(path, RELEASE_TRACK_ID)

    impact = pid_impact(
        path, TrackTags(musicbrainz_releasetrackid="ffffffff-0000-4000-8000-00000000000f")
    )

    assert impact.changes


UNTAGGED_BY_MB = TrackTags(
    title="Wave of Mutilation", album="Doolittle", album_artist="Pixies", track=3, disc=1
)


def test_pid_flags_a_title_change_when_there_is_no_musicbrainz_track_id(audio_file):
    path = audio_file("flac")
    write_tags(path, UNTAGGED_BY_MB)

    impact = pid_impact(path, UNTAGGED_BY_MB.merged_with(TrackTags(title="Wave")))

    assert impact.changes


def test_pid_flags_an_album_change_when_there_is_no_musicbrainz_track_id(audio_file):
    path = audio_file("mp3")
    write_tags(path, UNTAGGED_BY_MB)

    impact = pid_impact(path, UNTAGGED_BY_MB.merged_with(TrackTags(album="Surfer Rosa")))

    assert impact.changes


def test_pid_ignores_fields_that_are_unchanged_or_left_unset(audio_file):
    path = audio_file("m4a")
    write_tags(path, UNTAGGED_BY_MB)

    impact = pid_impact(path, TrackTags(title="Wave of Mutilation", track=3, artist="Pixies"))

    assert not impact.changes


def test_pid_sees_no_change_when_a_kept_date_is_trimmed_to_its_year(audio_file, tmp_path):
    # Accept trims a kept date to its year (issue 31): over a library file whose date is that
    # year, a PID expression that uses the date must not see a change.
    target = audio_file("mp3", tmp_path / "library.mp3")
    write_tags(target, TrackTags(title="Un désert", year=2016))
    source = audio_file("mp3", tmp_path / "incoming.mp3")
    write_tags(source, TrackTags(title="Un désert"))
    audio = mutagen.File(source)
    audio.tags.add(TDRC(encoding=3, text=["2016-07-21 12:35:21"]))
    audio.save()

    impact = replacement_pid_impact(
        target, source, TrackTags(title="Un désert"), track_expr="title,date", album_expr="date"
    )

    assert not impact.track.changes
    assert not impact.album.changes


def test_replacement_pid_sees_a_release_id_that_accept_clears(audio_file, tmp_path):
    # A Library Candidate's Accept clears the file's Release ids it leaves blank (issue 01): the
    # verdict must describe that file, not one that kept the download's album id.
    album_id = "9a2a7e8c-0000-4000-8000-000000000002"
    target = audio_file("flac", tmp_path / "library.flac")
    write_tags(target, TrackTags(title="Debaser", album="Doolittle", musicbrainz_albumid=album_id))
    source = audio_file("flac", tmp_path / "incoming.flac")
    write_tags(source, TrackTags(title="Debaser", album="Doolittle", musicbrainz_albumid=album_id))
    proposed = TrackTags(title="Debaser", album="Doolittle")

    kept = replacement_pid_impact(target, source, proposed, album_expr="musicbrainz_albumid")
    cleared = replacement_pid_impact(
        target, source, proposed, album_expr="musicbrainz_albumid", clear={"musicbrainz_albumid"}
    )

    assert not kept.album.changes
    assert cleared.album.changes


def _write_raw_isrc(path, isrc: str) -> None:
    """Under the names other taggers write (ID3 TSRC, Vorbis ISRC, MP4 freeform ISRC), via raw
    mutagen, since Bears itself never writes one."""
    audio = mutagen.File(path)
    if audio.tags is None:
        audio.add_tags()
    if isinstance(audio.tags, ID3):
        from mutagen.id3 import TSRC

        audio.tags.add(TSRC(encoding=3, text=[isrc]))
    elif isinstance(audio, MP4):
        audio.tags["----:com.apple.iTunes:ISRC"] = [MP4FreeForm(isrc.encode())]
    else:
        audio.tags["ISRC"] = [isrc]
    audio.save()


@pytest.mark.parametrize("ext", SUPPORTED)
def test_isrc_is_read_but_never_written(audio_file, ext):
    tagged = audio_file(ext)
    _write_raw_isrc(tagged, "GBAYE0601498")
    assert read_tags(tagged).isrc == "GBAYE0601498"

    untagged = audio_file(ext, dest=tagged.with_name(f"other.{ext}"))
    write_tags(untagged, TrackTags(title="Wave of Mutilation", isrc="GBAYE0601498"))
    assert read_tags(untagged) == TrackTags(title="Wave of Mutilation")


@pytest.mark.parametrize(("src_ext", "dst_ext"), [("mp3", "flac"), ("flac", "m4a"), ("m4a", "mp3")])
def test_copied_kept_tags_carry_the_isrc_across_formats(audio_file, tmp_path, src_ext, dst_ext):
    # A redownload replaces a track's audio: its ISRC stays the track's.
    src = audio_file(src_ext, tmp_path / f"old.{src_ext}")
    dst = audio_file(dst_ext, tmp_path / f"new.{dst_ext}")
    audio = mutagen.File(src, easy=True)
    audio["isrc"] = "GBDUW0000059"
    audio.save()

    copy_kept_tags(src, dst)

    assert read_tags(dst).isrc == "GBDUW0000059"


def test_copied_kept_tags_carry_synced_lyrics_between_mp3s(audio_file, tmp_path):
    src = audio_file("mp3", tmp_path / "old.mp3")
    dst = audio_file("mp3", tmp_path / "new.mp3")
    audio = mutagen.File(src)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.add(SYLT(encoding=Encoding.UTF8, lang="eng", format=2, type=1, text=[("la", 0)]))
    audio.save()

    copy_kept_tags(src, dst)

    (synced,) = mutagen.File(dst).tags.getall("SYLT")
    assert synced.text == [("la", 0)]


@pytest.mark.parametrize("ext", SUPPORTED)
def test_genres_are_written_and_read_back_as_a_list(audio_file, ext):
    path = audio_file(ext)

    write_tags(path, TrackTags(genre=("Rock", "Indie")))

    assert read_tags(path).genre == ("Rock", "Indie")


# --- Disc total and album comment (library-backlog 04) ----------------------------------------


def _write_like_picard(path, *, disc: str, comment: str, disctotal: str | None = None) -> None:
    """The disc and release comment as Picard writes them, via raw mutagen."""
    audio = mutagen.File(path)
    if audio.tags is None:
        audio.add_tags()
    if isinstance(audio.tags, ID3):
        audio.tags.add(TPOS(encoding=Encoding.UTF8, text=[disc]))
        audio.tags.add(
            TXXX(encoding=Encoding.UTF8, desc="MusicBrainz Album Comment", text=[comment])
        )
    elif isinstance(audio, MP4):
        number, _, total = disc.partition("/")
        audio.tags["disk"] = [(int(number), int(total or 0))]
        audio.tags["----:com.apple.iTunes:MusicBrainz Album Comment"] = [
            MP4FreeForm(comment.encode())
        ]
    else:
        audio.tags["DISCNUMBER"] = [disc]
        audio.tags["MUSICBRAINZ_ALBUMCOMMENT"] = [comment]
        if disctotal is not None:
            audio.tags["DISCTOTAL"] = [disctotal]
    audio.save()


@pytest.mark.parametrize("ext", SUPPORTED)
def test_the_disc_total_and_album_comment_are_read(audio_file, ext):
    path = audio_file(ext)
    _write_like_picard(path, disc="2/2", comment="Streaming release")

    tags = read_tags(path)

    assert (tags.disc, tags.disc_total, tags.album_comment) == (2, 2, "Streaming release")


@pytest.mark.parametrize("key", ["DISCTOTAL", "TOTALDISCS"])
def test_a_vorbis_disc_total_is_read_from_its_own_tag(audio_file, key):
    path = audio_file("flac")
    audio = mutagen.File(path)
    audio.tags["DISCNUMBER"] = ["1"]
    audio.tags[key] = ["3"]
    audio.save()

    assert (read_tags(path).disc, read_tags(path).disc_total) == (1, 3)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_rewriting_the_disc_keeps_the_total_and_album_comment(audio_file, ext):
    path = audio_file(ext)
    _write_like_picard(path, disc="2/2", comment="Streaming release", disctotal="2")

    write_tags(path, TrackTags(disc=1, title="Changes"))

    tags = read_tags(path)
    assert (tags.disc, tags.disc_total, tags.album_comment) == (1, 2, "Streaming release")


@pytest.mark.parametrize("ext", SUPPORTED)
def test_the_disc_total_and_album_comment_are_written_and_read_back(audio_file, ext):
    path = audio_file(ext)
    tags = TrackTags(disc=2, disc_total=3, album_comment="Exclusive Version")

    write_tags(path, tags)

    assert read_tags(path) == tags
    assert _raw_values(path, _COMMENT_NAME[ext]) == ["Exclusive Version"]


# Picard's names for it: TXXX and MP4 freeform by description, Vorbis by key.
_COMMENT_NAME = {
    "mp3": "MusicBrainz Album Comment",
    "m4a": "MusicBrainz Album Comment",
    "flac": "MUSICBRAINZ_ALBUMCOMMENT",
    "ogg": "MUSICBRAINZ_ALBUMCOMMENT",
}


@pytest.mark.parametrize("ext", SUPPORTED)
def test_an_exact_write_without_a_total_leaves_none(audio_file, ext):
    path = audio_file(ext)
    _write_like_picard(path, disc="2/2", comment="Streaming release", disctotal="2")

    write_tags(path, TrackTags(disc=2), exact=True)

    assert read_tags(path) == TrackTags(disc=2)
