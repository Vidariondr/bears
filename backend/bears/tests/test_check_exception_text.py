"""scripts/check-exception-text, the pre-commit check that keeps raw exception text out of
messages (CODING_STANDARDS.md "User-facing copy"), run on snippets."""

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check-exception-text"


def _check(tmp_path: Path, body: str) -> subprocess.CompletedProcess[str]:
    source = tmp_path / "snippet.py"
    source.write_text(
        "import logging\nlogger = logging.getLogger(__name__)\ntry:\n    pass\n"
        "except Exception as exc:\n" + textwrap.indent(textwrap.dedent(body), "    ")
    )
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(source)], capture_output=True, text=True
    )


@pytest.mark.parametrize(
    "line",
    [
        'message = f"failed: {exc}"',
        'message = f"failed: {exc!r}"',
        'message = "failed: %s" % exc',
        'message = "failed: {}".format(exc)',
        'message = "failed: " + str(exc)',
        'raise ValueError(f"failed: {exc}") from exc',
    ],
)
def test_a_message_built_from_the_caught_exception_fails(tmp_path, line):
    result = _check(tmp_path, line)

    assert result.returncode == 1
    assert "snippet.py:6" in result.stdout


@pytest.mark.parametrize(
    "body",
    [
        'logger.warning(f"failed: {exc}")',
        'logger.warning("failed: %s", exc)',
        'message = f"failed: {exc}"  # exc-text-ok: the message is plain copy',
        'message = (\n    f"failed: {exc}"  # exc-text-ok: marker on any line counts\n)',
        'message = f"failed at {1 + 1}"',
        "message = str(exc)",
    ],
    ids=["log-f-string", "log-args", "marker", "marker-multi-line", "no-exception", "bare-str"],
)
def test_logs_marked_sites_and_other_strings_pass(tmp_path, body):
    result = _check(tmp_path, body)

    assert result.returncode == 0, result.stdout


def test_a_name_outside_its_except_block_is_not_the_exception(tmp_path):
    source = tmp_path / "snippet.py"
    source.write_text('exc = "a setting"\nmessage = f"bad {exc}"\n')

    result = subprocess.run([sys.executable, str(SCRIPT), str(source)], capture_output=True)

    assert result.returncode == 0
