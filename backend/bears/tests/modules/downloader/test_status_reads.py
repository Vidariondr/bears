"""A Download request's status on Discovery's and the Library's rows is one write behind the
Downloader page (the downloader records it on the core request after its own state), so a test
that has just waited on the page waits for the row too: `discovery_shows`, `library_shows`,
`missing_shows`. Reading the row at once passes, then fails now and then under load."""

import re
from pathlib import Path

HERE = Path(__file__).parent

# A direct read is fine only when it checks there is no request at all.
DIRECT_READ = re.compile(r"\b(discovery_status|library_status)\(")


def test_tests_wait_for_a_rows_status_instead_of_reading_it():
    direct = [
        f"{path.name}:{n}: {line.strip()}"
        for path in sorted(HERE.glob("test_*.py"))
        if path.name != Path(__file__).name
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if DIRECT_READ.search(line) and not line.rstrip().endswith("is None")
    ]

    assert direct == [], (
        "wait with discovery_shows / library_shows / missing_shows (helpers.py) instead:\n"
        + "\n".join(direct)
    )
