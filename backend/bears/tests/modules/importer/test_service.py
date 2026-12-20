import json

import httpx
import mutagen
import pytest
from fastapi import FastAPI
from mutagen.id3 import TDRC
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router
from bears.modules.importer.schemas import AcceptRequest
from bears.modules.importer.service import PidCollisionError
from bears.tests.core.leftover_helpers import KEPT, kept_extras, leftovers, plant_download_tags
from bears.tests.modules.importer.fake_candidate_source import FakeCandidateSource

MB_TRACK_ID = "9a2a7e8c-0000-4000-8000-000000000001"  # the recording id, in no PID
# The release track id: Navidrome's musicbrainz_trackid, the track PID's priority field.
MB_RELEASE_TRACK_ID = "9a2a7e8c-0000-4000-8000-000000000003"

LIBRARY_TAGS = TrackTags(
    title="Wave of Mutilation",
    artist="Pixies",
    album="Doolittle",
    album_artist="Pixies",
    track=3,
    musicbrainz_trackid=MB_TRACK_ID,
    musicbrainz_releasetrackid=MB_RELEASE_TRACK_ID,
)


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


async def _seed_pending(
    session,
    tmp_path,
    monkeypatch,
    audio_file,
    candidate_overrides=None,
    library_tags=None,
    source_tags=None,
):
    """An Incoming track whose candidate renders (default layout template) onto a file that
    already exists in the library."""
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")

    source_path = audio_file("mp3", tmp_path / "import" / "track.mp3")
    write_tags(source_path, source_tags or TrackTags(title="Old Title"))

    target_path = tmp_path / "library" / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    audio_file("mp3", target_path)
    write_tags(
        target_path, library_tags or TrackTags(title="Old Title", album="Doolittle", track=3)
    )

    candidate = {
        "id": "c1",
        "source": "tags-only",
        "confidence": 0.1,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        **(candidate_overrides or {}),
    }
    pending = PendingImport(
        id="p1",
        source_path=str(source_path),
        status="needs_review",
        candidates_json=json.dumps([candidate]),
    )
    session.add(pending)
    await session.commit()

    return source_path, target_path


async def test_get_pending_includes_existing_tags_from_source_file(
    monkeypatch, tmp_path, session, audio_file
):
    await _seed_pending(session, tmp_path, monkeypatch, audio_file)

    result = await service.get_pending(session, "p1")

    assert result.existing_tags == {"title": "Old Title"}


async def test_accept_pending_blocks_on_pid_collision_without_force(
    monkeypatch, tmp_path, session, audio_file
):
    source_path, target_path = await _seed_pending(session, tmp_path, monkeypatch, audio_file)

    with pytest.raises(PidCollisionError):
        await service.accept_pending(session, "p1", AcceptRequest(candidate_id="c1"))

    # Nothing should have moved: the file write happens after the PID check, not before.
    assert source_path.exists()
    assert read_tags(source_path) == TrackTags(title="Old Title")
    assert read_tags(target_path).title == "Old Title"


async def test_accept_pending_proceeds_with_force(monkeypatch, tmp_path, session, audio_file):
    source_path, target_path = await _seed_pending(session, tmp_path, monkeypatch, audio_file)

    result = await service.accept_pending(
        session, "p1", AcceptRequest(candidate_id="c1", force=True)
    )

    assert result.status == "accepted"
    assert not source_path.exists()
    assert read_tags(target_path).title == "Wave of Mutilation"


async def test_search_candidates_appends_and_keeps_every_id(
    monkeypatch, tmp_path, session, audio_file, candidate_sources
):
    await _seed_pending(session, tmp_path, monkeypatch, audio_file)
    new_match = service.TrackCandidate(
        source="itunes", confidence=0.5, title="New Match", artist="New Artist"
    )
    itunes = FakeCandidateSource(search_results=[new_match])
    candidate_sources(manual_search=[itunes, FakeCandidateSource(), FakeCandidateSource(fail=True)])

    result = await service.search_candidates(session, "p1", "new match")

    assert itunes.queries == ["new match"]

    assert [c.title for c in result.candidates] == ["Wave of Mutilation", "New Match"]
    assert result.candidates[0].id == "c1"
    assert result.candidates[1].id == new_match.id

    # Stored with its id: a later request naming it finds it.
    body = AcceptRequest(candidate_id=new_match.id)
    check = await service.check_library_target(session, "p1", body)
    assert check.target_path.endswith("New Match.mp3")


async def test_accept_writes_the_candidate_tags_and_moves_into_the_library(
    monkeypatch, tmp_path, session, audio_file
):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    source_path = audio_file("flac", tmp_path / "import" / "track.flac")
    target_path = tmp_path / "library" / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.flac"

    candidate = {
        "id": "c1",
        "source": "itunes",
        "confidence": 0.8,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        "year": 1989,
        "musicbrainz_trackid": MB_TRACK_ID,
        # No cover: covers on Accept have their own tests (covers/), and this one stays offline.
        "cover_url": None,
        "fits_existing_album": False,
    }
    pending = PendingImport(
        id="p2",
        source_path=str(source_path),
        status="needs_review",
        candidates_json=json.dumps([candidate]),
    )
    session.add(pending)
    await session.commit()

    result = await service.accept_pending(session, "p2", AcceptRequest(candidate_id="c1"))

    assert result.status == "accepted"
    assert not source_path.exists()
    assert read_tags(target_path) == TrackTags(
        title="Wave of Mutilation",
        artist="Pixies",
        album="Doolittle",
        album_artist="Pixies",
        track=3,
        year=1989,
        musicbrainz_trackid=MB_TRACK_ID,
    )


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus", "m4a"])
async def test_accept_removes_leftover_tags_and_keeps_genre_lyrics_composer_and_year(
    monkeypatch, tmp_path, session, audio_file, ext
):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    source_path = audio_file(ext, tmp_path / "import" / f"track.{ext}")
    write_tags(source_path, TrackTags(title="02 Le Grand Village", year=2017))
    plant_download_tags(source_path)
    candidate = {  # no year: the file's stays
        "id": "c1",
        "source": "itunes",
        "confidence": 0.8,
        "title": "Le Grand Village",
        "artist": "Komiku",
        "album": "It's time for adventure",
        "track": 2,
        "cover_url": None,
    }
    session.add(
        PendingImport(
            id="p4",
            source_path=str(source_path),
            status="needs_review",
            candidates_json=json.dumps([candidate]),
        )
    )
    await session.commit()

    result = await service.accept_pending(session, "p4", AcceptRequest(candidate_id="c1"))

    target = tmp_path / "library" / result.library_path
    assert leftovers(target) == []
    assert kept_extras(target) == KEPT
    assert read_tags(target).year == 2017
    assert read_tags(target).title == "Le Grand Village"


_FEATURED = {
    "id": "c1",
    "source": "acoustid+musicbrainz",
    "confidence": 0.9,
    "title": "We Found Love",
    "artist": "Rihanna feat. Calvin Harris",
    "artists": ["Rihanna", "Calvin Harris"],
    "album": "Talk That Talk",
    "album_artist": "Rihanna",
    "album_artists": ["Rihanna"],
    "cover_url": None,
}
# A Candidate stored before it had lists: Accept treats it as having none.
_STORED_WITHOUT_LISTS = {
    k: v for k, v in _FEATURED.items() if k not in ("artists", "album_artists")
}


@pytest.mark.parametrize(
    ("candidate", "override", "expected"),
    [
        (_FEATURED, None, (("Rihanna", "Calvin Harris"), ("Rihanna",))),
        # Edit manually with both fields cleared sends empty lists: none are written.
        (_FEATURED, {"artists": [], "album_artists": []}, (None, None)),
        (_STORED_WITHOUT_LISTS, None, (None, None)),
    ],
)
async def test_accept_writes_the_separate_artists_and_never_keeps_the_downloads(
    monkeypatch, tmp_path, session, audio_file, candidate, override, expected
):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    source_path = audio_file("mp3", tmp_path / "import" / "track.mp3")
    # The download brought a list of its own, in the spelling Bears writes.
    write_tags(source_path, TrackTags(artists=("Someone Else",), album_artists=("Someone Else",)))
    session.add(
        PendingImport(
            id="p5",
            source_path=str(source_path),
            status="needs_review",
            candidates_json=json.dumps([candidate]),
        )
    )
    await session.commit()

    body = AcceptRequest(candidate_id="c1", tags_override=override)
    result = await service.accept_pending(session, "p5", body)

    tags = read_tags(tmp_path / "library" / result.library_path)
    assert (tags.artists, tags.album_artists) == expected
    assert tags.artist == "Rihanna feat. Calvin Harris"


def _release_track_id_as_picard_reads_it(path) -> str | None:
    """Raw mutagen, under the tag names Picard writes, so the test doesn't trust Bears' own key
    registration."""
    audio = mutagen.File(path)
    if path.suffix == ".mp3":
        frames = audio.tags.getall("TXXX:MusicBrainz Release Track Id")
        return str(frames[0].text[0]) if frames else None
    if path.suffix == ".m4a":
        values = audio.tags.get("----:com.apple.iTunes:MusicBrainz Release Track Id")
        return bytes(values[0]).decode() if values else None
    values = audio.tags.get("musicbrainz_releasetrackid")
    return values[0] if values else None


@pytest.mark.parametrize("ext", ["flac", "mp3", "m4a", "ogg"])
async def test_accept_writes_the_release_track_id_and_disc_of_the_candidates_release(
    monkeypatch, tmp_path, session, audio_file, ext
):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    source_path = audio_file(ext, tmp_path / "import" / f"track.{ext}")
    candidate = {
        "id": "c1",
        "source": "acoustid+musicbrainz",
        "confidence": 0.9,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
        "disc": 1,
        "year": 1989,
        "musicbrainz_trackid": MB_TRACK_ID,
        "musicbrainz_releasetrackid": MB_RELEASE_TRACK_ID,
        "release_type": "Compilation",  # display only: never written
        "cover_url": None,
    }
    session.add(
        PendingImport(
            id="p3",
            source_path=str(source_path),
            status="needs_review",
            candidates_json=json.dumps([candidate]),
        )
    )
    await session.commit()

    result = await service.accept_pending(session, "p3", AcceptRequest(candidate_id="c1"))

    target = tmp_path / "library" / result.library_path
    assert _release_track_id_as_picard_reads_it(target) == MB_RELEASE_TRACK_ID
    assert read_tags(target).disc == 1


async def test_reimport_with_a_changed_release_track_id_is_a_pid_collision(
    monkeypatch, tmp_path, session, audio_file
):
    source_path, target_path = await _seed_pending(
        session,
        tmp_path,
        monkeypatch,
        audio_file,
        candidate_overrides={"musicbrainz_releasetrackid": "ffffffff-0000-4000-8000-00000000000f"},
        library_tags=LIBRARY_TAGS,
    )

    with pytest.raises(PidCollisionError):
        await service.accept_pending(session, "p1", AcceptRequest(candidate_id="c1"))

    assert source_path.exists()
    assert read_tags(target_path) == LIBRARY_TAGS


async def _retitle_check(session, monkeypatch, target_path):
    """The library-target check for a re-import that lands on `target_path` (pinned: the path
    is rendered from the final tags) with only a corrected title."""
    monkeypatch.setattr(
        service, "render_library_path", lambda library_dir, template, tags: target_path
    )
    body = AcceptRequest(candidate_id="c1", tags_override={"title": "Wave of Mutilation (UK Surf)"})
    return body, await service.check_library_target(session, "p1", body)


async def test_reimport_changing_only_the_title_of_a_release_track_id_tagged_track_is_allowed(
    monkeypatch, tmp_path, session, audio_file
):
    # The Incoming file carries the same release track id as the library track it replaces
    # (e.g. both tagged by Picard against the same release).
    source_path, target_path = await _seed_pending(
        session,
        tmp_path,
        monkeypatch,
        audio_file,
        candidate_overrides={"musicbrainz_trackid": MB_TRACK_ID},
        library_tags=LIBRARY_TAGS,
        source_tags=TrackTags(title="Old Title", musicbrainz_releasetrackid=MB_RELEASE_TRACK_ID),
    )

    body, target = await _retitle_check(session, monkeypatch, target_path)
    assert target.exists is True
    assert target.pid_changes is False

    # A library track is still being replaced, so Accept asks for confirmation first.
    with pytest.raises(PidCollisionError):
        await service.accept_pending(session, "p1", body)

    result = await service.accept_pending(session, "p1", body.model_copy(update={"force": True}))

    assert result.status == "accepted"
    assert not source_path.exists()
    assert read_tags(target_path).title == "Wave of Mutilation (UK Surf)"
    assert read_tags(target_path).musicbrainz_releasetrackid == MB_RELEASE_TRACK_ID


async def test_reimport_of_a_file_without_the_library_tracks_release_track_id_changes_the_pid(
    monkeypatch, tmp_path, session, audio_file
):
    # Accept writes the final tags onto the Incoming file and moves it over the library file,
    # so the library track's release track id doesn't survive: Navidrome falls back to
    # albumid,discnumber,tracknumber,title, and the title changes.
    _, target_path = await _seed_pending(
        session,
        tmp_path,
        monkeypatch,
        audio_file,
        candidate_overrides={"musicbrainz_trackid": MB_TRACK_ID},
        library_tags=LIBRARY_TAGS,
    )

    _, target = await _retitle_check(session, monkeypatch, target_path)

    assert target.pid_changes is True


async def test_reimport_of_a_file_with_a_different_release_track_id_changes_the_pid(
    monkeypatch, tmp_path, session, audio_file
):
    _, target_path = await _seed_pending(
        session,
        tmp_path,
        monkeypatch,
        audio_file,
        candidate_overrides={"musicbrainz_trackid": MB_TRACK_ID},
        library_tags=LIBRARY_TAGS,
        source_tags=TrackTags(
            title="Old Title", musicbrainz_releasetrackid="ffffffff-0000-4000-8000-00000000000f"
        ),
    )

    _, target = await _retitle_check(session, monkeypatch, target_path)

    assert target.pid_changes is True


async def test_accepting_a_wave_file_fails_explicitly_and_leaves_it_in_the_import_folder(
    monkeypatch, tmp_path, session, audio_file
):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    source_path = audio_file("wav", tmp_path / "import" / "track.wav")
    session.add(
        PendingImport(
            id="w1",
            source_path=str(source_path),
            status="needs_review",
            candidates_json=json.dumps(
                [{"id": "c1", "source": "itunes", "confidence": 0.8, "title": "Wave"}]
            ),
        )
    )
    await session.commit()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = lambda: session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/importer/pending/w1/accept", json={"candidate_id": "c1"})

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "can't write tags" in detail
    assert str(source_path) not in detail  # the tag library's error text stays in the log
    assert source_path.exists()
    assert not (tmp_path / "library").exists()


# The date tag Bears writes a year to, under each container's raw key (issue 31).
_RAW_DATE_KEYS = {"mp3": "TDRC", "flac": "date", "m4a": "©day"}


def _plant_date(path, value: str) -> None:
    audio = mutagen.File(path)
    if path.suffix == ".mp3":
        audio.tags.add(TDRC(encoding=3, text=[value]))
    else:
        audio.tags[_RAW_DATE_KEYS[path.suffix[1:]]] = [value]
    audio.save()


def _raw_dates(path) -> list[str]:
    audio = mutagen.File(path)
    if path.suffix == ".mp3":
        return [str(t) for f in audio.tags.getall("TDRC") for t in f.text]
    return [str(v) for v in audio.tags.get(_RAW_DATE_KEYS[path.suffix[1:]], [])]


async def _accept_with_date(session, tmp_path, monkeypatch, audio_file, ext, date, **accept):
    """Accept an Incoming file whose own date tag is `date` (None: no date) with a Candidate
    without a year (unless `candidate` adds one). Returns the raw date values the accepted file
    ends up with."""
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    source_path = audio_file(ext, tmp_path / "import" / f"track.{ext}")
    write_tags(source_path, TrackTags(title="08 Un desert"))
    if date is not None:
        _plant_date(source_path, date)
    candidate = {
        "id": "c1",
        "source": "itunes",
        "confidence": 0.8,
        "title": "Un désert",
        "artist": "Komiku",
        "album": "It's time for adventure",
        "track": 8,
        "cover_url": None,
        **accept.pop("candidate", {}),
    }
    session.add(
        PendingImport(
            id="p31",
            source_path=str(source_path),
            status="needs_review",
            candidates_json=json.dumps([candidate]),
        )
    )
    await session.commit()

    result = await service.accept_pending(
        session, "p31", AcceptRequest(candidate_id="c1", **accept)
    )
    return _raw_dates(tmp_path / "library" / result.library_path)


@pytest.mark.parametrize(
    ("ext", "date"),
    [
        ("mp3", "2016-07-21 12:35:21"),
        ("flac", "2016-07-21"),
        ("m4a", "2016-07-21T07:00:00Z"),
        ("mp3", "2016-07"),
    ],
)
async def test_a_kept_date_keeps_only_its_year(
    monkeypatch, tmp_path, session, audio_file, ext, date
):
    dates = await _accept_with_date(session, tmp_path, monkeypatch, audio_file, ext, date)

    assert dates == ["2016"]


async def test_a_manual_edit_that_empties_year_keeps_only_the_files_year(
    monkeypatch, tmp_path, session, audio_file
):
    dates = await _accept_with_date(
        session,
        tmp_path,
        monkeypatch,
        audio_file,
        "mp3",
        "2016-07-21 12:35:21",
        candidate={"year": 2017},
        tags_override={"year": None},
    )

    assert dates == ["2016"]


@pytest.mark.parametrize(
    ("ext", "date"),
    [
        *((ext, date) for ext in ("mp3", "flac", "m4a") for date in ("2016", None)),
        # ID3 can't hold a date without a year: mutagen drops it.
        *((ext, "sometime in summer") for ext in ("flac", "m4a")),
    ],
)
async def test_a_kept_date_without_more_than_a_readable_year_is_left_as_is(
    monkeypatch, tmp_path, session, audio_file, ext, date
):
    dates = await _accept_with_date(session, tmp_path, monkeypatch, audio_file, ext, date)

    assert dates == ([date] if date is not None else [])


async def test_a_candidates_year_is_still_written(monkeypatch, tmp_path, session, audio_file):
    dates = await _accept_with_date(
        session,
        tmp_path,
        monkeypatch,
        audio_file,
        "mp3",
        "2016-07-21 12:35:21",
        candidate={"year": 2017},
    )

    assert dates == ["2017"]
