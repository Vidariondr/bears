from collections.abc import AsyncIterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from bears.config import settings
from bears.core.models import Base


def _write_ahead_log(dbapi_connection, _record) -> None:
    """WAL, so readers and the writer never wait on each other. Without it a commit waits for
    every open read to end (and each new read for the commit), and a read left open blocks every
    commit: one whose task was cancelled mid-query (a stop) stays open until its connection is
    garbage-collected, and a page or the downloader then fails with "database is locked"."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def make_engine(url: str, **kwargs) -> AsyncEngine:
    """The app's engine for `url`, as every connection to Bears' database is set up (the tests'
    own databases too)."""
    made = create_async_engine(url, **kwargs)
    event.listen(made.sync_engine, "connect", _write_ahead_log)
    return made


engine = make_engine(f"sqlite+aiosqlite:///{settings.db_path}")
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_models() -> None:
    import bears.core.library.models  # noqa: F401  (core tables outside core/models.py)

    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session() as session:
        yield session
