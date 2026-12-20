# 03: Cheaper parallel builds with /implement-spec

**Status:** resolved (2026-12-20)

**Blocked by:** None

From the Library build's retro (2026-12-19). Implementers reached 140k–350k tokens each and the
build hit the usage limit twice. Write these down where a future `/implement-spec` run in this
repo reads them (a short `docs/agents/implement-spec.md` with a pointer from CLAUDE.md "Agent
skills"):
- Implementers merge the integration branch once, at the end; the orchestrator doesn't send
  "the tip moved" messages. A merge that can't fast-forward goes to a merger agent.
- For a multi-ticket spec, run the exploration pass first and save its notes outside the repo;
  each implementer also leaves `notes/<NN>.md` (decisions, what later tickets must know), which
  the others read before starting.
- Wait for a background commit through its completion notification (a `pgrep -f` on the commit
  message matches its own command line and never ends).
- Commits are SSH-signed and may wait on the user: commit in the background.
