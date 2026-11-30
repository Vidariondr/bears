"""A persistent, in-process job queue. No Redis/Celery: jobs are rows in the `jobs` SQLite
table, and a single asyncio worker loop drains them, so queued/in-flight work survives a
process restart instead of needing an external broker."""

import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from sqlalchemy import select

from bears.core.db import async_session
from bears.core.models import Job

JobHandler = Callable[[dict], Awaitable[None]]


class JobQueue:
    def __init__(self) -> None:
        self._handlers: dict[str, JobHandler] = {}
        self._task: asyncio.Task | None = None

    def register(self, job_type: str, handler: JobHandler) -> None:
        self._handlers[job_type] = handler

    async def enqueue(self, job_type: str, payload: dict) -> str:
        job_id = str(uuid.uuid4())
        async with async_session() as session:
            session.add(Job(id=job_id, type=job_type, status="queued", payload=json.dumps(payload)))
            await session.commit()
        return job_id

    async def _run_once(self) -> bool:
        async with async_session() as session:
            result = await session.execute(
                select(Job).where(Job.status == "queued").order_by(Job.created_at).limit(1)
            )
            job = result.scalar_one_or_none()
            if job is None:
                return False

            job.status = "running"
            await session.commit()

            handler = self._handlers.get(job.type)
            try:
                if handler is None:
                    raise ValueError(f"no handler registered for job type '{job.type}'")
                await handler(json.loads(job.payload))
                job.status = "done"
            except Exception as exc:  # noqa: BLE001 - job failures must not crash the worker
                job.status = "failed"
                job.error = str(exc)
            job.updated_at = datetime.now(UTC)
            await session.commit()
        return True

    async def worker_loop(self, poll_interval: float = 1.0) -> None:
        while True:
            ran = await self._run_once()
            if not ran:
                await asyncio.sleep(poll_interval)

    def start(self) -> None:
        self._task = asyncio.create_task(self.worker_loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
