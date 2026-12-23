"""Running ffmpeg and ffprobe: the one place the module starts them. A failure is logged with
the tool's own output and raised as the caller's exception, with a plain message for the user
that names no tool."""

import logging
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

logger = logging.getLogger(__name__)

MISSING = "Bears can't work on audio here: its audio tools aren't installed."


def run(
    args: list[str],
    *,
    timeout: float,
    error: type[Exception],
    failed: str,
    output: Path | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run the tool (`args[0]`) to the end. Raises `error` with a message for the user: `failed`
    when it exits with an error or takes over `timeout` seconds, MISSING when it isn't installed.
    `output`, the file it writes, is removed when it fails."""
    try:
        result = subprocess.run(args, capture_output=True, timeout=timeout)
    except FileNotFoundError as exc:
        logger.error("%s isn't installed", args[0])
        raise error(MISSING) from exc
    except subprocess.TimeoutExpired as exc:
        logger.error("%s took over %g s: %s", args[0], timeout, _command(args))
        _remove(output)
        raise error(f"{failed} It took over {timeout:g} s.") from exc
    if result.returncode != 0:
        _log_failure(args, result.returncode, result.stderr)
        _remove(output)
        raise error(failed)
    return result


@contextmanager
def stream(
    args: list[str], *, timeout: float, error: type[Exception], failed: str
) -> Iterator[IO[bytes]]:
    """Start the tool and give its output to read as it comes; when the block ends, wait for it
    (at most `timeout` seconds) and raise as `run` does if it failed."""
    try:
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError as exc:
        logger.error("%s isn't installed", args[0])
        raise error(MISSING) from exc
    assert process.stdout is not None
    try:
        yield process.stdout
        _, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        logger.error("%s took over %g s: %s", args[0], timeout, _command(args))
        raise error(f"{failed} It took over {timeout:g} s.") from exc
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    if process.returncode != 0:
        _log_failure(args, process.returncode, stderr)
        raise error(failed)


def _log_failure(args: list[str], code: int, stderr: bytes) -> None:
    detail = stderr.decode(errors="replace").strip() or "no output"
    logger.error("%s exited with %s: %s\n%s", args[0], code, _command(args), detail)


def _command(args: list[str]) -> str:
    return " ".join(args)


def _remove(output: Path | None) -> None:
    if output is not None:
        output.unlink(missing_ok=True)
