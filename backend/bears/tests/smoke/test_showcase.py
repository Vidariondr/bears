"""The README screenshots' fakes: everything is answered offline, from made-up data."""

import httpx

from bears.tests.smoke import showcase


def _get(url: str, **params: str) -> httpx.Response:
    return showcase.reply(httpx.Request("GET", url, params=params))


def test_the_album_search_finds_the_incoming_album_release():
    found = _get("https://musicbrainz.org/ws/2/release", query='release:"Fieldnotes"').json()
    assert [(r["title"], r["artist-credit"][0]["name"]) for r in found["releases"]] == [
        ("Fieldnotes", "Wren Hollow")
    ]


def test_a_library_release_lists_its_missing_track_after_its_files():
    album = next(a for a in showcase.LIBRARY if a.title == "Paper Lanterns")
    release = _get(f"https://musicbrainz.org/ws/2/release/{album.mbid}").json()
    titles = [t["title"] for t in release["media"][0]["tracks"]]
    assert titles == [
        "Paper Lanterns",
        "Winter Coat",
        "Letters to Nobody",
        "Small Hours",
        "Moth Season",
    ]


def test_listenbrainz_lists_the_showcase_users_playlists():
    url = f"https://api.listenbrainz.org/1/user/{showcase.USERNAME}/playlists/createdfor"
    assert _get(url).json()["playlist_count"] == 5


def test_nothing_else_leaves_the_machine():
    assert _get("https://example.com/anything").status_code == 404


def test_a_cover_is_a_png_of_its_size():
    png = showcase.cover_png((0x10, 0x20, 0x30), 40)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert int.from_bytes(png[16:20]) == 40 and int.from_bytes(png[20:24]) == 40
