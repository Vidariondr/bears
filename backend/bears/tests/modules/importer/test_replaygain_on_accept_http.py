"""HTTP seam: Accept measures the Incoming track and writes its ReplayGain track gain/peak
(GLOSSARY.md, ReplayGain) before moving it into the library, unless the ReplayGain setting is
off. A measuring or writing failure never blocks Accept; it comes back as the Accept warning."""

import json
import os
import re

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.models import Base
from bears.core.settings_store import set_setting
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.tests.core.replaygain_helpers import opus_head, plant, replaygain_tags

CANDIDATE = {
    "id": "c1",
    "source": "itunes",
    "confidence": 0.8,
    "title": "Wave of Mutilation",
    "artist": "Pixies",
    "album": "Doolittle",
    "album_artist": "Pixies",
    "track": 3,
}
ALBUM = ("Pixies", "Doolittle")


@pytest.fixture
async def maker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
def library_dir(tmp_path, monkeypatch):
    library = tmp_path / "library"
    library.mkdir()
    monkeypatch.setattr(service.settings, "library_dir", library)
    return library


@pytest.fixture
def import_dir(tmp_path, monkeypatch):
    folder = tmp_path / "import"
    folder.mkdir()
    monkeypatch.setattr(service.settings, "import_dir", folder)
    monkeypatch.setattr(service.settings, "db_path", tmp_path / "bears.db")
    return folder


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


@pytest.fixture
async def client(maker, library_dir):
    app = FastAPI()
    app.include_router(importer_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.fixture
def incoming(maker, import_dir, tone_file):
    """Seed one Incoming track ("p1"), a generated tone in the given format."""

    async def _seed(ext: str = "mp3", stale: dict[str, str] | None = None):
        source = tone_file(ext, dest=import_dir / f"track.{ext}")
        if stale:
            plant(source, stale)
        async with maker() as s:
            s.add(
                PendingImport(
                    id="p1",
                    source_path=str(source),
                    status="needs_review",
                    candidates_json=json.dumps([CANDIDATE]),
                )
            )
            await s.commit()
        return source

    return _seed


async def accept(client):
    return await client.post("/api/importer/pending/p1/accept", json={"candidate_id": "c1"})


def accepted_file(library_dir, ext):
    return library_dir.joinpath(*ALBUM, f"03 - Wave of Mutilation.{ext}")


@pytest.mark.parametrize("ext", ["mp3", "flac"])
async def test_accept_writes_replaygain_track_gain_and_peak(client, incoming, library_dir, ext):
    await incoming(ext)

    response = await accept(client)

    assert response.status_code == 200
    assert response.json()["warning"] is None
    tags = replaygain_tags(accepted_file(library_dir, ext))
    assert set(tags) == {"REPLAYGAIN_TRACK_GAIN", "REPLAYGAIN_TRACK_PEAK"}
    assert re.fullmatch(r"[+-]\d+\.\d\d dB", tags["REPLAYGAIN_TRACK_GAIN"])
    assert re.fullmatch(r"\d\.\d{6}", tags["REPLAYGAIN_TRACK_PEAK"])


async def test_an_opus_track_gets_agreeing_r128_and_replaygain_gains(client, incoming, library_dir):
    source = await incoming("opus")
    head = opus_head(source)

    await accept(client)

    path = accepted_file(library_dir, "opus")
    tags = replaygain_tags(path)
    gain_db = float(tags["REPLAYGAIN_TRACK_GAIN"].removesuffix(" dB"))
    assert int(tags["R128_TRACK_GAIN"]) == round((gain_db - 5) * 256)
    assert "REPLAYGAIN_TRACK_PEAK" in tags
    assert opus_head(path) == head


async def test_stale_gain_is_replaced_and_album_gain_removed(client, incoming, library_dir):
    await incoming(
        "opus",
        stale={
            "replaygain_track_gain": "+40.00 dB",
            "replaygain_track_peak": "0.000100",
            "replaygain_album_gain": "-1.00 dB",
            "replaygain_album_peak": "0.500000",
            "r128_track_gain": "9000",
            "r128_album_gain": "-256",
        },
    )

    await accept(client)

    tags = replaygain_tags(accepted_file(library_dir, "opus"))
    assert set(tags) == {"REPLAYGAIN_TRACK_GAIN", "REPLAYGAIN_TRACK_PEAK", "R128_TRACK_GAIN"}
    assert tags["REPLAYGAIN_TRACK_GAIN"] != "+40.00 dB"
    assert tags["REPLAYGAIN_TRACK_PEAK"] != "0.000100"
    assert tags["R128_TRACK_GAIN"] != "9000"


async def test_with_the_setting_off_existing_tags_are_left_alone(
    client, maker, incoming, library_dir
):
    async with maker() as s:
        await set_setting(s, "library.replaygain", "off")
    stale = {"replaygain_track_gain": "+40.00 dB", "replaygain_album_gain": "-1.00 dB"}
    await incoming("mp3", stale=stale)

    response = await accept(client)

    assert response.status_code == 200
    assert replaygain_tags(accepted_file(library_dir, "mp3")) == {
        "REPLAYGAIN_TRACK_GAIN": "+40.00 dB",
        "REPLAYGAIN_ALBUM_GAIN": "-1.00 dB",
    }


async def test_with_the_setting_off_no_tags_are_written(client, maker, incoming, library_dir):
    async with maker() as s:
        await set_setting(s, "library.replaygain", "off")
    await incoming("flac")

    await accept(client)

    assert replaygain_tags(accepted_file(library_dir, "flac")) == {}


async def test_a_failed_measurement_still_accepts_with_a_warning(
    client, incoming, library_dir, tmp_path, monkeypatch
):
    await incoming("mp3")
    broken = tmp_path / "broken-bin"
    broken.mkdir()
    ffmpeg = broken / "ffmpeg"
    ffmpeg.write_text("#!/bin/sh\necho 'simulated failure' >&2\nexit 1\n")
    ffmpeg.chmod(0o755)
    monkeypatch.setenv("PATH", f"{broken}{os.pathsep}{os.environ['PATH']}")

    response = await accept(client)

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert accepted_file(library_dir, "mp3").is_file()
    # Plain words only: no service name, error text or path (CODING_STANDARDS.md).
    assert response.json()["warning"] == (
        "Accepted without ReplayGain: couldn't measure the track's loudness."
    )
    assert replaygain_tags(accepted_file(library_dir, "mp3")) == {}


async def test_no_other_file_is_modified(client, incoming, library_dir, import_dir, tone_file):
    neighbour = tone_file("mp3", dest=library_dir.joinpath(*ALBUM, "01 - Debaser.mp3"))
    plant(neighbour, {"replaygain_album_gain": "-1.00 dB"})
    waiting = tone_file("flac", dest=import_dir / "other.flac")
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (neighbour, waiting)}
    await incoming("mp3")

    await accept(client)

    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in before} == before
