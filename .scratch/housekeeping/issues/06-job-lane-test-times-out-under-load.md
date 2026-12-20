# 06: The job-lane test times out when several hooks run at once

**What's wrong:** `backend/bears/tests/core/test_jobs.py::test_a_long_job_in_its_own_lane_does_not_delay_a_queued_job`
fails when the machine is busy. Its `_wait_for` helper gives up after 5 s
(`async with asyncio.timeout(timeout)`, `timeout: float = 5.0`), and with several pre-commit
hooks (pytest + smoke check) running in parallel worktrees the queued match job doesn't reach
`done` in time. Each failure costs a full hook rerun.

**Blocked by:** None

**Category:** bug

**Status:** ready-for-agent

Seen three times in the backlog `/implement-spec` run (2026-12-20): issue 34's commit, the
merge of issue 36 into `backlog` (`1 failed, 801 passed`), and issue 30's commit. Each passed on
a plain retry; run alone it passed 5 of 5.

## Agent Brief

**Category:** bug
**Summary:** `test_jobs.py`'s waits survive a loaded machine without slowing a passing run.

**Desired behavior:**
- `_wait_for`'s default limit goes up to 30 s. It polls every 10 ms and returns as soon as the
  condition holds, so a passing run is no slower; only a real hang waits the full limit.
- Every test in `test_jobs.py` that uses `_wait_for` keeps its assertions unchanged.

**Acceptance criteria:**
- [ ] `_wait_for`'s default limit is 30 s; `uv run pytest backend/bears/tests/core/test_jobs.py`
      takes no longer than before
- [ ] The full pre-commit hook passes

**Out of scope:**
- Changing the job queue itself
- Other tests' timeouts (file them separately if they show up)
