"""Cover search (`GET /api/importer/cover-search`): every cover search source is asked, and one
failing never hides the others' results."""

import pytest

from bears.core.cover_search import CoverSearchSource, set_cover_search_sources
from bears.modules.importer.schemas import CoverSearchResult
from bears.tests.modules.importer.covers.scene import FROM_DEEZER


class _Fixed(CoverSearchSource):
    def __init__(self, name: str, results: list[CoverSearchResult]) -> None:
        self.name = name
        self._results = results
        self.queries: list[str] = []

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        self.queries.append(query)
        return self._results


class _Down(CoverSearchSource):
    name = "Deezer"

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        raise RuntimeError("network down")


def _result(source: str, url: str) -> CoverSearchResult:
    return CoverSearchResult(source=source, url=url, artist="Pixies", album="Doolittle")


@pytest.fixture
def sources():
    def _use(*chosen: CoverSearchSource) -> None:
        set_cover_search_sources(chosen)

    yield _use
    set_cover_search_sources(None)


async def test_search_lists_every_sources_results_and_names_the_ones_that_failed(client, sources):
    itunes = _Fixed("iTunes", [_result("itunes", "https://covers.test/a.jpg")])
    caa = _Fixed(
        "Cover Art Archive",
        [
            _result("coverartarchive", "https://covers.test/b.jpg"),
            _result("coverartarchive", "https://covers.test/c.jpg"),
        ],
    )
    sources(itunes, _Down(), caa)

    response = await client.get("/api/importer/cover-search", params={"q": "Pixies Doolittle"})

    assert response.status_code == 200
    body = response.json()
    assert [r["url"] for r in body["results"]] == [
        "https://covers.test/a.jpg",
        "https://covers.test/b.jpg",
        "https://covers.test/c.jpg",
    ]
    assert body["results"][0] == {
        "source": "itunes",
        "url": "https://covers.test/a.jpg",
        "artist": "Pixies",
        "album": "Doolittle",
        "page_url": None,
    }
    assert body["failed"] == ["Deezer"]
    assert itunes.queries == caa.queries == ["Pixies Doolittle"]


async def test_a_blank_query_asks_no_source(client, sources):
    itunes = _Fixed("iTunes", [_result("itunes", "https://covers.test/a.jpg")])
    sources(itunes)

    response = await client.get("/api/importer/cover-search", params={"q": "   "})

    assert response.status_code == 200
    assert response.json() == {"results": [], "failed": []}
    assert itunes.queries == []


async def test_picking_a_search_result_makes_it_the_chosen_cover(client, sources, incoming, covers):
    sources(_Fixed("Deezer", [_result("deezer", "https://covers.test/deezer.jpg")]))
    await incoming()
    found = (await client.get("/api/importer/cover-search", params={"q": "Pixies"})).json()
    pick = found["results"][0]

    response = await client.put(
        "/api/importer/pending/p1/chosen-cover",
        json={"kind": "url", "url": pick["url"], "source": pick["source"]},
    )

    assert response.status_code == 200
    assert response.json()["chosen_cover"] == {
        "source": "deezer",
        "url": "https://covers.test/deezer.jpg",
    }
    served = await client.get("/api/importer/pending/p1/chosen-cover")
    assert served.content == FROM_DEEZER
