# Spec: Frontend visual rework

Status: resolved

Supersedes `.scratch/importer-backlog/issues/09-frontend-design-rework.md`, in git history
since the cut (launch 17).

## Problem Statement

Bears looks dated and its colors feel off. The whole app sits on a brown background with brown
text, brown header and brown nav, so nothing stands out. Yellow is used for headings, links and
warnings alike, so it can't serve as an accent. The header logo is an emoji that renders
differently on every OS, and the favicon is still Vite's default purple lightning bolt. There
is no way to choose light or dark mode: the app follows the OS setting and nothing else.

In the importer, the detail panel stretches across the full window, so on a wide monitor the
audio player's seekbar takes up more than half the screen. Accept and Reject sit at the bottom
of a long column (player, Candidate list, tag comparison, Existing album, warnings), so they
scroll out of view whenever a track has many Candidates. Recently handled takes up a full
section of the page, even though it's rarely needed. Incoming list rows are text only, so you
can't tell a row's state at a glance.

## Solution

A visual and layout rework of the whole app, with functionality unchanged.

- Warm-grey backgrounds (near-white in light mode, dark grey in dark mode) with yellow used only
  as the accent. Brown survives only in the logo.
- A System / Light / Dark theme control, remembered per browser.
- A hand-made SVG mark (a brown bear head with yellow headphones) used as the logo and the
  favicon.
- The importer detail panel gets a header band that stays visible while you scroll. It holds
  the cover, title, a compact player and the Accept/Reject buttons. Below it, the detail body
  splits into two columns on wide screens. The page has a maximum width.
- Incoming list rows show a cover thumbnail and a status dot. Recently handled moves into a
  modal.
- The look and feel starts from a "quiet, dense workbench" direction. 2–3 looks are built side
  by side on the real importer, the user picks one, and it is then applied to every page.

## User Stories

1. As a user, I want neutral warm-grey backgrounds instead of brown, so that the app feels
   modern and content stands out.
2. As a user, I want yellow reserved for the things I can act on or have selected (the primary
   button, the selected item, focus rings, the seekbar), so that my eye goes straight to them.
3. As a user, I want body text in a neutral color with good contrast in both themes, so that
   long Candidate lists are easy to read.
4. As a user, I want errors, warnings and successes in consistent colors in both themes, so
   that an "already in your library" warning or a matching error is recognisable at a glance.
5. As a user, I want to choose System, Light or Dark, so that Bears matches my preference
   regardless of my OS setting.
6. As a user, I want my theme choice remembered in this browser, so that I don't have to pick
   it again on every visit.
7. As a user on several devices, I want each browser to keep its own theme choice, so that my
   phone and my desktop can differ.
8. As a user, I want System to be the default, so that nothing changes until I choose.
9. As a user, I want the page not to flash the wrong theme on reload, so that dark mode at
   night isn't interrupted by a white flash.
10. As a user, I want a proper Bears logo (a brown bear head with yellow headphones), so that
    the app has an identity that looks the same everywhere.
11. As a user, I want the browser tab to show the Bears logo, so that I can find the tab among
    many.
12. As a user reviewing an Incoming track, I want the cover, title, player and Accept/Reject to
    stay visible while I scroll through Candidates, so that I never have to scroll back to act.
13. As a user, I want the player to be compact, with a seekbar of sensible width, so that it
    doesn't dominate a wide screen.
14. As a user on a wide screen, I want the Candidate list and the tag comparison side by side,
    so that I can see what a Candidate changes without scrolling.
15. As a user on a narrow window or phone, I want the detail body to stack into one column, so
    that nothing is cut off and the page doesn't scroll sideways.
16. As a user on a very wide monitor, I want the page capped at a comfortable width, so that
    content doesn't stretch edge to edge.
17. As a user, I want every Incoming list row to show a cover thumbnail, so that I can recognise
    tracks visually.
18. As a user, I want every Incoming list row to show a colored status dot (matching, awaiting
    review, error, no match), so that I can see what needs attention without opening each one.
19. As a user, I want Recently handled behind a button that opens a modal, so that it doesn't
    take space on the page I use most.
20. As a user, I want to Undo a Reject from inside the Recently handled modal, so that I can
    still recover a mistaken Reject.
21. As a user, I want the Recently handled modal to close with Esc, the close button or a click
    outside it, so that it behaves like other modals.
22. As a user, I want every existing importer action (select a track, switch Candidate, manual
    search, manual edit, playback, Accept, Replace anyway, Reject, Retry, Rescan) to work exactly
    as before, so that the rework doesn't break my workflow.
23. As a user, I want an empty state with the bear mark when nothing is waiting for review, so
    that an empty importer feels intentional rather than broken.
24. As a user, I want to compare 2–3 looks on my real Incoming tracks before one is chosen, so
    that I pick from what I actually see rather than a mockup.
25. As a user, I want to see a left-sidebar layout and a slim top-bar layout, so that I can
    choose the navigation that suits me.
26. As a user, I want the chosen look applied to Settings and every module page, not just the
    importer, so that the app is consistent.
27. As a self-hoster, I want fonts bundled into the app rather than loaded from Google, so that
    Bears works offline and doesn't contact third parties.
28. As a keyboard user, I want visible focus rings in the accent color, so that I can see where
    focus is.
29. As a future developer, I want components to use named color tokens rather than fixed
    palette classes, so that new modules (like `tag_editor`) get the look for free and a color
    change is a one-line edit.

## Implementation Decisions

- **Named color tokens.** One set of named color tokens is defined once in the global
  stylesheet as Tailwind v4 theme colors, each with a light and a dark value: `surface`,
  `raised`, `fg`, `muted`, `line`, `accent` (plus the text color that goes on top of it),
  `danger`, `warning`, `success`. Components use only these names. The `bear-brown-*` /
  `bear-yellow-*` palette and the per-component `dark:` variants are removed.
- **Warm greys.** The neutrals are close to Tailwind's `stone` scale. No brown in the interface.
- **Theme switching.** The theme is controlled by an attribute on the root element, set to
  `light`, `dark` or absent (follow the OS). The choice is stored in `localStorage`, not in the
  server-side settings store, so it stays per browser. A tiny inline script in the page head
  applies the stored choice before first paint, so there is no flash. All storage access is
  wrapped so the app still works if storage is unavailable.
- **Bear mark.** A hand-drawn SVG (a brown bear head with yellow headphones), used as a React
  component in the app shell and as the favicon. It replaces the emoji and Vite's default
  favicon.
- **Importer layout.**
  - The detail panel gets a header band that stays visible while you scroll, holding the
    cover thumbnail, title, source path, the compact player (seekbar capped at about 20rem),
    and the action buttons currently at the bottom of the review panel.
  - Below about the `lg` breakpoint the body is one column. Above it, the Candidate list sits
    in one column and the tag comparison + Existing album in the other. Warnings, the Replace
    confirmation and the manual edit form stay next to the actions they belong to.
  - The page content is capped at about 80rem and centred.
  - Incoming list rows get a cover thumbnail (the selected Candidate's cover, or a placeholder)
    and a status dot keyed to the Incoming track states.
  - Recently handled becomes a modal opened by a button in the importer's page header. It
    keeps its existing contents and Undo.
- **Looks to compare.** 2–3 looks are built on the importer, chosen through a `?look=` URL
  parameter, all starting from the "quiet, dense workbench" direction. They share the tokens,
  the theme control, the bear mark and the importer layout, and differ only in navigation
  (left sidebar vs slim top bar), spacing density and font. Fonts come from `@fontsource`
  npm packages, so nothing is loaded from a CDN. Once the user picks one, the others and the
  `?look=` switch are deleted.
- **Functionality unchanged.** No backend changes and no API changes. Every existing flow
  behaves as before, and the frontend's data and API code is untouched.
- **Docs.** The "Brown/yellow bear-with-headphones theme" line in CLAUDE.md becomes a
  description of the new theme. Backlog issue 09 is resolved, pointing here.

## Testing Decisions

- There is no frontend test suite, and this spec doesn't add one (the automated browser smoke
  check stays as its own backlog issue, `importer-backlog/11`).
- **Seam 1: the running app in a browser.** Dev servers run against a scratchpad copy of the
  user's `test_import/` and `test_lib/` (never the originals). Every page is screenshotted in
  light and dark mode, at desktop and narrow widths. On the importer, the existing flows are
  walked through: select and switch Incoming tracks, switch Candidates, play, manual search,
  manual edit, Accept, Replace anyway, Reject, Undo from the Recently handled modal, Retry. The
  check fails on any console error or on more than one audio player on the page.
- **Seam 2: the existing checks, unchanged.** `pnpm lint` and `pnpm build` (type-check), plus
  `uv run pytest` as a guard that the backend is untouched. All of these run in the pre-commit
  hook.
- The user does the final visual review and picks the look.

## Out of Scope

- Any change in behaviour, including keyboard shortcuts (explicitly not wanted).
- Backend or API changes.
- A frontend unit test runner, and the automated browser smoke check (backlog 11).
- Real UI for the 4 stub modules beyond giving their placeholder page the new look.
- A server-side, cross-device theme preference.

## Further Notes

- The user has said they aren't sure about the header band that stays visible while you
  scroll. It's included in every look so it can be judged in context, and it's easy to revert.
- The user can add more songs to `test_import/` or `test_lib/` if a case needs covering.
- The work happens on a `ui-rework` branch, committed after each working step.
