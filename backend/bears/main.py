import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from bears.config import enforce_environment, settings
from bears.core import library_edits, logs
from bears.core.db import init_models
from bears.core.jobs import JobQueue
from bears.core.library import register_scan_job, scan_on_schedule
from bears.core.library.download_requests import register_download_requests
from bears.core.request_guard import RequestGuard
from bears.core.settings_router import router as settings_router
from bears.modules.audio_editor.router import router as audio_editor_router
from bears.modules.discovery.listenbrainz_check import refresh_on_schedule, register_refresh_job
from bears.modules.discovery.router import router as discovery_router
from bears.modules.downloader.admit import register_download_job
from bears.modules.downloader.router import router as downloader_router
from bears.modules.downloader.supervisor import supervisor as downloader_supervisor
from bears.modules.importer.album_accept import register_accept_album_job
from bears.modules.importer.matcher import run_match_job
from bears.modules.importer.router import router as importer_router
from bears.modules.importer.watcher import ImportWatcher
from bears.modules.library.link_all import register_link_all_job
from bears.modules.library.router import router as library_router

logs.configure()  # Bears' INFO lines into its log
job_queue = JobQueue()
job_queue.register("importer.match", run_match_job)
register_accept_album_job(job_queue)
register_scan_job(job_queue)
if settings.module_library_enabled:  # any module can be fully turned off
    register_link_all_job(job_queue)
if settings.module_discovery_enabled:
    register_refresh_job(job_queue)
if settings.module_downloader_enabled:
    register_download_job(job_queue)  # fulfils the `download.request` jobs
# Failed download jobs mark their requests failed.
register_download_requests(job_queue)
import_watcher = ImportWatcher(job_queue)


@asynccontextmanager
async def lifespan(app: FastAPI):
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
    if settings.module_discovery_enabled:
        tasks.append(
            asyncio.create_task(refresh_on_schedule(job_queue, settings.discovery_check_interval))
        )
    if settings.module_importer_enabled:
        import_watcher.start()
    if settings.module_downloader_enabled:
        downloader_supervisor.start()
    yield
    if settings.module_downloader_enabled:
        await downloader_supervisor.stop()
    if settings.module_importer_enabled:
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

_MODULE_ROUTERS = [
    (settings.module_discovery_enabled, discovery_router),
    (settings.module_downloader_enabled, downloader_router),
    (settings.module_importer_enabled, importer_router),
    (settings.module_library_enabled, library_router),
    (settings.module_audio_editor_enabled, audio_editor_router),
]

for enabled, router in _MODULE_ROUTERS:
    if enabled:
        app.include_router(router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


_MODULES = ("discovery", "downloader", "importer", "library", "audio_editor")


@app.get("/api/modules")
async def modules() -> dict[str, bool]:
    """Which modules are enabled, so a page can leave out links into a disabled one."""
    return {name: getattr(settings, f"module_{name}_enabled") for name in _MODULES}


# Cross-cutting, not a content module: no enable flag, same as /healthz.
app.include_router(settings_router)


class SPAStaticFiles(StaticFiles):
    """Falls back to index.html for unmatched paths, so react-router's
    BrowserRouter routes survive a hard refresh/direct navigation."""

    async def get_response(self, path: str, scope: Scope) -> Response:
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
