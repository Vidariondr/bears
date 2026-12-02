import json

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.models import Base
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import AcceptRequest
from bears.modules.importer.service import PidCollisionError


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        yield s
    await engine.dispose()


async def _seed_pending(session, tmp_path, monkeypatch):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path)
    monkeypatch.setattr(service, "write_tags", lambda path, tags: None)

    source_path = tmp_path / "import" / "track.mp3"
    source_path.parent.mkdir(parents=True)
    source_path.write_bytes(b"fake-audio")

    target_path = tmp_path / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    target_path.parent.mkdir(parents=True)
    target_path.write_bytes(b"existing-audio")

    monkeypatch.setattr(service, "read_existing_tags", lambda path: {"title": "Old Title"})
    monkeypatch.setattr(service, "render_library_path", lambda library_dir, template, tags: target_path)

    candidate = {
        "source": "tags-only",
        "confidence": 0.1,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
    }
    pending = PendingImport(
        id="p1",
        source_path=str(source_path),
        status="needs_review",
        candidates_json=json.dumps([candidate]),
    )
    session.add(pending)
    await session.commit()

    return source_path, target_path


async def test_get_pending_includes_existing_tags_from_source_file(monkeypatch, tmp_path, session):
    await _seed_pending(session, tmp_path, monkeypatch)

    result = await service.get_pending(session, "p1")

    assert result.existing_tags == {"title": "Old Title"}


async def test_accept_pending_blocks_on_pid_collision_without_force(monkeypatch, tmp_path, session):
    source_path, target_path = await _seed_pending(session, tmp_path, monkeypatch)

    with pytest.raises(PidCollisionError):
        await service.accept_pending(session, "p1", AcceptRequest(candidate_index=0))

    # Nothing should have moved: the file write happens after the PID check, not before.
    assert source_path.exists()
    assert target_path.read_bytes() == b"existing-audio"


async def test_accept_pending_proceeds_with_force(monkeypatch, tmp_path, session):
    source_path, target_path = await _seed_pending(session, tmp_path, monkeypatch)

    result = await service.accept_pending(session, "p1", AcceptRequest(candidate_index=0, force=True))

    assert result.status == "accepted"
    assert not source_path.exists()
    assert target_path.read_bytes() == b"fake-audio"


async def test_search_candidates_appends_without_disturbing_existing_index(monkeypatch, tmp_path, session):
    await _seed_pending(session, tmp_path, monkeypatch)

    async def _itunes_search(_query: str, _limit: int = 10):
        return [service.TrackCandidate(source="itunes", confidence=0.5, title="New Match", artist="New Artist")]

    async def _empty(_query: str, _limit: int = 10):
        return []

    monkeypatch.setattr(service, "search_itunes_candidates", _itunes_search)
    monkeypatch.setattr(service, "search_deezer_candidates", _empty)
    monkeypatch.setattr(service, "search_musicbrainz_candidates", _empty)

    result = await service.search_candidates(session, "p1", "new match")

    assert len(result.candidates) == 2
    assert result.candidates[0].title == "Wave of Mutilation"  # original candidate_index=0 still valid
    assert result.candidates[1].title == "New Match"


async def test_accept_pending_no_collision_when_target_is_new(monkeypatch, tmp_path, session):
    monkeypatch.setattr(service.settings, "library_dir", tmp_path)
    monkeypatch.setattr(service, "write_tags", lambda path, tags: None)

    source_path = tmp_path / "import" / "track.mp3"
    source_path.parent.mkdir(parents=True)
    source_path.write_bytes(b"fake-audio")

    target_path = tmp_path / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.mp3"
    monkeypatch.setattr(service, "render_library_path", lambda library_dir, template, tags: target_path)

    candidate = {
        "source": "tags-only",
        "confidence": 0.1,
        "title": "Wave of Mutilation",
        "artist": "Pixies",
        "album": "Doolittle",
        "album_artist": "Pixies",
        "track": 3,
    }
    pending = PendingImport(
        id="p2",
        source_path=str(source_path),
        status="needs_review",
        candidates_json=json.dumps([candidate]),
    )
    session.add(pending)
    await session.commit()

    result = await service.accept_pending(session, "p2", AcceptRequest(candidate_index=0))

    assert result.status == "accepted"
    assert target_path.exists()
    assert not source_path.exists()
