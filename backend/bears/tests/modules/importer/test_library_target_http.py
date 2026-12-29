"""The "already in library" check before Accept, driven through the importer's HTTP endpoints
(seam 1): for an Incoming track plus the selected Candidate (or manual-edit overrides), where in
the library it would land, whether a file already exists there, and the Navidrome PID verdict."""

import json

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.library_edits import set_aside
from bears.core.models import Base, Setting
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.tests.modules.importer.set_aside_area import set_aside_files

MB_TRACK_ID = "9a2a7e8c-0000-4000-8000-000000000001"  # the recording id, in no PID
# The release track id: Navidrome's musicbrainz_trackid, the track PID's priority field.
MB_RELEASE_TRACK_ID = "9a2a7e8c-0000-4000-8000-000000000003"
OTHER_MB_RELEASE_TRACK_ID = "ffffffff-0000-4000-8000-00000000000f"

LIBRARY_TAGS = TrackTags(
    title="Wave of Mutilation",
    artist="Pixies",
    album="Doolittle",
    album_artist="Pixies",
    track=3,
    musicbrainz_trackid=MB_TRACK_ID,
    musicbrainz_releasetrackid=MB_RELEASE_TRACK_ID,
)

CANDIDATE = {
    "id": "pixies",
    "source": "itunes",
    "confidence": 0.6,
    "title": "Wave of Mutilation",
    "artist": "Pixies",
    "album": "Doolittle",
    "album_artist": "Pixies",
    "track": 3,
    "musicbrainz_trackid": MB_TRACK_ID,
}
OTHER_ALBUM = {**CANDIDATE, "id": "surfer-rosa", "source": "deezer", "album": "Surfer Rosa"}


@pytest.fixture
async def maker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
def library_dir(tmp_path, monkeypatch):
    library = tmp_path / "library"
    library.mkdir()
    monkeypatch.setattr(service.settings, "library_dir", library)
    return library


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


@pytest.fixture
async def client(maker, library_dir):
    app = FastAPI()
    app.include_router(importer_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.fixture
async def incoming(maker, tmp_path, audio_file):
    source = audio_file("mp3", tmp_path / "import" / "track.mp3")
    # Tagged against the same release as the library track (as Picard would), so replacing it
    # keeps the PID's priority field unless a test changes it.
    write_tags(source, TrackTags(title="Old Title", musicbrainz_releasetrackid=MB_RELEASE_TRACK_ID))
    async with maker() as s:
        s.add(
            PendingImport(
                id="p1",
                source_path=str(source),
                status="needs_review",
                candidates_json=json.dumps([OTHER_ALBUM, CANDIDATE]),
            )
        )
        await s.commit()
    return source


@pytest.fixture
def library_track(library_dir, audio_file):
    target = library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    audio_file("mp3", target)
    write_tags(target, LIBRARY_TAGS)
    return target


async def _check(client, **body):
    return await client.post("/api/importer/pending/p1/library-target", json=body)


async def test_no_collision_reports_the_target_path_and_no_existing_file(
    client, incoming, library_track, library_dir
):
    response = await _check(client, candidate_id="surfer-rosa")

    assert response.status_code == 200
    assert response.json() == {
        "target_path": str(library_dir / "Pixies" / "Surfer Rosa" / "03 - Wave of Mutilation.mp3"),
        "exists": False,
        "pid_changes": None,
        "album_pid_changes": None,
        "pid_reason": None,
        "replace_verdict": None,
        "folder_cover": None,
    }


async def test_collision_with_a_pid_safe_change(client, incoming, library_track):
    # Year isn't part of the default track PID expression.
    response = await _check(client, candidate_id="pixies", tags_override={"year": 1989})

    body = response.json()
    assert response.status_code == 200
    assert body["target_path"] == str(library_track)
    assert body["exists"] is True
    assert body["pid_changes"] is False
    assert body["pid_reason"]


async def test_collision_with_a_changed_release_track_id(client, incoming, library_track):
    response = await _check(
        client,
        candidate_id="pixies",
        tags_override={"musicbrainz_releasetrackid": OTHER_MB_RELEASE_TRACK_ID},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["target_path"] == str(library_track)
    assert body["exists"] is True
    assert body["pid_changes"] is True
    assert "musicbrainz_trackid" in body["pid_reason"]


async def test_override_tags_move_the_target(client, incoming, library_track, library_dir):
    response = await _check(client, candidate_id="pixies", tags_override={"album": "Bossanova"})

    body = response.json()
    assert body["target_path"] == str(
        library_dir / "Pixies" / "Bossanova" / "03 - Wave of Mutilation.mp3"
    )
    assert body["exists"] is False


async def test_check_writes_and_moves_nothing(client, incoming, library_track):
    await _check(
        client,
        candidate_id="pixies",
        tags_override={"musicbrainz_releasetrackid": OTHER_MB_RELEASE_TRACK_ID},
    )

    assert incoming.exists()
    assert read_tags(incoming).title == "Old Title"
    assert read_tags(library_track) == LIBRARY_TAGS


async def test_accept_without_force_still_conflicts_and_force_replaces(
    client, incoming, library_track
):
    body = {
        "candidate_id": "pixies",
        "tags_override": {"musicbrainz_releasetrackid": OTHER_MB_RELEASE_TRACK_ID},
    }

    conflict = await client.post("/api/importer/pending/p1/accept", json=body)
    assert conflict.status_code == 409
    assert incoming.exists()
    assert read_tags(library_track) == LIBRARY_TAGS

    old = library_track.read_bytes()
    forced = await client.post("/api/importer/pending/p1/accept", json={**body, "force": True})
    assert forced.status_code == 200
    assert not incoming.exists()
    assert read_tags(library_track).musicbrainz_releasetrackid == OTHER_MB_RELEASE_TRACK_ID
    # The file it replaced at the layout path is kept in the set-aside area (importer-backlog 53).
    assert set_aside_files() == {library_track.name: old}


async def test_an_accept_that_cant_keep_the_replaced_file_changes_nothing(
    client, incoming, library_track, monkeypatch
):
    def _full(folder, path):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(set_aside, "copy_aside", _full)
    old, new = library_track.read_bytes(), incoming.read_bytes()

    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": "pixies", "force": True}
    )

    assert response.status_code == 500
    assert response.json()["detail"] == service.SET_ASIDE_FAILED
    assert (library_track.read_bytes(), incoming.read_bytes()) == (old, new)
    listed = (await client.get("/api/importer/pending")).json()
    assert [t["status"] for t in listed] == ["needs_review"]


async def test_unknown_incoming_track_is_not_found(client):
    response = await _check(client, candidate_id="surfer-rosa")

    assert response.status_code == 404
    assert (
        response.json()["detail"] == "This track is no longer waiting for review. Reload the page."
    )


async def test_accept_on_a_pid_safe_collision_still_needs_confirmation(
    client, incoming, library_track
):
    # Year isn't part of the default track PID expression, so the PID is safe, but a library
    # track is still being replaced: Accept must not do that without force.
    body = {"candidate_id": "pixies", "tags_override": {"year": 1989}}

    conflict = await client.post("/api/importer/pending/p1/accept", json=body)
    assert conflict.status_code == 409
    detail = conflict.json()["detail"]
    assert str(library_track) in detail
    assert "is safe" in detail
    assert incoming.exists()
    assert read_tags(library_track) == LIBRARY_TAGS

    forced = await client.post("/api/importer/pending/p1/accept", json={**body, "force": True})
    assert forced.status_code == 200
    assert not incoming.exists()
    assert read_tags(library_track).year == 1989


# The verdict for a Replace (issue 25). Accept writes to the library file's own path, so
# Navidrome keeps the track's id, and with it its favorites, ratings and playlist entries, even
# when the track PID changes. Only an album PID change shows: the album gets a new id, and its
# star and rating go with the replaced track, so an album with other tracks splits in two.
SAFE = "Replacing it is safe: favorites, ratings and playlists carry over."
ALBUM_CHANGES = (
    "Replacing it keeps the track's favorites, ratings and playlist entries, but changes its "
    "album's identity in Navidrome: if the album has other tracks, it splits in two, and the "
    "album's favorite and rating go with this track only."
)
UNKNOWN = (
    "Bears couldn't read the existing file. Replacing it keeps the track's favorites, ratings "
    "and playlist entries, but Bears can't tell whether its album's favorite and rating "
    "carry over."
)


async def _verdict(client, library_track, body):
    """The check's result and the verdict, which the inline warning (the check's
    `replace_verdict`) and the 409 (after the path) must both say word for word."""
    check = (await _check(client, **body)).json()
    conflict = await client.post("/api/importer/pending/p1/accept", json=body)
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == (
        f"This track is already in your library at {library_track}. {check['replace_verdict']}"
    )
    return check, check["replace_verdict"]


async def test_a_track_pid_change_alone_is_a_safe_replace(client, incoming, library_track):
    body = {
        "candidate_id": "pixies",
        "tags_override": {"musicbrainz_releasetrackid": OTHER_MB_RELEASE_TRACK_ID},
    }

    check, verdict = await _verdict(client, library_track, body)

    assert check["pid_changes"] is True
    assert check["album_pid_changes"] is False
    assert verdict == SAFE


async def test_an_added_release_id_changes_the_album_but_keeps_the_track(
    client, incoming, library_track
):
    # Issue 25's case: the library file has no release id, the Candidate brings one.
    body = {
        "candidate_id": "pixies",
        "tags_override": {"musicbrainz_albumid": "4ec4805d-0000-4000-8000-000000000025"},
    }

    check, verdict = await _verdict(client, library_track, body)

    assert check["album_pid_changes"] is True
    assert "album PID" in check["pid_reason"]
    assert verdict == ALBUM_CHANGES


COMMENT = {"album_comment": "Streaming release"}
MB_ALBUM_ID = "4ec4805d-0000-4000-8000-000000000004"


async def test_an_album_comment_on_an_album_without_a_release_id_changes_the_album(
    client, incoming, library_track
):
    # Navidrome's default album PID falls back to albumartistid, album and albumversion, which
    # it reads from the MusicBrainz Album Comment (library-backlog 04).
    body = {"candidate_id": "pixies", "tags_override": COMMENT}

    check, verdict = await _verdict(client, library_track, body)

    assert check["album_pid_changes"] is True
    assert "albumversion" in check["pid_reason"]
    assert verdict == ALBUM_CHANGES


async def test_an_album_comment_on_an_album_with_a_release_id_keeps_the_album(
    client, incoming, library_track
):
    write_tags(library_track, TrackTags(musicbrainz_albumid=MB_ALBUM_ID))
    body = {
        "candidate_id": "pixies",
        "tags_override": {**COMMENT, "musicbrainz_albumid": MB_ALBUM_ID},
    }

    check, verdict = await _verdict(client, library_track, body)

    assert check["album_pid_changes"] is False
    assert verdict == SAFE


async def test_a_change_to_no_pid_field_is_a_safe_replace(client, incoming, library_track):
    check, verdict = await _verdict(
        client, library_track, {"candidate_id": "pixies", "tags_override": {"year": 1989}}
    )

    assert check["pid_changes"] is False
    assert check["album_pid_changes"] is False
    assert verdict == SAFE


async def test_unreadable_library_file_gives_an_unknown_pid_verdict(client, incoming, library_dir):
    target = library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"not really audio")

    check = (await _check(client, candidate_id="pixies")).json()
    assert check["exists"] is True
    assert check["pid_changes"] is None
    assert check["album_pid_changes"] is None
    assert "unknown" in check["pid_reason"]
    assert "would change" not in check["pid_reason"]
    assert str(target) not in check["pid_reason"]  # the tag library's error text stays in the log

    conflict = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "pixies"})
    assert conflict.status_code == 409
    assert check["replace_verdict"] == UNKNOWN
    assert conflict.json()["detail"].endswith(UNKNOWN)
    assert incoming.exists()


async def test_handled_tracks_are_served_without_existing_album_details(
    client, incoming, library_track
):
    # After Accept the Candidate's album folder exists, but a handled row is no longer being
    # reviewed, so it isn't annotated with Existing album details (no library folder reads).
    await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": "pixies", "force": True}
    )

    handled = (await client.get("/api/importer/handled")).json()

    assert [t["id"] for t in handled] == ["p1"]
    candidate = handled[0]["candidates"][1]
    assert candidate["fits_existing_album"] is False
    assert candidate["existing_album_tracks"] is None


@pytest.mark.parametrize(
    "template",
    ["../outside/{title}.{ext}", "{albm}/{title}.{ext}", "{title.{ext}", "{0}/{title}.{ext}"],
    ids=["leaves-the-library", "unknown-field", "unclosed-brace", "positional-field"],
)
async def test_an_unusable_layout_template_is_refused_in_plain_words(
    client, maker, incoming, library_dir, template
):
    # Stored before Settings checked templates on save: written straight to the table.
    async with maker() as s:
        s.add(Setting(key="library.layout_template", value=template))
        await s.commit()

    check = await _check(client, candidate_id="pixies")
    accept = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "pixies"})

    for response in (check, accept):
        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "library layout in Settings" in detail
        assert str(library_dir) not in detail  # the template error's text stays in the log
    assert incoming.exists()


async def test_a_stale_candidate_is_refused_in_plain_words(client, incoming, library_dir):
    check = await _check(client, candidate_id="gone")
    accept = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "gone"})

    for response in (check, accept):
        assert response.status_code == 409
        assert response.json()["detail"] == "This result is gone. Reload the track and pick again."
        # Not the "already in your library" 409, which the page answers with a Replace prompt.
        assert response.headers["X-Error-Code"] == "candidate_gone"
    assert incoming.exists()


async def test_a_candidate_added_at_the_top_does_not_change_which_one_accept_uses(
    client, maker, incoming, library_dir
):
    # The page picked "pixies" (Doolittle); meanwhile a new Candidate lands first in the list.
    async with maker() as s:
        pending = await s.get(PendingImport, "p1")
        stored = json.loads(pending.candidates_json)
        newcomer = {**CANDIDATE, "id": "bossanova", "album": "Bossanova", "confidence": 0.9}
        pending.candidates_json = json.dumps([newcomer, *stored])
        await s.commit()

    response = await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "pixies"})

    assert response.status_code == 200
    assert response.json()["library_path"] == str(
        library_dir / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    )
    assert response.json()["chosen_candidate_id"] == "pixies"


# --- A MusicBrainz Release's comment and media (library-backlog 04) ---------------------------

PICARD_TEMPLATE = (
    "{album_artist}/{album}[ ({album_comment})]/[Disc {disc_of_many}/]{track:02d} - {title}.{ext}"
)
TWO_DISC_RELEASE = "4ec4805d-0000-4000-8000-000000000042"
# As AcoustID + MusicBrainz make it: the Release's comment, its disc, no medium count.
MUSICBRAINZ_CANDIDATE = {
    **CANDIDATE,
    "id": "doolittle-streaming",
    "source": "acoustid+musicbrainz",
    "disc": 2,
    "musicbrainz_albumid": TWO_DISC_RELEASE,
    "album_comment": "Streaming release",
}


def _release_lookup(request: httpx.Request) -> httpx.Response:
    assert request.url.path == f"/ws/2/release/{TWO_DISC_RELEASE}"
    media = [{"position": n, "track-count": 10, "tracks": []} for n in (1, 2)]
    return httpx.Response(200, json={"id": TWO_DISC_RELEASE, "media": media})


async def test_accept_from_a_musicbrainz_release_writes_its_comment_and_disc_total(
    client, maker, incoming, library_dir, http_wire
):
    async with maker() as s:
        s.add(Setting(key="library.layout_template", value=PICARD_TEMPLATE))
        pending = await s.get(PendingImport, "p1")
        pending.candidates_json = json.dumps([MUSICBRAINZ_CANDIDATE])
        await s.commit()
    http_wire.respond(_release_lookup)
    body = {"candidate_id": "doolittle-streaming"}

    check = await _check(client, **body)
    response = await client.post("/api/importer/pending/p1/accept", json=body)

    placed = library_dir / "Pixies" / "Doolittle (Streaming release)" / "Disc 2"
    assert check.json()["target_path"] == str(placed / "03 - Wave of Mutilation.mp3")
    assert response.status_code == 200
    assert response.json()["library_path"] == str(placed / "03 - Wave of Mutilation.mp3")
    tags = read_tags(placed / "03 - Wave of Mutilation.mp3")
    assert (tags.disc, tags.disc_total, tags.album_comment) == (2, 2, "Streaming release")
    assert len(http_wire.requests) == 1  # the Release's media looked up once
