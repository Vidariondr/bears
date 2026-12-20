---
name: issues
description: Show the open .scratch issues grouped by what can be built now, what's blocked, and what needs the user, with a suggested build order.
disable-model-invocation: true
---

# Issues

1. Run `scripts/issues` (open issues: path | status | open blockers | title; `--all` adds closed
   ones). Its output is the whole source: read an issue file only to settle an order question
   step 2 can't answer from titles.
2. Reply with these groups, one line per issue (`folder NN: title`), leaving out empty groups:
   - **Ready now**: `ready-for-agent` and no open blockers, in a suggested build order. Order by
     unblocking first (an issue others are blocked by), then issues that touch the same area back
     to back, so a later one builds on the earlier. Give the reason for the order in one line.
   - **Blocked**: `ready-for-agent` with open blockers; name them.
   - **Needs you**: `needs-triage`, `needs-info`, `ready-for-human`.
   - **Tidy-ups**: every "stale Blocked by line" the script flags (the line names only closed
     issues; fix it at the issue's next triage).

Done when every line of the script's output sits in exactly one group.
