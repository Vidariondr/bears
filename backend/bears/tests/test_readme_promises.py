"""The README's "What Bears will never do to your library" lines stay true to the code
(importer-backlog 53: the set-aside line came back once Accept stopped deleting files)."""

import re
from pathlib import Path

import pytest

from bears.core.library_edits import set_aside

ROOT = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.docs


def test_the_set_aside_line_says_how_long_files_are_kept():
    readme = (ROOT / "README.md").read_text()
    section = readme.split("## What Bears will never do to your library", 1)[1].split("\n## ", 1)[0]
    line = re.search(r"- It doesn't delete library files outright\..*?(?=\n- |\n\n)", section, re.S)

    assert line, "the README lost its set-aside line"
    assert f"kept for {set_aside.KEEP_DAYS} days" in " ".join(line.group(0).split())
