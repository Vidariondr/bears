# 12: Downloader tests fail when several hooks run at once

**What's wrong:** some of the downloader's HTTP tests fail on a busy machine, and one fails now
and then even run alone. Seen in the backlog `/implement-spec` run (2026-12-26), with several
pre-commit hooks (pytest + smoke check) running side by side in parallel worktrees:

- `backend/bears/tests/modules/downloader/test_verification_http.py::test_a_stop_right_after_a_file_was_kept_doesnt_keep_it_twice`
  timed out waiting. It also fails about 1 run in 4 to 10 run alone on `backlog-run` (dbb56af),
  so it isn't only load.
- `backend/bears/tests/modules/downloader/test_moving_on_http.py`:
  `::test_a_transfer_that_breaks_off_moves_on`,
  `::test_a_missing_track_requested_again_from_the_library_leaves_finished`,
  `::test_the_fifth_failure_fails_the_request` and
  `::test_try_again_on_the_page_skips_the_files_already_tried` failed with sqlite3
  "database is locked" while several hooks ran at once.

Each retry costs a full hook run, about 14 minutes.

The waits go through `helpers.until` (`backend/bears/tests/modules/downloader/helpers.py:30`,
`timeout: float = 15.0`, "The limit is generous: the supervisor polls in tight fake-clock loops,
slow on a busy machine"). The stop test parks `store.update_attempt` on a never-set
`asyncio.Event` and then restarts a `Supervisor` (`test_verification_http.py:389-405`).
Housekeeping 06 was the same kind of failure in `test_jobs.py` (a 5 s wait), fixed by a longer
limit; "database is locked" points at something else (a write held open while another session
writes, or SQLite's busy timeout), which triage should find before picking a fix.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage
