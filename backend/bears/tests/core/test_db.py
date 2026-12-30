"""How Bears' database connections are set up."""

import asyncio
import sqlite3

from sqlalchemy import text

from bears.core import db


async def test_a_read_left_open_doesnt_block_a_commit(tmp_path):
    """A task cancelled mid-query can leave its read open until its connection is collected (a
    stop does that); the database is in WAL mode, so other connections still commit."""
    path = tmp_path / "bears.db"
    engine = db.make_engine(f"sqlite+aiosqlite:///{path}")
    try:
        async with engine.begin() as conn:
            assert (await conn.execute(text("PRAGMA journal_mode"))).scalar() == "wal"
            await conn.execute(text("CREATE TABLE t (x INTEGER)"))
            await conn.execute(text("INSERT INTO t VALUES (1)"))
        reading = await engine.connect()
        await reading.begin()
        await reading.execute(text("SELECT * FROM t"))  # holds its read open from here

        def commit_elsewhere() -> None:
            other = sqlite3.connect(path, timeout=0)  # no waiting: a lock fails at once
            try:
                other.execute("UPDATE t SET x = 2")
                other.commit()
            finally:
                other.close()

        await asyncio.to_thread(commit_elsewhere)
        await reading.close()
    finally:
        await engine.dispose()
