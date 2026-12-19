from collections.abc import Sequence

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.library import scan as library_scan
from bears.modules.importer.candidate_sources import (
    CandidateSource,
    CandidateSources,
    set_candidate_sources,
)
from bears.modules.importer.cover_search import set_cover_search_sources


@pytest.fixture(autouse=True)
def candidate_sources():
    """Importer tests never reach a real Candidate source: by default there are none. Call the
    fixture to choose the sources each use asks; the real ones come back after the test."""

    def _use(
        identify: Sequence[CandidateSource] = (),
        match_search: Sequence[CandidateSource] = (),
        manual_search: Sequence[CandidateSource] = (),
    ) -> None:
        set_candidate_sources(CandidateSources(identify, match_search, manual_search))

    _use()
    yield _use
    set_candidate_sources(None)


@pytest.fixture(autouse=True)
async def _library_db_of_its_own(tmp_path, monkeypatch):
    """Accept registers its track in the Library (`bears.core.library.register_file`), which
    opens its own sessions. Unless a test shares its DB with it (test_accept_registers_in_
    library_http.py patches the same attribute), those go to a throwaway file DB with no
    tables, never to `settings.db_path`: the register fails, and that is only logged."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'library-only.db'}")
    monkeypatch.setattr(
        library_scan, "async_session", async_sessionmaker(engine, expire_on_commit=False)
    )
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
def _no_cover_search():
    """Nor a real cover search source: a cover search asks none unless a test picks some."""
    set_cover_search_sources(())
    yield
    set_cover_search_sources(None)
