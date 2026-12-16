"""A fake Candidate source for tests: returns the Candidates it was given, reports the matching
steps it was given, and can park mid-operation so a test can look at the Incoming track while
matching is in flight. Test-only — production code never imports this."""

import asyncio
from collections.abc import Sequence
from pathlib import Path

from bears.modules.importer.candidate_sources import CandidateSource, StepCallback
from bears.modules.importer.schemas import TrackCandidate


class FakeCandidateSource(CandidateSource):
    def __init__(
        self,
        name: str = "fake",
        *,
        search_results: Sequence[TrackCandidate] = (),
        identify_results: Sequence[TrackCandidate] = (),
        steps: Sequence[str] = (),
        fail: bool = False,
        hold: bool = False,
    ) -> None:
        self.name = name
        self.search_results = list(search_results)
        self.identify_results = list(identify_results)
        self.steps = list(steps)
        self.fail = fail
        self.queries: list[str] = []
        self.paths: list[Path] = []
        # `entered` is set once the steps are reported; with hold=True the operation then waits
        # for the test to set `release`.
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        if not hold:
            self.release.set()

    async def _run(
        self, on_step: StepCallback, results: list[TrackCandidate]
    ) -> list[TrackCandidate]:
        for step in self.steps:
            await on_step(step)
        self.entered.set()
        await self.release.wait()
        if self.fail:
            raise RuntimeError(f"{self.name} is down")
        return list(results)

    async def _search(self, query: str, limit: int, on_step: StepCallback) -> list[TrackCandidate]:
        self.queries.append(query)
        return (await self._run(on_step, self.search_results))[:limit]

    async def _identify(self, path: Path, on_step: StepCallback) -> list[TrackCandidate]:
        self.paths.append(path)
        return await self._run(on_step, self.identify_results)
