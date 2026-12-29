"""HTTP seam: the Chosen cover (GLOSSARY.md). Picking a cover downloads and checks it at once and
stores it in Bears' data folder; it survives selecting another Candidate until Use default, and
Accept puts it in place of the Embedded cover (embedded mode) or the album's Folder cover (file
mode). The stored image goes away on Accept and once the track is purged."""

from bears.core.covers import MAX_COVER_BYTES, CoverImage, read_front_cover
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.tests.core.picture_helpers import add_back_cover, back_covers
from bears.tests.modules.importer.covers.scene import (
    ALBUM,
    BACK,
    EXISTING,
    FOLDER,
    FROM_DEEZER,
    FROM_ITUNES,
    TARGET,
    accept,
    album_files,
)
from bears.tests.modules.importer.set_aside_area import set_aside_files

CHOSEN = "/api/importer/pending/p1/chosen-cover"
# What a pick of the second Candidate records: its source, and the link it was fetched from so
# the Change cover modal can mark that tile.
DEEZER_PICK = {"source": "deezer", "url": "https://covers.test/deezer.jpg"}


async def _choose(client, **body):
    return await client.put(CHOSEN, json=body)


async def test_picking_a_candidates_cover_makes_it_the_chosen_cover(client, incoming, covers):
    await incoming()

    response = await _choose(client, kind="candidate", candidate_id="deezer")

    assert response.status_code == 200
    assert response.json()["chosen_cover"] == DEEZER_PICK
    listed = (await client.get("/api/importer/pending")).json()
    assert listed[0]["chosen_cover"] == DEEZER_PICK
    served = await client.get(CHOSEN)
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/jpeg"
    assert served.content == FROM_DEEZER


async def test_a_cover_that_is_not_jpeg_or_png_fails_when_picked(client, incoming, covers):
    served, _ = covers
    served["https://covers.test/itunes.jpg"] = b"GIF89a not welcome"
    await incoming()

    response = await _choose(client, kind="candidate", candidate_id="itunes")

    assert response.status_code == 422
    assert "JPEG or PNG" in response.json()["detail"]
    listed = (await client.get("/api/importer/pending")).json()
    assert listed[0]["chosen_cover"] is None
    assert (await client.get(CHOSEN)).status_code == 404


async def test_a_dead_cover_link_fails_when_picked(client, incoming, covers):
    await incoming()

    response = await _choose(client, kind="url", url="https://covers.test/gone.jpg", source="url")

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "couldn't download" in detail.lower()
    assert "404" not in detail  # the HTTP library's error text stays in the log


async def test_a_pasted_link_to_a_jpeg_or_png_becomes_the_chosen_cover(client, incoming, covers):
    served, _ = covers
    served["https://elsewhere.test/scan.png"] = BACK
    await incoming()

    response = await _choose(client, kind="url", url="https://elsewhere.test/scan.png")

    assert response.status_code == 200
    assert response.json()["chosen_cover"] == {
        "source": "url",
        "url": "https://elsewhere.test/scan.png",
    }
    assert (await client.get(CHOSEN)).content == BACK


async def test_a_discogs_cover_search_tile_becomes_the_chosen_cover(client, incoming, covers):
    served, _ = covers
    served["https://i.discogs.com/abc/cover.jpeg"] = FROM_ITUNES
    await incoming()

    response = await _choose(
        client, kind="url", url="https://i.discogs.com/abc/cover.jpeg", source="discogs"
    )

    assert response.status_code == 200
    assert response.json()["chosen_cover"] == {
        "source": "discogs",
        "url": "https://i.discogs.com/abc/cover.jpeg",
    }
    assert (await client.get(CHOSEN)).content == FROM_ITUNES


async def test_an_oversized_cover_link_fails_when_picked(client, incoming, covers):
    served, _ = covers
    served["https://elsewhere.test/huge.jpg"] = FROM_ITUNES + b"x" * MAX_COVER_BYTES
    await incoming()

    response = await _choose(client, kind="url", url="https://elsewhere.test/huge.jpg")

    assert response.status_code == 422
    assert "20 MB" in response.json()["detail"]
    assert (await client.get(CHOSEN)).status_code == 404


async def _upload(client, data: bytes, filename="cover.jpg", pending_id="p1"):
    return await client.put(
        f"/api/importer/pending/{pending_id}/chosen-cover/upload",
        files={"file": (filename, data)},
    )


async def test_an_uploaded_jpeg_or_png_becomes_the_chosen_cover(client, incoming, covers):
    await incoming()

    response = await _upload(client, BACK, "scan.png")

    assert response.status_code == 200
    assert response.json()["chosen_cover"] == {"source": "upload", "url": None}
    served = await client.get(CHOSEN)
    assert served.headers["content-type"] == "image/png"
    assert served.content == BACK


async def test_an_upload_that_is_not_jpeg_or_png_is_turned_away(client, incoming, covers):
    await incoming()
    await _choose(client, kind="candidate", candidate_id="deezer")

    # The name claims JPEG; the bytes decide.
    response = await _upload(client, b"GIF89a not welcome", "cover.jpg")

    assert response.status_code == 422
    assert "JPEG or PNG" in response.json()["detail"]
    assert (await client.get(CHOSEN)).content == FROM_DEEZER


async def test_an_oversized_upload_is_turned_away(client, incoming, covers):
    await incoming()

    response = await _upload(client, FROM_ITUNES + b"x" * MAX_COVER_BYTES)

    assert response.status_code == 422
    assert "20 MB" in response.json()["detail"]
    assert (await client.get(CHOSEN)).status_code == 404


async def test_an_upload_needs_a_track_awaiting_review(client, incoming, maker, covers):
    await incoming()
    assert (await _upload(client, FROM_ITUNES, pending_id="nope")).status_code == 404
    async with maker() as s:
        pending = await s.get(PendingImport, "p1")
        pending.status = "rejected"
        await s.commit()

    assert (await _upload(client, FROM_ITUNES)).status_code == 409


async def test_the_current_embedded_and_folder_covers_can_be_picked(
    client, incoming, library_dir, covers
):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "folder.jpg").write_bytes(FOLDER)
    await incoming(embedded=EXISTING)

    embedded = await _choose(client, kind="embedded")
    assert embedded.json()["chosen_cover"] == {"source": "embedded", "url": None}
    assert (await client.get(CHOSEN)).content == EXISTING

    folder = await _choose(client, kind="folder", candidate_id="itunes")
    assert folder.json()["chosen_cover"] == {"source": "folder", "url": None}
    assert (await client.get(CHOSEN)).content == FOLDER


async def test_missing_embedded_or_folder_covers_cannot_be_picked(client, incoming, covers):
    await incoming()

    assert (await _choose(client, kind="embedded")).status_code == 422
    assert (await _choose(client, kind="folder", candidate_id="itunes")).status_code == 422


async def test_a_failed_pick_keeps_the_earlier_chosen_cover(client, incoming, covers):
    await incoming()
    await _choose(client, kind="candidate", candidate_id="deezer")

    await _choose(client, kind="url", url="https://covers.test/gone.jpg")

    assert (await client.get("/api/importer/pending/p1")).json()["chosen_cover"] == DEEZER_PICK
    assert (await client.get(CHOSEN)).content == FROM_DEEZER


async def test_use_default_clears_the_chosen_cover(client, incoming, state_dir, covers):
    await incoming()
    await _choose(client, kind="candidate", candidate_id="deezer")

    response = await client.delete(CHOSEN)

    assert response.status_code == 200
    assert response.json()["chosen_cover"] is None
    assert (await client.get(CHOSEN)).status_code == 404
    assert [p for p in state_dir.rglob("*") if p.is_file()] == []


# --- Accept with a Chosen cover --------------------------------------------------------------


async def test_embedded_mode_replaces_only_the_front_cover_with_the_chosen_one(
    client, incoming, library_dir, state_dir, covers
):
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)
    await _choose(client, kind="candidate", candidate_id="deezer")

    response = await accept(client, candidate_id="itunes")

    assert response.status_code == 200
    assert response.json()["warning"] is None
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) == CoverImage.from_bytes(FROM_DEEZER)
    assert back_covers(track) == [BACK]
    assert [p for p in state_dir.rglob("*") if p.is_file()] == []


async def test_file_mode_replaces_the_album_cover_with_the_chosen_one(
    client, incoming, library_dir, state_dir, covers, file_mode
):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "folder.webp").write_bytes(b"RIFF....WEBP someone else's cover")
    (album / "01 - Debaser.mp3").write_bytes(b"audio")
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)
    await _choose(client, kind="candidate", candidate_id="deezer")

    response = await accept(client, candidate_id="itunes")

    assert response.status_code == 200
    assert response.json()["warning"] is None
    assert album_files(library_dir) == {"cover.jpg", "01 - Debaser.mp3", TARGET[-1]}
    assert (album / "cover.jpg").read_bytes() == FROM_DEEZER
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) is None
    assert back_covers(track) == []
    # The old Folder cover is kept in the set-aside area, not deleted (importer-backlog 53).
    assert set_aside_files() == {"folder.webp": b"RIFF....WEBP someone else's cover"}


async def test_a_chosen_cover_sets_aside_an_old_cover_of_its_own_name_and_every_other(
    client, incoming, library_dir, covers, file_mode
):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "cover.jpg").write_bytes(b"\xff\xd8\xff an old jpeg cover")
    (album / "Front.png").write_bytes(b"\x89PNG an old front")
    await incoming(embedded=EXISTING)
    await _choose(client, kind="candidate", candidate_id="deezer")

    response = await accept(client, candidate_id="itunes")

    assert response.status_code == 200
    assert (album / "cover.jpg").read_bytes() == FROM_DEEZER
    assert not (album / "Front.png").exists()
    assert set_aside_files() == {
        "cover.jpg": b"\xff\xd8\xff an old jpeg cover",
        "Front.png": b"\x89PNG an old front",
    }


async def test_a_chosen_cover_that_went_missing_is_reported_on_accept(
    client, incoming, library_dir, state_dir, covers
):
    await incoming()
    await _choose(client, kind="candidate", candidate_id="deezer")
    for stored in state_dir.joinpath("chosen-covers").iterdir():
        stored.unlink()

    response = await accept(client, candidate_id="itunes")

    assert response.status_code == 200
    assert "cover you chose" in response.json()["warning"]
    # It falls back to the default: the selected Candidate's cover.
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(FROM_ITUNES)


async def test_a_chosen_cover_that_cannot_be_embedded_says_the_old_one_was_kept(
    client, incoming, library_dir, covers, monkeypatch
):
    await incoming(embedded=EXISTING)
    await _choose(client, kind="candidate", candidate_id="deezer")

    def _fail(path, image):
        raise OSError("disk full")

    monkeypatch.setattr(service, "write_front_cover", _fail)

    response = await accept(client)

    assert response.status_code == 200
    assert response.json()["warning"] == (
        "Couldn't embed the cover you chose. The embedded cover was kept."
    )
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(EXISTING)


async def test_a_cover_search_pick_must_name_a_known_source(client, incoming, covers):
    await incoming()

    response = await _choose(
        client, kind="url", url="https://covers.test/itunes.jpg", source="<b>made up</b>"
    )

    assert response.status_code == 422
    assert (await client.get(CHOSEN)).status_code == 404


async def test_pick_errors_speak_plainly(client, incoming, maker, covers):
    await incoming()

    stale = await _choose(client, kind="candidate", candidate_id="gone")
    no_cover = await _choose(client, kind="candidate", candidate_id="tags-only")
    async with maker() as s:
        pending = await s.get(PendingImport, "p1")
        pending.status = "rejected"
        await s.commit()
    not_reviewable = await _choose(client, kind="candidate", candidate_id="itunes")

    assert stale.status_code == 409
    assert stale.json()["detail"] == "This result is gone. Reload the track and pick again."
    for response in (stale, no_cover, not_reviewable):
        detail = response.json()["detail"]
        assert "candidate_id" not in detail
        assert "status" not in detail
        assert "rejected" not in detail
        assert "match" not in detail.lower()
