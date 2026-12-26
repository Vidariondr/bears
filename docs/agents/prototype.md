# Prototypes in this repo

- A prototype lives on its own `prototype/<feature>` branch, never in `main`. The spec it fed
  names the branch and commit (for example `.scratch/discovery-search/spec.md` "Layout"), so the
  branch stays after the spec is built: it's where the variants not picked can still be run.
  Before deleting one, `grep -rn 'prototype/<feature>' .scratch docs` and tell the user what
  names it.
- The floating variant switcher (`?variant=`, arrow keys, hidden in production builds) is kept
  on those branches only. Start from the latest copy:
  `git show 2b720aa:frontend/src/shared/PrototypeSwitcher.tsx`.
- Live third-party data in a UI prototype: a Vite dev proxy entry in `frontend/vite.config.ts`
  (see `2b720aa`, `/deezer-proto`), so the browser avoids CORS; fake whatever writes (Download
  requests, Library state) in memory.
