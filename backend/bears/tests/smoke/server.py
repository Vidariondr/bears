"""The smoke check's launcher: the real Bears app with the fake Candidate sources swapped in.

Cover downloads go to the fakes' `fetch_cover`, and cover search to the fake cover search
sources, the same way. Cover search results have to be http links, so this launcher also serves
their images itself, at `SEARCH_COVERS_PATH`.

Run as its own process (`python -m bears.tests.smoke.server <port>`) by `bears.tests.smoke`,
which sets the BEARS_* env vars first: `bears.config` reads them once, at import. Production
code knows nothing about this; the swap goes through the importer's replaceable source list.
"""

import sys

import uvicorn
from fastapi import HTTPException
from fastapi.responses import Response
from fastapi.routing import APIRoute

from bears.core.covers import set_cover_fetcher
from bears.main import app
from bears.modules.importer.candidate_sources import set_candidate_sources
from bears.modules.importer.cover_search import set_cover_search_sources
from bears.tests.smoke.fake_sources import (
    SEARCH_COVERS,
    SEARCH_COVERS_PATH,
    fetch_cover,
    smoke_candidate_sources,
    smoke_cover_search_sources,
)


async def _search_cover(name: str) -> Response:
    if name not in SEARCH_COVERS:
        raise HTTPException(status_code=404)
    return Response(content=SEARCH_COVERS[name], media_type="image/png")


def main() -> None:
    port = int(sys.argv[1])
    set_candidate_sources(smoke_candidate_sources())
    set_cover_search_sources(smoke_cover_search_sources(f"http://127.0.0.1:{port}"))
    set_cover_fetcher(fetch_cover)
    # Ahead of the frontend's catch-all mount at "/", which would otherwise answer first.
    app.router.routes.insert(0, APIRoute(f"{SEARCH_COVERS_PATH}{{name}}", _search_cover))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
