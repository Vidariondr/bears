# 05: Reorder and hide the rows

**What to build:** an "Edit rows" button on the Discovery home opens a panel listing the three
series. Each can be moved up or down and hidden or shown. The order and hidden set are saved in
Bears, so they're the same on any browser. A hidden series is no longer checked; showing it
again checks right away. Spec: `.scratch/discovery/spec.md` ("Rows can be reordered and
hidden").

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Order and hidden set are stored in `Setting` and returned with `GET /api/discovery/rows`,
      which leaves hidden rows out.
- [ ] `discovery.refresh` skips hidden series: no list entry of theirs is fetched or stored
      (test).
- [ ] Showing a hidden series starts a check. Its stored Playlists come back with it (hiding
      deleted nothing).
- [ ] Smoke: move Daily Jams to the top and hide Weekly Jams; reload; both stick.
