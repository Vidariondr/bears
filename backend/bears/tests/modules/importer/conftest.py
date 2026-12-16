from collections.abc import Sequence

import pytest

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
def _no_cover_search():
    """Nor a real cover search source: a cover search asks none unless a test picks some."""
    set_cover_search_sources(())
    yield
    set_cover_search_sources(None)
