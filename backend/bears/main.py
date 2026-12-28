import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from bears.config import MODULES, enforce_environment, settings
from bears.core import library_edits, logs
from bears.core.db import init_models
from bears.core.jobs import JobQueue
from bears.core.library import register_scan_job, scan_on_schedule
from bears.core.library.download_requests import DOWNLOAD_JOB, register_download_requests
from bears.core.request_guard import RequestGuard
from bears.core.settings_router import router as settings_router
from bears.core.version import VERSION
from bears.modules.audio_editor.router import router as audio_editor_router
from bears.modules.discovery.listenbrainz_check import (
    REFRESH_JOB,
    refresh_on_schedule,
    register_refresh_job,
)
from bears.modules.discovery.router import router as discovery_router
from bears.modules.downloader.admit import register_download_job
from bears.modules.downloader.router import router as downloader_router
from bears.modules.downloader.supervisor import supervisor as downloader_supervisor
from bears.modules.importer.album_accept import ACCEPT_JOB, register_accept_album_job
from bears.modules.importer.matcher import run_match_job
from bears.modules.importer.router import router as importer_router
from bears.modules.importer.watcher import ImportWatcher
from bears.modules.library.link_all import LINK_ALL_JOB, register_link_all_job
from bears.modules.library.router import router as library_router

MATCH_JOB = "importer.match"


def _register_importer_jobs(queue: JobQueue) -> None:
    queue.register(MATCH_JOB, run_match_job)
    register_accept_album_job(queue)


# Any module can be turned off (BEARS_DISABLED_MODULES): a disabled one's router isn't served, its
# job types are held (left queued, unrun, until it is enabled again) and its timers don't start.
_MODULE_JOBS = {
    "discovery": (register_refresh_job, (REFRESH_JOB,)),
    "downloader": (register_download_job, (DOWNLOAD_JOB,)),  # fulfils the Download requests
    "importer": (_register_importer_jobs, (MATCH_JOB, ACCEPT_JOB)),
    "library": (register_link_all_job, (LINK_ALL_JOB,)),
}
_MODULE_ROUTERS = {
    "discovery": discovery_router,
    "downloader": downloader_router,
    "importer": importer_router,
    "library": library_router,
    "audio_editor": audio_editor_router,
}

logs.configure()  # Bears' INFO lines into its log
log = logging.getLogger(__name__)
job_queue = JobQueue()
register_scan_job(job_queue)
for module, (register, job_types) in _MODULE_JOBS.items():
    if settings.module_enabled(module):
        register(job_queue)
    else:
        job_queue.hold(*job_types)
# Failed download jobs mark their requests failed.
register_download_requests(job_queue)
import_watcher = ImportWatcher(job_queue)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Bears %s", VERSION)
    # Before anything runs: a missing required or removed setting refuses start (as in the
    # container's startup check, before migrations); an unknown BEARS_* name is logged.
    enforce_environment(settings)
    await init_models()
    await job_queue.start()
    # Core, not the library module: the importer reads the Library tables even when the
    # library module is disabled.
    library_scans = asyncio.create_task(scan_on_schedule(job_queue, settings.library_scan_interval))
    # Library edits: Pending moves from before a restart carry on; old set-aside files go.
    await library_edits.resume_pending_moves()
    set_aside_purge = asyncio.create_task(library_edits.purge_on_schedule())
    tasks = [library_scans, set_aside_purge]
    background = ["library scans", "set-aside purge"]
    if settings.module_enabled("discovery"):
        tasks.append(
            asyncio.create_task(refresh_on_schedule(job_queue, settings.discovery_check_interval))
        )
        background.append("discovery checks")
    if settings.module_enabled("importer"):
        import_watcher.start()
        background.append("import watcher")
    if settings.module_enabled("downloader"):
        downloader_supervisor.start()
        background.append("downloader supervisor")
    app.state.background = background  # what runs beside the job queue, for tests
    yield
    if settings.module_enabled("downloader"):
        await downloader_supervisor.stop()
    if settings.module_enabled("importer"):
        await import_watcher.stop()
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await library_edits.moves.stop()
    await job_queue.stop()


app = FastAPI(title="Bears", lifespan=lifespan)
# In front of every route and the frontend: Host allowlist, cross-site refusals, headers.
app.add_middleware(RequestGuard)
app.state.import_watcher = import_watcher
app.state.job_queue = job_queue

for module, router in _MODULE_ROUTERS.items():
    if settings.module_enabled(module):
        app.include_router(router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/modules")
async def modules() -> dict[str, bool]:
    """Which modules are enabled, so the app leaves out a disabled one's page and nav entry and a
    page leaves out links into it."""
    return {name: settings.module_enabled(name) for name in MODULES}


# Cross-cutting, not a content module: never disabled, same as /healthz.
app.include_router(settings_router)


class SPAStaticFiles(StaticFiles):
    """Falls back to index.html for unmatched paths, so react-router's
    BrowserRouter routes survive a hard refresh/direct navigation. An unmatched API path stays a
    404 (e.g. a disabled module's routes)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


# Populated by the frontend's `pnpm build`; absent in pure-backend dev, so only mount if present.
_frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _frontend_dist.is_dir():
    app.mount("/", SPAStaticFiles(directory=_frontend_dist, html=True), name="frontend")
