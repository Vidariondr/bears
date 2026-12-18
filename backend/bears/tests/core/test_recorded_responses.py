"""The recorded real responses (`fixtures/http/`) hold every field Bears reads, and each has its
origin written down."""

import pytest

from bears.tests.http_wire import RECORDED, recorded
from bears.tests.service_shapes import SHAPES, missing_fields


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_recording_has_the_fields_bears_reads(name):
    assert missing_fields(name, recorded(name)) == []


def test_every_recording_is_named_in_its_folders_readme():
    for path in RECORDED.glob("*/*.json"):
        readme = (path.parent / "README.md").read_text()
        assert f"`{path.name}`" in readme, path
