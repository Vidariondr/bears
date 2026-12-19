"""HTTP seam: Accept gives a track the cover its Cover art mode promises (GLOSSARY.md).

Embedded mode keeps a file's Embedded cover, or embeds the selected Candidate's cover when it has
none, and never touches a Folder cover. File mode keeps the album's Folder cover, or writes one
from the Candidate's cover, else the Embedded cover, then clears the embedded pictures, but only
once the art is safe in the folder. A cover failure never blocks Accept. The UI can fetch an
Incoming track's current Embedded cover and its album's Folder cover."""

import json

import pytest

from bears.core.covers import CoverImage, read_front_cover, write_front_cover
from bears.core.library import register_file
from bears.core.library import scan as library_scan
from bears.core.tags import TrackTags, write_tags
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


async def test_accept_keeps_an_existing_embedded_cover(client, incoming, library_dir, covers):
    await incoming(embedded=EXISTING)

    response = await accept(client)

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(EXISTING)
    assert response.json()["warning"] is None
    _, requested = covers
    assert requested == []


async def test_accept_embeds_the_selected_candidates_cover_when_there_is_none(
    client, incoming, library_dir, covers
):
    await incoming()

    response = await accept(client, candidate_id="deezer")

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(FROM_DEEZER)
    assert response.json()["warning"] is None


async def test_accept_without_any_cover_to_use_leaves_the_file_without_one(
    client, incoming, library_dir, covers
):
    await incoming()

    response = await accept(client, candidate_id="tags-only")

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert response.json()["warning"] is None


async def test_a_failed_cover_download_still_accepts_with_a_warning(
    client, incoming, library_dir, covers
):
    served, _ = covers
    served.clear()
    await incoming()

    response = await accept(client)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert library_dir.joinpath(*TARGET).is_file()
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert "cover" in response.json()["warning"]


async def test_a_cover_that_is_not_jpeg_or_png_still_accepts_with_a_warning(
    client, incoming, library_dir, covers
):
    served, _ = covers
    served["https://covers.test/itunes.jpg"] = b"<html>not an image</html>"
    await incoming()

    response = await accept(client)

    assert response.status_code == 200
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert "JPEG or PNG" in response.json()["warning"]


async def test_an_incoming_tracks_embedded_cover_can_be_fetched(client, incoming, covers):
    await incoming(embedded=EXISTING)

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/cover")

    assert listed[0]["has_embedded_cover"] is True
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == EXISTING


async def test_an_incoming_track_without_an_embedded_cover_says_so(client, incoming, covers):
    await incoming()

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/cover")

    assert listed[0]["has_embedded_cover"] is False
    assert response.status_code == 404


# --- File mode -------------------------------------------------------------------------------


async def test_file_mode_keeps_an_existing_folder_cover_and_clears_the_embedded_one(
    client, incoming, library_dir, covers, file_mode
):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "Folder.JPG").write_bytes(FOLDER)
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)

    response = await accept(client)

    assert response.status_code == 200
    assert response.json()["warning"] is None
    assert album_files(library_dir) == {"Folder.JPG", TARGET[-1]}
    assert (album / "Folder.JPG").read_bytes() == FOLDER
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) is None
    assert back_covers(track) == []
    _, requested = covers
    assert requested == []


async def test_file_mode_writes_the_candidates_cover_as_the_folder_cover(
    client, incoming, library_dir, covers, file_mode
):
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)

    response = await accept(client, candidate_id="deezer")

    assert response.status_code == 200
    assert response.json()["warning"] is None
    assert album_files(library_dir) == {"cover.jpg", TARGET[-1]}
    assert library_dir.joinpath(*ALBUM, "cover.jpg").read_bytes() == FROM_DEEZER
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) is None
    assert back_covers(track) == []


async def test_file_mode_without_a_candidate_cover_moves_the_embedded_cover_to_the_folder(
    client, incoming, library_dir, covers, file_mode
):
    await incoming(embedded=EXISTING)

    response = await accept(client, candidate_id="tags-only")

    assert response.status_code == 200
    assert response.json()["warning"] is None
    assert album_files(library_dir) == {"cover.png", TARGET[-1]}
    assert library_dir.joinpath(*ALBUM, "cover.png").read_bytes() == EXISTING
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None


async def test_file_mode_falls_back_to_the_embedded_cover_when_the_download_fails(
    client, incoming, library_dir, covers, file_mode
):
    served, _ = covers
    served.clear()
    await incoming(embedded=EXISTING)

    response = await accept(client)

    assert response.status_code == 200
    assert library_dir.joinpath(*ALBUM, "cover.png").read_bytes() == EXISTING
    assert read_front_cover(library_dir.joinpath(*TARGET)) is None
    assert "The embedded cover became the folder cover" in response.json()["warning"]


async def test_file_mode_with_no_art_anywhere_accepts_without_a_cover(
    client, incoming, library_dir, covers, file_mode
):
    await incoming()

    response = await accept(client, candidate_id="tags-only")

    assert response.status_code == 200
    assert response.json()["warning"] is None
    assert album_files(library_dir) == {TARGET[-1]}


async def test_file_mode_with_a_failed_download_and_no_embedded_cover_warns(
    client, incoming, library_dir, covers, file_mode
):
    served, _ = covers
    served.clear()
    await incoming()

    response = await accept(client)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert album_files(library_dir) == {TARGET[-1]}
    assert "Accepted without a cover" in response.json()["warning"]
    assert "404" not in response.json()["warning"]


async def test_file_mode_never_clears_embedded_art_it_could_not_put_in_the_folder(
    client, incoming, library_dir, covers, file_mode
):
    # A directory squatting on cover.png: the Folder cover can't be written there.
    library_dir.joinpath(*ALBUM, "cover.png").mkdir(parents=True)
    source = await incoming(embedded=EXISTING)
    add_back_cover(source, BACK)

    response = await accept(client, candidate_id="tags-only")

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    track = library_dir.joinpath(*TARGET)
    assert read_front_cover(track) == CoverImage.from_bytes(EXISTING)
    assert back_covers(track) == [BACK]
    # Plain words only: the error and the path stay in the log (CODING_STANDARDS.md).
    assert response.json()["warning"] == (
        "Couldn't write the folder cover. The embedded cover was kept."
    )


async def test_embedded_mode_never_touches_a_folder_cover(client, incoming, library_dir, covers):
    album = library_dir.joinpath(*ALBUM)
    album.mkdir(parents=True)
    (album / "cover.jpg").write_bytes(FOLDER)
    await incoming()

    response = await accept(client)

    assert response.status_code == 200
    assert (album / "cover.jpg").read_bytes() == FOLDER
    assert read_front_cover(library_dir.joinpath(*TARGET)) == CoverImage.from_bytes(FROM_ITUNES)


# --- The album's current Folder cover --------------------------------------------------------


async def test_a_candidates_album_folder_cover_is_listed_and_served(
    client, incoming, library_dir, covers, maker, monkeypatch, audio_file
):
    # The Library's Doolittle sits in a folder the layout template wouldn't give; its cover
    # is still the one the Candidate's Existing album shows.
    monkeypatch.setattr(library_scan, "async_session", maker)
    album = library_dir / "Pixies" / "Doolittle (1989)"
    debaser = audio_file("mp3", album / "01 - Debaser.mp3")
    write_tags(debaser, TrackTags(title="Debaser", artist="Pixies", album="Doolittle"))
    await register_file(debaser)
    (album / "Front.jpg").write_bytes(FOLDER)
    await incoming()

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/folder-cover?candidate_id=deezer")

    assert listed[0]["candidates"][1]["folder_cover"] == "Front.jpg"
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == FOLDER


async def test_a_new_album_or_one_without_a_cover_file_has_no_folder_cover(
    client, incoming, library_dir, covers
):
    await incoming()

    listed = (await client.get("/api/importer/pending")).json()
    response = await client.get("/api/importer/pending/p1/folder-cover?candidate_id=itunes")

    assert listed[0]["candidates"][0]["folder_cover"] is None
    assert response.status_code == 404

    library_dir.joinpath(*ALBUM).mkdir(parents=True)
    listed = (await client.get("/api/importer/pending")).json()
    assert listed[0]["candidates"][0]["folder_cover"] is None


async def test_file_mode_keeps_a_back_cover_when_there_is_no_cover_to_put_in_the_folder(
    client, incoming, library_dir, covers, file_mode
):
    # Only a back cover and no Candidate cover: there was art, and none of it reached the folder.
    source = await incoming()
    add_back_cover(source, BACK)

    response = await accept(client, candidate_id="tags-only")

    assert response.status_code == 200
    assert album_files(library_dir) == {TARGET[-1]}
    assert back_covers(library_dir.joinpath(*TARGET)) == [BACK]


async def test_an_incoming_track_lists_any_embedded_picture_not_just_its_cover(
    client, incoming, covers
):
    source = await incoming()
    add_back_cover(source, BACK)

    listed = (await client.get("/api/importer/pending")).json()

    assert listed[0]["has_embedded_cover"] is False
    assert listed[0]["has_embedded_pictures"] is True


async def test_a_failed_move_leaves_no_folder_cover_behind(
    client, incoming, library_dir, covers, file_mode
):
    # A non-empty folder squatting on the track's library path: the move into the library fails.
    squatter = library_dir.joinpath(*TARGET)
    squatter.mkdir(parents=True)
    (squatter / "keep").write_bytes(b"x")
    source = await incoming(embedded=EXISTING)

    with pytest.raises(OSError):
        await client.post(
            "/api/importer/pending/p1/accept", json={"candidate_id": "itunes", "force": True}
        )

    assert album_files(library_dir) == {TARGET[-1]}
    assert read_front_cover(source) == CoverImage.from_bytes(EXISTING)


async def test_an_embedded_cover_that_is_not_jpeg_or_png_is_flagged(client, incoming, covers):
    source = await incoming()
    write_front_cover(source, CoverImage(b"GIF89a an old gif", "image/gif"))

    listed = (await client.get("/api/importer/pending")).json()

    assert listed[0]["has_embedded_cover"] is True
    assert listed[0]["embedded_cover_is_jpeg_or_png"] is False


async def test_the_folder_cover_follows_manual_edit_tags_to_the_real_album_folder(
    client, incoming, library_dir, covers
):
    # The Candidate says Doolittle, but the user typed Surfer Rosa: that's where Accept goes.
    other = library_dir / "Pixies" / "Surfer Rosa"
    other.mkdir(parents=True)
    (other / "cover.jpg").write_bytes(FOLDER)
    await incoming()
    override = {"album": "Surfer Rosa"}

    target = await client.post(
        "/api/importer/pending/p1/library-target",
        json={"candidate_id": "itunes", "tags_override": override},
    )
    served = await client.get(
        "/api/importer/pending/p1/folder-cover",
        params={"candidate_id": "itunes", "tags": json.dumps(override)},
    )

    assert target.json()["folder_cover"] == "cover.jpg"
    assert served.status_code == 200
    assert served.content == FOLDER
