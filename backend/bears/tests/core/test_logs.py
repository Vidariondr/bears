import logging

import pytest

from bears.core import logs


@pytest.fixture
def bears_logger():
    logger = logging.getLogger("bears")
    before = (logger.level, list(logger.handlers))
    # Importing bears.main (any test's app) has configured it already, on the stderr of then.
    logger.handlers.clear()
    yield logger
    logger.setLevel(before[0])
    logger.handlers[:] = before[1]


def test_bears_info_lines_reach_stderr_once_and_other_libraries_stay_quiet(bears_logger, capsys):
    logs.configure()
    logs.configure()  # the app module imported twice (uvicorn --reload) adds no second handler

    logging.getLogger("bears.modules.downloader.verification").info("Verified a.flac")
    logging.getLogger("httpx").info("HTTP Request: GET https://example.org")

    err = capsys.readouterr().err
    assert err == "INFO bears.modules.downloader.verification: Verified a.flac\n"
