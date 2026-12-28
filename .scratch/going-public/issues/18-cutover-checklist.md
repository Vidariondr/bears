Type: grilling
Blocked by: 16, 17

# What is the cutover's order, and how does it split into build issues?

## Question

Every other ticket on this map is decided. Turn them into the launch spec's build work:

- the order of the cutover, from the repo side drafted in
  [What does the public repo contain?](03-what-ships.md) (extract the private repo → clean the
  tree → filter-repo → gitleaks → push) through the tracker switch and open-issue migration
  ([Where do issues live once Bears is public?](02-where-issues-live.md)), the repo settings and
  ghcr public flip ([What GitHub repo settings does Bears launch with?](11-repo-settings.md)), the
  first release and the first real install on the maintainer's server;
- the launch blockers collected so far (importer issue 51, Navidrome 0.66 re-verification, the
  security work from [What security posture does Bears launch with?](10-security-posture.md),
  the config renames, the upgrade test, and the Discogs attribution plus "Services Bears calls"
  docs from [Which metadata-API terms block launch?](16-metadata-terms-at-launch.md)) and which must
  land before which cutover step;
- how the decisions split into `.scratch` build issues: which feature folder(s), slice sizes,
  blocking edges, and which are AFK (`ready-for-agent`) versus HITL;
- the backlog issues filed at cutover (the settings pass from ticket 13; the per-source off
  switch and Deezer-refusal messaging from ticket 16);
- the release-checklist steps that recur every release (bump the tested Navidrome version, write
  the `CHANGELOG.md` section, add the DB snapshot to the upgrade test).
