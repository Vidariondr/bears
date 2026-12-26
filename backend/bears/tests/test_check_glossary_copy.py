"""scripts/check-glossary-copy, the pre-commit check that keeps GLOSSARY.md terms (other than UI
labels) and Incoming track status values out of backend messages meant for the user
(CODING_STANDARDS.md "User-facing copy"), run on snippets against the real GLOSSARY.md."""

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

# Each test runs the script against the real GLOSSARY.md.
pytestmark = pytest.mark.docs

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check-glossary-copy"

PRELUDE = '''\
import logging
from fastapi import HTTPException
logger = logging.getLogger(__name__)


class EditRefused(Exception):
    """The edit won't run. The message is for the user."""


class Technical(Exception):
    """A bug. The message is for the log."""


async def _replaygain():
    """Returns a warning for the user when that didn't work out."""
'''


def _check(tmp_path: Path, body: str) -> subprocess.CompletedProcess[str]:
    source = tmp_path / "snippet.py"
    source.write_text(PRELUDE + textwrap.indent(textwrap.dedent(body), "    "))
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(source)], capture_output=True, text=True
    )


LINE = PRELUDE.count("\n") + 1


@pytest.mark.parametrize(
    "line",
    [
        'raise HTTPException(status_code=404, detail="No Candidate found")',
        'raise HTTPException(404, "No Candidate found")',
        'raise HTTPException(404, detail=f"No Candidate found for {1}")',
        'raise EditRefused("No Candidate found")',
        'return "Accepted without a Candidate."',
    ],
    ids=["detail", "positional-detail", "f-string", "user-copy-exception", "accept-warning"],
)
def test_a_glossary_term_in_user_copy_fails_and_names_the_line(tmp_path, line):
    result = _check(tmp_path, line)

    assert result.returncode == 1
    assert f"snippet.py:{LINE}" in result.stdout
    assert "Candidate" in result.stdout


@pytest.mark.parametrize(
    "line",
    [
        'raise HTTPException(409, detail="The track is needs_review")',
        'raise EditRefused("It is still scanning.")',
    ],
)
def test_a_status_value_in_user_copy_fails(tmp_path, line):
    result = _check(tmp_path, line)

    assert result.returncode == 1
    assert f"snippet.py:{LINE}" in result.stdout


def test_a_constant_named_in_user_copy_is_checked(tmp_path):
    source = tmp_path / "snippet.py"
    source.write_text(
        PRELUDE + 'GONE = "That Candidate is gone."\n\n\ndef f():\n'
        "    raise HTTPException(404, detail=GONE)\n"
    )

    result = subprocess.run([sys.executable, str(SCRIPT), str(source)], capture_output=True)

    assert result.returncode == 1


def test_a_marker_on_the_constant_allows_it(tmp_path):
    source = tmp_path / "snippet.py"
    source.write_text(
        PRELUDE + 'GONE = "That Candidate is gone."  # copy-ok: testing\n\n\ndef f():\n'
        "    raise HTTPException(404, detail=GONE)\n"
    )

    result = subprocess.run([sys.executable, str(SCRIPT), str(source)], capture_output=True)

    assert result.returncode == 0


@pytest.mark.parametrize(
    "line",
    [
        'raise HTTPException(404, detail="No Candidate found")  # copy-ok: testing',
        'raise HTTPException(\n    404,\n    detail="No Candidate found",  # copy-ok: any line\n)',
        'raise HTTPException(404, detail="No Release linked")',
        'raise HTTPException(404, detail="Candidates")',
        'logger.warning("No Candidate found, needs_review")',
        'raise ValueError("No Candidate found")',
        'raise Technical("No Candidate found")',
        'message = "No Candidate found"',
    ],
    ids=[
        "marker",
        "marker-multi-line",
        "ui-label",
        "not-whole-phrase",
        "log",
        "value-error",
        "exception-for-the-log",
        "plain-string",
    ],
)
def test_marked_sites_ui_labels_and_strings_outside_user_copy_pass(tmp_path, line):
    result = _check(tmp_path, line)

    assert result.returncode == 0, result.stdout


def test_a_return_outside_a_warning_function_is_not_checked(tmp_path):
    source = tmp_path / "snippet.py"
    source.write_text('def f():\n    """Builds a log line."""\n    return "No Candidate found"\n')

    result = subprocess.run([sys.executable, str(SCRIPT), str(source)], capture_output=True)

    assert result.returncode == 0
