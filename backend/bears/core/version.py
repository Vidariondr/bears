"""Which Bears this is: its version, from the installed package's metadata (pyproject's
`[project] version`; CI's release check makes a `vX.Y.Z` tag match it), and where it lives.

`REPOSITORY` is the one owner/repo constant in the code. Files outside Python can't read it and
write it out literally: the Dockerfile's `org.opencontainers.image.source` label, the image name
in `docker-compose.yml`, and `.github/ISSUE_TEMPLATE/config.yml`'s links."""

from importlib import metadata

REPOSITORY = "Vidariondr/bears"
REPOSITORY_URL = f"https://github.com/{REPOSITORY}"

VERSION = metadata.version("bears")
