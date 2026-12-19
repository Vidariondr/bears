from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bears.config import settings
from bears.core.models import Base

engine = create_async_engine(f"sqlite+aiosqlite:///{settings.db_path}")
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_models() -> None:
    import bears.core.library.models  # noqa: F401  (core tables outside core/models.py)

    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session() as session:
        yield session
