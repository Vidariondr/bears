Type: research

# What can someone do to a Bears instance?

## Question

Bears has no login. Map its attack surface as shipped by `docker-compose.yml`: what an
unauthenticated client on the network can do via the API (delete/move/retag library files, trigger
downloads, path traversal through file or folder parameters, SSRF through URLs passed to
yt-dlp or HTTP clients, argument injection into yt-dlp/ffmpeg/fpcalc, uploads), what the
container can reach (mounted folders, the slskd API key, Navidrome credentials in `.env`), and
what an XSS from tag text or remote metadata could do. Also, which GitHub
security features apply (private vulnerability reporting, secret scanning + push protection,
CodeQL, Dependabot alerts) and what a SECURITY.md for a no-login self-hosted app usually says
(e.g. "put it behind a reverse proxy with auth"). Rank findings by severity with file:line.
