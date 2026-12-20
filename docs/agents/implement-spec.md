# /implement-spec in this repo

The Library build (`.scratch/library/`, 22 tickets) ran parallel implementers that reached
140k–350k tokens each and hit the usage limit twice. Run it more cheaply:

- **One merge, at the end.** Each implementer merges the integration branch into its own once,
  when its ticket is done. The orchestrator doesn't send "the tip moved" messages. A merge that
  can't fast-forward goes to a separate merger agent, not back to the implementer.
- **Explore once, share notes.** For a spec with several tickets, run one exploration pass first
  and save its notes outside the repo (the scratchpad); implementers read them instead of each
  exploring again. Each implementer also leaves `notes/<NN>.md` (its decisions, what later tickets
  must know), and the others read those before starting.
- **Commit in the background.** Commits are SSH-signed and may wait on a prompt the user has to
  answer. Wait for a background commit through its completion notification. Don't poll it with
  `pgrep -f "<commit message>"`: that matches its own command line and never ends.
- **Worktrees are locked and have no `.env`.** Remove a finished implementer's worktree with
  `git worktree unlock <path>` first; `git worktree remove --force` alone refuses. Live tests in
  a worktree skip without saying why, so point an implementer that needs a credential at the
  main checkout's `.env` (issue 12 needed the Discogs token).
- **Merge commits are checked.** `.githooks/pre-merge-commit` runs the pre-commit checks on a merge
  that commits on its own, so there's no need to run ruff/pytest/frontend/smoke by hand after it.
