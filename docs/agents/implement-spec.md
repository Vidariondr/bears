# /implement-spec in this repo

The Library build (22 tickets, `docs/specs/library.md`) ran parallel implementers that reached
140k–350k tokens each and hit the usage limit twice. Run it more cheaply:

- **One merge, at the end.** Each implementer merges the integration branch into its own once,
  when its ticket is done: just before its own commit (`git stash`, `git merge <integration>`,
  `git stash pop`, then the one commit), so a single hook run checks the merged result. A
  merge after the commit runs the whole hook again: album-review's tickets each paid two runs,
  about 10 minutes apiece with three side by side. Only a tip that moves during that hook needs
  a second merge. The orchestrator doesn't send "the tip moved" messages. A merge that
  can't fast-forward goes to a separate merger agent, not back to the implementer. A
  fast-forward is the orchestrator's own one-liner (`git fetch . <sha>:<branch>` refuses a bare
  sha): `git merge-base --is-ancestor <integration> <sha> && git update-ref
  refs/heads/<integration> <sha> <old-tip>`. Afterwards `git branch -d` calls the implementer
  branches unmerged (it checks against `main`): check each with `merge-base --is-ancestor`
  against the integration branch, then `git branch -D`.
- **Spawn from the main checkout.** A worktree branches from the orchestrator's current
  checkout, and after an implementer finishes the harness may move the orchestrator into that
  implementer's worktree: discovery-search's 03 and 04 then started on 01's commit and had to
  reset. Before each spawn, `cd` back to the main checkout (`git rev-parse --show-toplevel` is
  the repo root, not `.claude/worktrees/…`).
- **Explore once, share notes.** For a spec with several tickets, run one exploration pass first
  and save its notes outside the repo (the scratchpad); implementers read them instead of each
  exploring again. The pass is a `general-purpose` agent, which writes its own notes file: the
  read-only `Explore` agent can only return them, and Discovery's orchestrator spent thousands of
  tokens re-typing 300 lines of notes into the scratchpad. Each implementer also leaves `notes/<NN>.md` (its decisions, what later tickets
  must know), and the others read those before starting.
- **Commit in the background.** Commits are SSH-signed and may wait on a prompt the user has to
  answer. Wait for a background commit through its completion notification, and stop one with
  the task's stop tool. `pgrep -f`/`pkill -f` with a pattern from the command match their own
  command line: `pgrep` never ends, `pkill` kills its own shell. An implementer is done when its
  commit has landed with the hook passed: it waits for that notification and reports the hash.
  Discovery-search's 01 reported mid-hook, and the orchestrator had to watch its `git commit`
  process instead; every implementer prompt says so.
- **Pausing a run.** Stop each running agent with the task's stop tool; its worktree keeps the
  uncommitted work, and a later SendMessage to the same agent resumes it with its context
  (album-review paused 04–06 overnight this way). Before stopping, save a project memory with
  the integration tip and each ticket's worktree: the scratchpad notes are lost on a reboot.
- **Worktrees are locked and have no `.env`.** Remove a finished implementer's worktree with
  `git worktree unlock <path>` first; `git worktree remove --force` alone refuses. Live tests in
  a worktree skip without saying why, so point an implementer that needs a credential at the
  main checkout's `.env` (issue 12 needed the Discogs token).
- **Merge commits are checked.** `.githooks/pre-merge-commit` runs the pre-commit checks on a merge
  that commits on its own, so there's no need to run ruff/pytest/frontend/smoke by hand after it.
- **Some tickets can't run side by side.** Start the second only after the first is merged:
  - Two tickets that each add an Alembic migration: both would chain onto the same head. The
    second chains onto the first's revision, named in the first's `notes/<NN>.md`.
  - Smoke checks in one `checks_<module>.py` share the fake data and run in the order
    `smoke/__main__.py` lists them. A check that changes the fakes (opens, hides, deletes,
    requests) puts them back at its end, or runs last and says so in its notes.

  Tickets that only both add a smoke check, an endpoint, or a section of one page can still run
  side by side. Their merge conflicts in `smoke/__main__.py`, `checks_<module>.py` and the module's
  `router.py`; give the merge straight to a merger agent with "keep both sides". Discovery
  slice 1 had two such merges out of five.
- **A merger resolves conflicts with Edit**, and greps the files for `<<<<<<<` before
  committing. A one-off script runs through `nix develop --quiet -c`: agent shells have no
  `python3` or `jq`. The audio editor's ticket 04 merge ran a `python3` fix that never started,
  and only the hook caught the markers it left.
