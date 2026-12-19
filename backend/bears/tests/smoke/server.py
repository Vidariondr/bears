"""The smoke check's launcher: the real Bears app with the fake Candidate sources swapped in.

Cover downloads go to the fakes' `fetch_cover`, and cover search to the fake cover search
sources, the same way. MusicBrainz and Deezer (Find Release) are answered at the HTTP transport
by `fake_releases.py`, which lets every other request through. Cover search results have to be
http links, so this launcher also serves their images itself, at `SEARCH_COVERS_PATH`.

Run as its own process (`python -m bears.tests.smoke.server <port>`) by `bears.tests.smoke`,
which sets the BEARS_* env vars first: `bears.config` reads them once, at import. Production
code knows nothing about this; the swap goes through the importer's replaceable source list.

`scripts/manual-env --offline` runs it in the container too, with `--host 0.0.0.0` and the
`--public-url` the browser reaches it at (the port is mapped), for the cover search links.
"""

import argparse

import uvicorn
from fastapi import HTTPException
from fastapi.responses import Response
from fastapi.routing import APIRoute

from bears.core import http
from bears.core.cover_search import set_cover_search_sources
from bears.core.covers import set_cover_fetcher
from bears.core.library.download_requests import DOWNLOAD_JOB
from bears.main import app
from bears.modules.importer.candidate_sources import set_candidate_sources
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
    Redownload and Find download. Requests it takes stay "requested"."""


async def _search_cover(name: str) -> Response:
    if name not in SEARCH_COVERS:
        raise HTTPException(status_code=404)
    return Response(content=SEARCH_COVERS[name], media_type="image/png")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("port", type=int)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--public-url")
    args = parser.parse_args()
    set_candidate_sources(smoke_candidate_sources())
    set_cover_search_sources(
        smoke_cover_search_sources(args.public_url or f"http://127.0.0.1:{args.port}")
    )
    set_cover_fetcher(fetch_cover)
    app.state.job_queue.register(DOWNLOAD_JOB, _fake_download)
    http.set_transport(release_transport())
    # Ahead of the frontend's catch-all mount at "/", which would otherwise answer first.
    app.router.routes.insert(0, APIRoute(f"{SEARCH_COVERS_PATH}{{name}}", _search_cover))
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
