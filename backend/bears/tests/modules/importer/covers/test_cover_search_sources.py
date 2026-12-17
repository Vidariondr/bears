"""Each real cover search source, with only its HTTP reply faked: the JSON → cover mapping, with
the largest image each service offers."""

from bears.modules.importer.cover_search import (
    CoverArtArchiveCoverSearch,
    DeezerCoverSearch,
    ItunesCoverSearch,
)


async def test_itunes_asks_for_albums_and_rewrites_artwork_to_1200px():
    asked: list[tuple[str, str]] = []

    async def _reply(term: str, entity: str) -> dict:
        asked.append((term, entity))
        return {
            "results": [
                {
                    "collectionName": "Doolittle",
                    "artistName": "Pixies",
                    "artworkUrl100": "https://example/image/thumb/abc/100x100bb.jpg",
                },
                {"collectionName": "No Artwork", "artistName": "Pixies"},
            ]
        }

    results = await ItunesCoverSearch(fetch=_reply).search("Pixies Doolittle", 8)

    assert asked == [("Pixies Doolittle", "album")]
    assert [(r.source, r.url, r.artist, r.album) for r in results] == [
        ("itunes", "https://example/image/thumb/abc/1200x1200bb.jpg", "Pixies", "Doolittle")
    ]


async def test_deezer_uses_the_xl_cover():
    async def _reply(query: str) -> dict:
        return {
            "data": [
                {
                    "title": "Doolittle",
                    "artist": {"name": "Pixies"},
                    "cover_medium": "https://deezer.test/250.jpg",
                    "cover_xl": "https://deezer.test/1000.jpg",
                },
                {"title": "Coverless", "artist": {"name": "Pixies"}},
            ]
        }

    results = await DeezerCoverSearch(fetch=_reply).search("Pixies Doolittle", 8)

    assert [(r.source, r.url, r.artist, r.album) for r in results] == [
        ("deezer", "https://deezer.test/1000.jpg", "Pixies", "Doolittle")
    ]


async def test_cover_art_archive_gives_one_cover_per_release_group():
    async def _reply(query: str, limit: int) -> dict:
        return {
            "releases": [
                {
                    "id": "rel-uk",
                    "title": "Doolittle",
                    "artist-credit": [{"name": "Pixies"}],
                    "release-group": {"id": "rg-doolittle"},
                },
                {
                    "id": "rel-us",
                    "title": "Doolittle",
                    "artist-credit": [{"name": "Pixies"}],
                    "release-group": {"id": "rg-doolittle"},
                },
                {"id": "rel-surfer", "title": "Surfer Rosa", "artist-credit": []},
            ]
        }

    results = await CoverArtArchiveCoverSearch(fetch=_reply).search("Pixies Doolittle", 8)

    assert [(r.source, r.url, r.artist, r.album) for r in results] == [
        (
            "coverartarchive",
            "https://coverartarchive.org/release-group/rg-doolittle/front-1200",
            "Pixies",
            "Doolittle",
        ),
        (
            "coverartarchive",
            "https://coverartarchive.org/release/rel-surfer/front-1200",
            None,
            "Surfer Rosa",
        ),
    ]


async def test_results_are_capped_at_the_limit():
    async def _reply(query: str) -> dict:
        return {
            "data": [{"title": f"Album {i}", "cover_xl": f"https://d/{i}.jpg"} for i in range(5)]
        }

    results = await DeezerCoverSearch(fetch=_reply).search("x", 2)

    assert [r.album for r in results] == ["Album 0", "Album 1"]
