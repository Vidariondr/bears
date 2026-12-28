"""A persistent, in-process job queue. No Redis/Celery: jobs are rows in the `jobs` SQLite
table, and asyncio worker loops drain them, so queued/in-flight work survives a process restart
instead of needing an external broker.

Each job type belongs to a lane: one job at a time per lane, lanes run side by side. Most types
share the default lane; a long job (the Library scan) gets its own so it doesn't hold up the
rest. A job a stop interrupted is queued again at the next start, so handlers must be safe to
run again from the beginning. A held type (a disabled module's) is never run: its jobs stay
queued until a start that registers it.

A running handler reaches its own job through `current_job()`: it reports progress there and
checks `cancelled` between units of work, raising `JobCancelled` to stop."""

import asyncio
import contextvars
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update

from bears.core.db import async_session
from bears.core.models import Job

logger = logging.getLogger(__name__)

JobHandler = Callable[[dict], Awaitable[None]]
# Told about a failed job of its type: its payload and the error.
FailureListener = Callable[[dict, str], Awaitable[None]]

DEFAULT_LANE = "default"


class JobCancelled(Exception):
    """Raised by a handler that saw `cancelled`: the job ends as `cancelled`, not `failed`."""


class JobFailed(Exception):
    """An expected failure (a service that didn't answer): the job ends `failed` with this
    message, and the queue logs no traceback (the handler logs what went wrong itself)."""


@dataclass(frozen=True)
class JobProgress:
    done: int
    total: int | None
    text: str


class JobContext:
    """The running job as its handler sees it."""

    def __init__(self, job_id: str | None) -> None:
        self.job_id = job_id
        self.progress: JobProgress | None = None
        self._cancel = False

    def report(self, done: int, total: int | None = None, text: str = "") -> None:
        self.progress = JobProgress(done, total, text)

    @property
    def cancelled(self) -> bool:
        return self._cancel


_current: contextvars.ContextVar[JobContext | None] = contextvars.ContextVar(
    "bears_current_job", default=None
)


def current_job() -> JobContext:
    """The job the calling handler runs as; outside a job, a context nobody reads or cancels."""
    return _current.get() or JobContext(None)


class JobQueue:
    def __init__(self) -> None:
        self._handlers: dict[str, JobHandler] = {}
        self._lanes: dict[str, str] = {}
        self._running: dict[str, JobContext] = {}
        self._tasks: list[asyncio.Task] = []
        self._failure_listeners: dict[str, list[FailureListener]] = {}
        self._held: set[str] = set()

    def hold(self, *job_types: str) -> None:
        """Leave jobs of these types queued, unrun (a disabled module's: they carry on once it is
        enabled again), rather than failing them for want of a handler."""
        self._held.update(job_types)

    def register(self, job_type: str, handler: JobHandler, lane: str = DEFAULT_LANE) -> None:
        self._handlers[job_type] = handler
        self._lanes[job_type] = lane

    def has_handler(self, job_type: str) -> bool:
        return job_type in self._handlers

    def on_failure(self, job_type: str, listener: FailureListener) -> None:
        """Call `listener` after a job of this type failed (not when it was cancelled)."""
        self._failure_listeners.setdefault(job_type, []).append(listener)

    async def enqueue(self, job_type: str, payload: dict) -> str:
        job_id = str(uuid.uuid4())
        async with async_session() as session:
            session.add(Job(id=job_id, type=job_type, status="queued", payload=json.dumps(payload)))
            await session.commit()
        return job_id

    async def active_job(self, job_type: str) -> Job | None:
        """The queued or running job of this type, oldest first, if any."""
        return await self._oldest(job_type, ("queued", "running"))

    async def queued_job(self, job_type: str) -> Job | None:
        """The queued (not yet started) job of this type, oldest first, if any."""
        return await self._oldest(job_type, ("queued",))

    async def _oldest(self, job_type: str, statuses: tuple[str, ...]) -> Job | None:
        async with async_session() as session:
            result = await session.execute(
                select(Job)
                .where(Job.type == job_type, Job.status.in_(statuses))
                .order_by(Job.created_at)
                .limit(1)
            )
            return result.scalar_one_or_none()

    def progress(self, job_id: str) -> JobProgress | None:
        """What a running job last reported; None once it isn't running."""
        context = self._running.get(job_id)
        return context.progress if context else None

    def cancel(self, job_id: str) -> bool:
        """Ask a running job to stop; False if it isn't running."""
        context = self._running.get(job_id)
        if context is None:
            return False
        context._cancel = True
        return True

    async def cancel_queued(self, job_id: str) -> bool:
        """Drop a job that hasn't started (it ends as `cancelled`); False if it isn't queued."""
        async with async_session() as session:
            result = await session.execute(
                update(Job)
                .where(Job.id == job_id, Job.status == "queued")
                .values(status="cancelled", updated_at=datetime.now(UTC))
            )
            await session.commit()
        return bool(result.rowcount)

    def _lane_filter(self, lane: str):
        other_lanes = {t for t, job_lane in self._lanes.items() if job_lane != lane}
        if lane == DEFAULT_LANE:
            # Unregistered types run (and fail) in the default lane.
            return Job.type.not_in(other_lanes)
        return Job.type.in_({t for t, job_lane in self._lanes.items() if job_lane == lane})

    async def _run_once(self, lane: str | None = None) -> bool:
        """Run the oldest queued job (of `lane`, or of any lane); False if there was none."""
        async with async_session() as session:
            query = select(Job).where(Job.status == "queued", Job.type.not_in(self._held))
            if lane is not None:
                query = query.where(self._lane_filter(lane))
            job = (
                await session.execute(query.order_by(Job.created_at).limit(1))
            ).scalar_one_or_none()
            if job is None:
                return False
            job.status = "running"
            await session.commit()

        context = JobContext(job.id)
        self._running[job.id] = context
        token = _current.set(context)
        status, error = "done", None
        handler = self._handlers.get(job.type)
        payload = json.loads(job.payload)
        try:
            if handler is None:
                raise ValueError(f"no handler registered for job type '{job.type}'")
            await handler(payload)
        except JobCancelled:
            status = "cancelled"
        except JobFailed as exc:
            status, error = "failed", str(exc)
        except Exception as exc:
            logger.exception("job %s (%s) failed", job.id, job.type)
            status, error = "failed", str(exc)
        finally:
            _current.reset(token)
            del self._running[job.id]

        async with async_session() as session:
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(status=status, error=error, updated_at=datetime.now(UTC))
            )
            await session.commit()
        if status == "failed":
            for listener in self._failure_listeners.get(job.type, []):
                try:
                    await listener(payload, error or "")
                except Exception:
                    logger.exception("failure listener of job %s (%s) failed", job.id, job.type)
        return True

    async def _requeue_interrupted(self) -> None:
        async with async_session() as session:
            await session.execute(
                update(Job).where(Job.status == "running").values(status="queued")
            )
            await session.commit()

    async def worker_loop(self, lane: str = DEFAULT_LANE, poll_interval: float = 1.0) -> None:
        while True:
            ran = await self._run_once(lane)
            if not ran:
                await asyncio.sleep(poll_interval)

    async def start(self, poll_interval: float = 1.0) -> None:
        """Queue again the jobs a stop interrupted, then run every lane registered so far."""
        await self._requeue_interrupted()
        for lane in {DEFAULT_LANE, *self._lanes.values()}:
            self._tasks.append(asyncio.create_task(self.worker_loop(lane, poll_interval)))

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()
