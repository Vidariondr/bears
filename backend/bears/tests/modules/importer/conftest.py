from collections.abc import Sequence

import pytest

from bears.modules.importer.candidate_sources import (
    CandidateSource,
    CandidateSources,
    set_candidate_sources,
)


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
