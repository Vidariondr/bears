# Security

## Threat model

Bears has no login. Whoever can reach its port is trusted with everything Bears can do: edit
tags, move and set aside library files, start downloads, and change its settings. That is by
design. Keep Bears on a network you trust, or behind a reverse proxy that does authentication.

So a report is about someone getting Bears to do something **without** being able to reach its
port, or about Bears doing more than it should for someone who can.

## In scope

- Acting through Bears without reaching its port: DNS rebinding, cross-site request forgery,
  script injection from tags, covers or metadata fetched from outside services, and making Bears
  request addresses it shouldn't (SSRF).
- Secrets leaking into a response or a log: the Navidrome credentials, the slskd API key, the
  AcoustID and Discogs keys, an uploaded YouTube cookies file.
- Reading or writing files outside the folders mounted into Bears.
- A crafted downloaded or uploaded file getting code to run.

## Out of scope

- "There's no login." See the threat model.
- Anything that needs access to Bears' port, denial of service included.
- Bugs in Navidrome, slskd or yt-dlp themselves: please report those to their projects.

## Supported versions

Only the latest release, while Bears is before 1.0.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting: the **Security** tab, then **Report a
vulnerability**. Please don't open a public issue, and there is no email address for reports.

Bears is a one-person hobby project, so there's no promised response time. A fix ships in a
release, and then a GitHub security advisory is published crediting you, unless you'd rather not
be named.
