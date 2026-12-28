"""Cover search: album covers found by searching iTunes, Deezer and the Cover Art Archive (through
a MusicBrainz release search), for the Change cover modal (the importer's and the Library's),
and Discogs when a Discogs personal access token is set (`settings.discogs_token`,
BEARS_DISCOGS_TOKEN). The others need no key; without the token Discogs isn't asked at all, so
nothing in an answer names it.

Each source asks its own service; `cover_search` asks them all at once. A source that fails is
named in the answer's `failed` list instead of failing the search, so one service being down
never hides the others' results.

Which sources are asked is read through `get_cover_search_sources()` and replaceable with
`set_cover_search_sources()` (tests and the browser smoke check swap in offline fakes that way).
The thin HTTP clients stay in `bears.core.metadata_apis`; each source takes its client as a
constructor argument."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence

from pydantic import BaseModel

from bears.config import settings
from bears.core import http
from bears.core.metadata_apis import coverartarchive
from bears.core.metadata_apis import deezer as deezer_api
from bears.core.metadata_apis import discogs as discogs_api
from bears.core.metadata_apis import itunes as itunes_api
from bears.core.metadata_apis import musicbrainz as musicbrainz_api

logger = logging.getLogger(__name__)


class CoverSearchResult(BaseModel):
    """One album cover a cover search found. `source` names where it came from ("itunes",
    "deezer", "coverartarchive", "discogs") and becomes the picked cover's source. `page_url`
    is the release's own page at the source, where the source's terms want its data credited
    with a link (Discogs: "Data provided by Discogs" on each tile, launch 07)."""

    source: str
    url: str
    artist: str | None = None
    album: str | None = None
    page_url: str | None = None


class CoverSearchOut(BaseModel):
    results: list[CoverSearchResult]
    # The names of the cover search sources that failed, so the modal can say so.
    failed: list[str]


# Covers per source: each tile loads a full-size image, so a handful each is plenty.
RESULTS_PER_SOURCE = 8


class CoverSearchSource:
    """Override `_search`; it may raise, which `cover_search` reports as this source failing."""

    name = "cover search source"

    async def search(self, query: str, limit: int) -> list[CoverSearchResult]:
        return (await self._search(query, limit))[:limit]

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        return []


class ItunesCoverSearch(CoverSearchSource):
    name = "iTunes"

    def __init__(self, fetch: Callable[[str, str], Awaitable[dict]] = itunes_api.search) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        response = await self._fetch(query, "album")
        results = []
        for item in response.get("results") or []:
            url = itunes_api.high_res_artwork_url(item.get("artworkUrl100"))
            if url:
                results.append(
                    CoverSearchResult(
                        source="itunes",
                        url=url,
                        artist=item.get("artistName"),
                        album=item.get("collectionName"),
                    )
                )
        return results


class DeezerCoverSearch(CoverSearchSource):
    name = "Deezer"

    def __init__(self, fetch: Callable[[str], Awaitable[dict]] = deezer_api.search_album) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        response = await self._fetch(query)
        results = []
        for item in response.get("data") or []:
            url = item.get("cover_xl") or item.get("cover_big")
            if url:
                results.append(
                    CoverSearchResult(
                        source="deezer",
                        url=url,
                        artist=(item.get("artist") or {}).get("name"),
                        album=item.get("title"),
                    )
                )
        return results


class CoverArtArchiveCoverSearch(CoverSearchSource):
    """Searches MusicBrainz releases, then points at the Cover Art Archive's front cover. A
    search turns up every edition of an album, so each release group gives one cover (the
    archive's pick for the group); the image may still not exist, which the tile shows."""

    name = "Cover Art Archive"

    def __init__(
        self, fetch: Callable[[str, int], Awaitable[dict]] = musicbrainz_api.search_releases
    ) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        # Ask for extra releases: several editions collapse into one cover.
        response = await self._fetch(query, limit * 3)
        results = []
        seen: set[str] = set()
        for release in response.get("releases") or []:
            group_id = (release.get("release-group") or {}).get("id")
            url = coverartarchive.release_group_front_cover_url(
                group_id
            ) or coverartarchive.front_cover_url(release.get("id"))
            if not url or url in seen:
                continue
            seen.add(url)
            credit = release.get("artist-credit") or []
            results.append(
                CoverSearchResult(
                    source="coverartarchive",
                    url=url,
                    artist=credit[0].get("name") if credit else None,
                    album=release.get("title"),
                )
            )
        return results


class DiscogsCoverSearch(CoverSearchSource):
    """Searches Discogs releases (needs `settings.discogs_token`; `default_cover_search_sources`
    leaves this source out without one). One request per search: the result's `cover_image` is
    the full-size image, so no per-release lookup is needed. A release with no image has an empty
    `cover_image` or Discogs' placeholder (`spacer.gif`) and gives no cover."""

    name = "Discogs"

    def __init__(
        self, fetch: Callable[[str, int], Awaitable[dict]] = discogs_api.search_releases
    ) -> None:
        self._fetch = fetch

    async def _search(self, query: str, limit: int) -> list[CoverSearchResult]:
        # Ask for extra results: some have no image.
        response = await self._fetch(query, limit * 2)
        results = []
        for item in response.get("results") or []:
            url = item.get("cover_image")
            if not url or discogs_api.is_placeholder_image(url):
                continue
            artist, album = discogs_api.split_title(item.get("title") or "")
            results.append(
                CoverSearchResult(
                    source="discogs",
                    url=url,
                    artist=artist,
                    album=album,
                    page_url=discogs_api.release_page_url(item.get("uri")),
                )
            )
        return results


async def cover_search(query: str, limit: int = RESULTS_PER_SOURCE) -> CoverSearchOut:
    """Every source's results, in source order; the sources that failed are named in `failed`."""
    query = query.strip()
    if not query:
        return CoverSearchOut(results=[], failed=[])
    sources = get_cover_search_sources()
    answers = await asyncio.gather(
        *(source.search(query, limit) for source in sources), return_exceptions=True
    )
    results: list[CoverSearchResult] = []
    failed: list[str] = []
    for source, answer in zip(sources, answers, strict=True):
        if isinstance(answer, BaseException):
            logger.warning("%s cover search failed: %s", source.name, http.describe_error(answer))
            failed.append(source.name)
        else:
            results.extend(answer)
    return CoverSearchOut(results=results, failed=failed)


_active: Sequence[CoverSearchSource] | None = None


def default_cover_search_sources() -> Sequence[CoverSearchSource]:
    sources: list[CoverSearchSource] = [
        ItunesCoverSearch(),
        DeezerCoverSearch(),
        CoverArtArchiveCoverSearch(),
    ]
    # Discogs answers nothing without a token, so without one it isn't asked at all.
    if settings.discogs_token:
        sources.append(DiscogsCoverSearch())
    return sources


def get_cover_search_sources() -> Sequence[CoverSearchSource]:
    return _active if _active is not None else default_cover_search_sources()


def set_cover_search_sources(sources: Sequence[CoverSearchSource] | None) -> None:
    """Replace the sources a cover search asks; None restores the real ones."""
    global _active
    _active = sources
