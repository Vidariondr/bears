"""The smoke check's launcher: the real Bears app with the fake Candidate sources swapped in.

Cover downloads go to the fakes' `fetch_cover`, and cover search to the fake cover search
sources, the same way. MusicBrainz and Deezer (Find Release) and ListenBrainz (Discovery) are
answered at the HTTP transport by `fake_releases.py`, which lets every other request through.
Cover search results have to be http links, so this launcher also serves their images itself, at
`SEARCH_COVERS_PATH`, Discovery's Cover Art Archive images at `fake_listenbrainz.COVERS_PATH`,
and the fake Deezer previews (a tone generated at startup) at `fake_listenbrainz.PREVIEWS_PATH`.

Run as its own process (`python -m bears.tests.smoke.server <port>`) by `bears.tests.smoke`,
which sets the BEARS_* env vars first: `bears.config` reads them once, at import. Production
code knows nothing about this; the swap goes through the importer's replaceable source list.

`scripts/manual-env --offline` runs it in the container too, with `--host 0.0.0.0` and the
`--public-url` the browser reaches it at (the port is mapped), for the cover search links.
"""

import argparse
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
import uvicorn
from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.routing import APIRoute

from bears import main as bears_main
from bears.config import Settings
from bears.core import http
from bears.core.cover_search import set_cover_search_sources
from bears.core.covers import set_cover_fetcher
from bears.core.library.download_requests import DOWNLOAD_JOB
from bears.core.metadata_apis import coverartarchive
from bears.main import app
from bears.modules.importer.candidate_sources import CandidateSources, set_candidate_sources
from bears.tests.smoke import fake_listenbrainz, scenario
from bears.tests.smoke.fake_releases import release_transport
from bears.tests.smoke.fake_sources import (
    SEARCH_COVERS,
    SEARCH_COVERS_PATH,
    fetch_cover,
    smoke_candidate_sources,
    smoke_cover_search_sources,
)


async def _fake_download(payload: dict) -> None:
    """The downloader isn't built: a stand-in `download.request` handler, so the Library offers
    Redownload and Find download, and Discovery's Playlist pages offer picking tracks. Requests
    it takes stay "requested"."""


async def _search_cover(name: str) -> Response:
    if name not in SEARCH_COVERS:
        raise HTTPException(status_code=404)
    return Response(content=SEARCH_COVERS[name], media_type="image/png")


async def _archive_cover(release: str, name: str) -> Response:
    """The fake Cover Art Archive: any image of any release, so Discovery's covers load."""
    return Response(content=SEARCH_COVERS["archive.png"], media_type="image/png")


def _deezer_previews(tone: Path):
    async def preview(name: str) -> FileResponse:
        """The fake Deezer preview: the same generated tone for every track."""
        return FileResponse(tone, media_type="audio/mpeg")

    return preview


def _check_then_drop_navidrome(config: Settings) -> None:
    """The app's start check, passed with the smoke check's Navidrome settings (Bears refuses
    to start without them); then no Navidrome, as the smoke check has none to answer: with a
    user name set, Library edits would wait on its rescan forever."""
    _real_enforce_environment(config)
    config.navidrome_username = ""


_real_enforce_environment = bears_main.enforce_environment


def main(
    candidate_sources: CandidateSources | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    archive_cover: Callable[[str, str], Awaitable[Response]] = _archive_cover,
) -> None:
    """Runs the app with the smoke check's fakes; the README screenshots (`showcase_server.py`)
    pass their own Candidate sources, HTTP answers and Cover Art Archive images instead."""
    bears_main.enforce_environment = _check_then_drop_navidrome
    parser = argparse.ArgumentParser()
    parser.add_argument("port", type=int)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--public-url")
    args = parser.parse_args()
    set_candidate_sources(candidate_sources or smoke_candidate_sources())
    set_cover_search_sources(
        smoke_cover_search_sources(args.public_url or f"http://127.0.0.1:{args.port}")
    )
    set_cover_fetcher(fetch_cover)
    public_url = args.public_url or f"http://127.0.0.1:{args.port}"
    # Only Discovery shows archive images in the browser here (the importer's Candidate and
    # cover search sources are fakes), so pointing the archive at this server touches nothing else.
    coverartarchive.COVER_ART_ARCHIVE_BASE_URL = f"{public_url}{fake_listenbrainz.COVERS_PATH}"
    app.state.job_queue.register(DOWNLOAD_JOB, _fake_download)
    http.set_transport(transport or release_transport())
    # Ahead of the frontend's catch-all mount at "/", which would otherwise answer first.
    app.router.routes.insert(0, APIRoute(f"{SEARCH_COVERS_PATH}{{name}}", _search_cover))
    app.router.routes.insert(
        0, APIRoute(f"{fake_listenbrainz.COVERS_PATH}/release/{{release}}/{{name}}", archive_cover)
    )
    fake_listenbrainz.PUBLIC_URL = public_url
    with tempfile.TemporaryDirectory(prefix="bears-smoke-previews-") as previews:
        tone = Path(previews) / "preview.mp3"
        scenario.make_track(scenario.Track(tone.name, 660), tone)
        app.router.routes.insert(
            0,
            APIRoute(f"{fake_listenbrainz.PREVIEWS_PATH}/{{name}}", _deezer_previews(tone)),
        )
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
