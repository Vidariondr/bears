"""Bears' own log lines (`logging.getLogger(__name__)` under `bears`) on stderr from INFO up.

Without a handler, Python prints only WARNING and above (its last-resort handler), so every
`log.info` (Soulseek's qualifying files, Verification's verdicts) was silent in Bears' log. The
handler sits on the `bears` logger, not the root one: other libraries keep their default level
(httpx would log every request at INFO), and records still propagate to the root, so pytest's
`caplog` sees them.
"""

import logging

FORMAT = "%(levelname)s %(name)s: %(message)s"
_MARK = "bears-handler"  # names the handler, so configuring twice adds none


def configure() -> None:
    logger = logging.getLogger("bears")
    logger.setLevel(logging.INFO)
    if any(handler.get_name() == _MARK for handler in logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.set_name(_MARK)
    handler.setFormatter(logging.Formatter(FORMAT))
    logger.addHandler(handler)
