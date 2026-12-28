# ruff: noqa: F811 (the album fixtures come from test_album_accept_http.py)
"""HTTP seam: one cover for every member of an Incoming album (`.scratch/album-review/spec.md`,
"One cover for every member"). The album panel shows the cover Accept album gives every member,
the first that exists of: a Chosen cover the user picked for the album, a cover image in the
dropped folder itself, the chosen album Candidate's cover, the first member's Embedded cover;
its caption says what Accept does with it. Accept album writes that one cover by the Cover art
mode: into every member (embedded mode) or as the album's Folder cover, once (file mode). A
failed cover never stops Accept album, and its warning shows once.

Scenario: Pixies' *Doolittle* dropped as a folder (as in test_album_accept_http.py)."""

import json
from pathlib import Path

import pytest
from mutagen.id3 import APIC, ID3, PictureType

from bears.core.covers import (
    CoverImage,
    has_pictures,
    read_front_cover,
    set_cover_fetcher,
    write_front_cover,
)
from bears.core.settings_store import set_setting
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.watcher import ImportWatcher
from bears.tests.modules.importer.test_album_accept_http import (  # noqa: F401
    _candidate,
    _drain,
    _fresh_caches,
    _services,
    client,
    length,
    maker,
    queue,
    rescans,
)

OWN = b"\x89PNG\r\n\x1a\n" + b"a member's own cover" * 10
DROPPED = b"\xff\xd8\xff\xe0" + b"the dropped folder's cover" * 10
FROM_CANDIDATE = b"\xff\xd8\xff\xe0" + b"the release's cover" * 10
PICKED = b"\x89PNG\r\n\x1a\n" + b"a cover the user picked" * 10
IN_LIBRARY = b"\xff\xd8\xff\xe0" + b"the library album's cover" * 10
CANDIDATE_COVER = "https://covers.test/doolittle.jpg"
PICKED_URL = "https://covers.test/picked.png"


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    """Bears' own data folder, where Chosen covers are stored."""
    folder = tmp_path / "state"
    folder.mkdir()
    monkeypatch.setattr(service.settings, "db_path", folder / "bears.db")
    return folder


@pytest.fixture
def covers():
    """Cover URLs served from a dict, never the network; `requested` records what was fetched."""
    served = {CANDIDATE_COVER: FROM_CANDIDATE, PICKED_URL: PICKED}
    requested: list[str] = []

    async def fetch(url: str) -> bytes:
        requested.append(url)
        if url not in served:
            raise RuntimeError("404 Not Found")
        return served[url]

    set_cover_fetcher(fetch)
    yield served, requested
    set_cover_fetcher(None)


@pytest.fixture
async def file_mode(maker):
    async with maker() as s:
        await set_setting(s, "library.cover_art_mode", "file")
        await s.commit()


async def _album(
    client,
    maker,
    audio_file,
    *,
    cover_url: str | None = None,
    embedded: dict[int, bytes] | None = None,
) -> Path:
    """Incoming album `a1` in `Pixies/Doolittle/`, members p1..p3 identified as tracks 1..3;
    their Candidates name `cover_url`, and member n has `embedded[n]` as its Embedded cover."""
    folder = client.import_dir / "Pixies" / "Doolittle"
    async with maker() as s:
        s.add(IncomingAlbum(id="a1", folder=str(folder)))
        for n in (1, 2, 3):
            path = audio_file("mp3", folder / f"0{n} - track.mp3")
            write_tags(path, TrackTags(title="old title"))
            if embedded and n in embedded:
                write_front_cover(path, CoverImage.from_bytes(embedded[n]))
            candidate = {**_candidate(n), "cover_url": cover_url}
            s.add(
                PendingImport(
                    id=f"p{n}",
                    source_path=str(path),
                    status="needs_review",
                    candidates_json=json.dumps([candidate]),
                    incoming_album_id="a1",
                )
            )
        await s.commit()
    return folder


async def _cover(client) -> dict:
    album = await client.get("/api/importer/albums/a1")
    assert album.status_code == 200, album.text
    return album.json()["cover"]


async def _accept(client, queue) -> dict:
    started = await client.post("/api/importer/albums/a1/accept", json={})
    assert started.status_code == 200, started.text
    await _drain(queue)
    return (await client.get("/api/importer/albums/a1/accept")).json()


async def _library_paths(maker) -> list[Path]:
    async with maker() as s:
        return [Path((await s.get(PendingImport, f"p{n}")).library_path) for n in (1, 2, 3)]


# --- The default cover, in order ----------------------------------------------------------------


async def test_with_nothing_else_the_cover_is_the_first_members_embedded_cover(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    await _album(client, maker, audio_file, embedded={2: OWN, 3: DROPPED})
    http_wire.respond(_services(length))

    cover = await _cover(client)

    assert (cover["url"], cover["source"], cover["actions"]) == (
        "/api/importer/pending/p2/cover",
        "embedded",
        ["will embed"],
    )
    assert cover["chosen"] is None


async def test_a_cover_is_served_only_as_a_jpeg_or_png_and_never_sniffed(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    # A Soulseek file's picture can claim any type: served as text/html it would run script
    # in Bears' origin.
    folder = await _album(client, maker, audio_file, embedded={2: OWN})
    html = b"<html><script>alert(1)</script></html>"
    tags = ID3(folder / "01 - track.mp3")
    tags.add(APIC(encoding=3, mime="text/html", type=PictureType.COVER_FRONT, data=html))
    tags.save()
    album_dir = client.library_dir / "Pixies" / "Doolittle"
    album_dir.mkdir(parents=True)
    (album_dir / "folder.jpg").write_bytes(html)
    http_wire.respond(_services(length))

    disguised = await client.get("/api/importer/pending/p1/cover")
    folder_cover = await client.get("/api/importer/albums/a1/cover/folder")
    real = await client.get("/api/importer/pending/p2/cover")

    assert (disguised.status_code, folder_cover.status_code) == (404, 404)
    assert (real.status_code, real.headers["content-type"]) == (200, "image/png")
    assert real.headers["x-content-type-options"] == "nosniff"


async def test_without_any_cover_the_album_has_none(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    await _album(client, maker, audio_file)
    http_wire.respond(_services(length))

    cover = await _cover(client)

    assert (cover["url"], cover["source"], cover["actions"]) == (None, "none", [])


async def test_the_chosen_album_candidates_cover_comes_before_an_embedded_one(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER, embedded={1: OWN})
    http_wire.respond(_services(length))

    cover = await _cover(client)

    assert (cover["url"], cover["source"]) == (CANDIDATE_COVER, "musicbrainz")


async def test_tag_by_hand_skips_the_candidates_cover_and_accept_embeds_the_members_own(
    client, maker, audio_file, http_wire, length, covers, queue
) -> None:
    await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER, embedded={2: OWN})
    http_wire.respond(_services(length))
    started = await client.post("/api/importer/albums/a1/tag-by-hand")
    assert started.status_code == 200, started.text

    cover = await _cover(client)
    accept = await _accept(client, queue)

    assert (cover["url"], cover["source"]) == ("/api/importer/pending/p2/cover", "embedded")
    assert accept["status"] == "done", accept
    assert accept["warnings"] == []
    for path in await _library_paths(maker):
        assert read_front_cover(path) == CoverImage.from_bytes(OWN)
    _, requested = covers
    assert requested == []


async def test_a_cover_image_in_the_dropped_folder_comes_before_the_candidates(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    folder = await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER)
    (folder / "cover.jpg").write_bytes(b"not really a jpeg")  # only a JPEG or PNG counts
    (folder / "FRONT.JPG").write_bytes(DROPPED)
    http_wire.respond(_services(length))

    cover = await _cover(client)

    assert (cover["url"], cover["source"]) == ("/api/importer/albums/a1/cover/dropped", "dropped")
    assert cover["dropped_url"] == cover["url"]
    served = await client.get(cover["url"])
    assert (served.status_code, served.content) == (200, DROPPED)


async def test_a_chosen_cover_comes_first_and_stays_until_use_default(
    client, maker, audio_file, http_wire, length, covers, queue
) -> None:
    folder = await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER)
    (folder / "folder.png").write_bytes(DROPPED)
    http_wire.respond(_services(length))

    picked = await client.put(
        "/api/importer/albums/a1/chosen-cover",
        json={"kind": "url", "url": PICKED_URL, "source": "deezer"},
    )
    assert picked.status_code == 200, picked.text
    assert picked.json()["cover"]["chosen"] == {"source": "deezer", "url": PICKED_URL}

    # The watcher's next poll keeps it: the album is still in flight.
    await ImportWatcher(queue).poll_once()
    cover = await _cover(client)
    assert (cover["source"], cover["chosen"]["url"]) == ("deezer", PICKED_URL)
    assert cover["url"].startswith("/api/importer/albums/a1/cover/chosen")
    served = await client.get(cover["url"])
    assert (served.status_code, served.content) == (200, PICKED)

    cleared = await client.delete("/api/importer/albums/a1/chosen-cover")
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["cover"]["source"] == "dropped"
    assert (await client.get("/api/importer/albums/a1/cover/chosen")).status_code == 404


async def test_the_dropped_folders_image_and_an_album_candidates_cover_can_be_picked(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    folder = await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER)
    (folder / "Cover.png").write_bytes(DROPPED)
    http_wire.respond(_services(length))
    album = (await client.get("/api/importer/albums/a1")).json()

    picked = await client.put(
        "/api/importer/albums/a1/chosen-cover",
        json={"kind": "candidate", "candidate_id": album["chosen_id"]},
    )
    assert picked.status_code == 200, picked.text
    assert picked.json()["cover"]["chosen"]["url"] == CANDIDATE_COVER

    dropped = await client.put("/api/importer/albums/a1/chosen-cover", json={"kind": "dropped"})
    assert dropped.json()["cover"]["chosen"] == {"source": "dropped", "url": None}
    served = await client.get(dropped.json()["cover"]["url"])
    assert served.content == DROPPED


async def test_an_uploaded_image_becomes_the_chosen_cover_and_a_bad_one_is_refused(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    await _album(client, maker, audio_file)
    http_wire.respond(_services(length))

    bad = await client.put(
        "/api/importer/albums/a1/chosen-cover/upload", files={"file": ("x.gif", b"GIF89a")}
    )
    assert bad.status_code == 422

    ok = await client.put(
        "/api/importer/albums/a1/chosen-cover/upload", files={"file": ("x.png", PICKED)}
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["cover"]["chosen"] == {"source": "upload", "url": None}


# --- Accept album writes it -------------------------------------------------------------------


async def test_accept_album_embeds_the_one_cover_in_every_member(
    client, maker, audio_file, http_wire, length, covers, queue
) -> None:
    folder = await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER, embedded={2: OWN})
    (folder / "cover.jpg").write_bytes(DROPPED)
    http_wire.respond(_services(length))

    accept = await _accept(client, queue)

    assert accept["status"] == "done", accept
    assert accept["warnings"] == []
    for path in await _library_paths(maker):
        assert read_front_cover(path) == CoverImage.from_bytes(DROPPED)
    assert not (path.parent / "cover.jpg").exists()
    _, requested = covers
    assert requested == []


async def test_file_mode_writes_the_one_cover_as_the_album_folder_cover_once(
    client, maker, audio_file, http_wire, length, covers, queue, file_mode
) -> None:
    await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER, embedded={1: OWN})
    http_wire.respond(_services(length))
    cover = await _cover(client)
    assert cover["actions"] == ["will be the folder cover"]

    accept = await _accept(client, queue)

    assert accept["status"] == "done", accept
    paths = await _library_paths(maker)
    album_dir = paths[0].parent
    assert (album_dir / "cover.jpg").read_bytes() == FROM_CANDIDATE
    assert [p.name for p in album_dir.iterdir() if p.suffix != ".mp3"] == ["cover.jpg"]
    assert not any(has_pictures(p) for p in paths)
    _, requested = covers
    assert requested == [CANDIDATE_COVER]


async def test_file_mode_keeps_the_library_albums_folder_cover_unless_one_is_chosen(
    client, maker, audio_file, http_wire, length, covers, queue, file_mode
) -> None:
    await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER)
    album_dir = client.library_dir / "Pixies" / "Doolittle"
    album_dir.mkdir(parents=True)
    (album_dir / "folder.jpg").write_bytes(IN_LIBRARY)
    http_wire.respond(_services(length))

    kept = await _cover(client)
    assert (kept["url"], kept["source"], kept["actions"]) == (
        "/api/importer/albums/a1/cover/folder",
        "folder",
        ["kept"],
    )
    assert kept["folder_url"] == kept["url"]
    assert (await client.get(kept["url"])).content == IN_LIBRARY

    picked = await client.put(
        "/api/importer/albums/a1/chosen-cover",
        json={"kind": "url", "url": PICKED_URL, "source": "url"},
    )
    assert picked.json()["cover"]["actions"] == ["will replace album cover"]

    accept = await _accept(client, queue)

    assert accept["status"] == "done", accept
    assert sorted(p.name for p in album_dir.iterdir() if p.suffix != ".mp3") == ["cover.png"]
    assert (album_dir / "cover.png").read_bytes() == PICKED


async def test_embedded_mode_says_navidrome_shows_the_library_albums_folder_cover(
    client, maker, audio_file, http_wire, length, covers
) -> None:
    await _album(client, maker, audio_file, cover_url=CANDIDATE_COVER)
    album_dir = client.library_dir / "Pixies" / "Doolittle"
    album_dir.mkdir(parents=True)
    (album_dir / "cover.jpg").write_bytes(IN_LIBRARY)
    http_wire.respond(_services(length))

    cover = await _cover(client)

    assert cover["actions"] == ["will embed", "Navidrome will show the folder cover"]


async def test_a_failed_cover_warns_once_and_never_stops_accept_album(
    client, maker, audio_file, http_wire, length, covers, queue
) -> None:
    await _album(
        client, maker, audio_file, cover_url="https://covers.test/gone.jpg", embedded={3: OWN}
    )
    http_wire.respond(_services(length))

    accept = await _accept(client, queue)

    assert accept["status"] == "done", accept
    assert accept["warnings"] == [
        "Accepted without the album's cover: couldn't download the cover."
    ]
    paths = await _library_paths(maker)
    assert [read_front_cover(p) is not None for p in paths] == [False, False, True]
    _, requested = covers
    assert requested == ["https://covers.test/gone.jpg"]


async def test_the_chosen_cover_goes_once_the_album_is_in(
    client, maker, audio_file, http_wire, length, covers, queue, state_dir
) -> None:
    await _album(client, maker, audio_file)
    http_wire.respond(_services(length))
    await client.put(
        "/api/importer/albums/a1/chosen-cover",
        json={"kind": "url", "url": PICKED_URL, "source": "url"},
    )

    accept = await _accept(client, queue)

    assert accept["status"] == "done", accept
    for path in await _library_paths(maker):
        assert read_front_cover(path) == CoverImage.from_bytes(PICKED)
    assert list((state_dir / "chosen-covers").iterdir()) == []
