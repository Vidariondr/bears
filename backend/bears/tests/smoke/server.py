"""The smoke check's launcher: the real Bears app with the fake Candidate sources swapped in.

Cover downloads go to the fakes' `fetch_cover` the same way.

Run as its own process (`python -m bears.tests.smoke.server <port>`) by `bears.tests.smoke`,
which sets the BEARS_* env vars first: `bears.config` reads them once, at import. Production
code knows nothing about this; the swap goes through the importer's replaceable source list.
"""

import sys

import uvicorn

from bears.core.covers import set_cover_fetcher
from bears.main import app
from bears.modules.importer.candidate_sources import set_candidate_sources
from bears.tests.smoke.fake_sources import fetch_cover, smoke_candidate_sources


def main() -> None:
    set_candidate_sources(smoke_candidate_sources())
    set_cover_fetcher(fetch_cover)
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")


if __name__ == "__main__":
    main()
