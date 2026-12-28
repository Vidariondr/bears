Type: grilling
Blocked by: 10

# What does the README tell a stranger?

## Question

What does a first-time user from r/selfhosted need in the README and install docs to get Bears
running beside their own Navidrome, and to trust it with their library? Cover:

- prerequisites: their own Navidrome, and optional slskd/VPN;
- folder ownership/PUID;
- the AcoustID key (importer issue 51);
- MusicBrainz contact;
- the "no login: don't expose it" warning ([security posture](10-security-posture.md)): compose publishes on all interfaces, so this carries the weight, including the Docker-bypasses-ufw trap on a VPS;
- screenshots;
- the "what Bears will never do to your library" promise (the PID rule).

Also decide what stays in the README and what moves to `docs/`, and where the decided License
and Responsible-use sections ([Which license does Bears use?](08-license.md)) sit.
