"""The README screenshots' launcher (`showcase.py`): the smoke check's launcher, `server.py`,
with the showcase's own fakes in place of the smoke check's. Offline: every outbound request is
answered by `showcase.reply`."""

from bears.tests.smoke import server, showcase

if __name__ == "__main__":
    server.main(
        candidate_sources=showcase.candidate_sources(),
        transport=showcase.ShowcaseTransport(),
        archive_cover=showcase.archive_cover,
    )
