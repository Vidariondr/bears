import pytest

from bears.core.tags import TrackTags, UnsupportedTagFormatError, pid_impact, read_tags, write_tags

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
        musicbrainz_albumid="9a2a7e8c-0000-4000-8000-000000000002",
    )

    write_tags(path, tags)

    assert read_tags(path) == tags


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


LIBRARY_TRACK = TrackTags(
    title="Wave of Mutilation",
    artist="Pixies",
    album="Doolittle",
    album_artist="Pixies",
    track=3,
    disc=1,
    musicbrainz_trackid="9a2a7e8c-0000-4000-8000-000000000001",
)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_pid_flags_a_changed_musicbrainz_track_id(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, LIBRARY_TRACK)

    impact = pid_impact(
        path,
        LIBRARY_TRACK.merged_with(
            TrackTags(musicbrainz_trackid="ffffffff-0000-4000-8000-00000000000f")
        ),
    )

    assert impact.changes


@pytest.mark.parametrize("ext", SUPPORTED)
def test_pid_allows_a_title_only_change_on_a_musicbrainz_tagged_file(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, LIBRARY_TRACK)

    impact = pid_impact(
        path, LIBRARY_TRACK.merged_with(TrackTags(title="Wave of Mutilation (UK Surf)"))
    )

    assert not impact.changes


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
