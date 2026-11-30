from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from bears.config import settings
from bears.core.db import init_models
from bears.core.jobs import JobQueue
from bears.modules.audio_editor.router import router as audio_editor_router
from bears.modules.discovery.router import router as discovery_router
from bears.modules.downloader.router import router as downloader_router
from bears.modules.importer.router import router as importer_router
from bears.modules.tag_editor.router import router as tag_editor_router

job_queue = JobQueue()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_models()
    job_queue.start()
    yield
    await job_queue.stop()


app = FastAPI(title="Bears", lifespan=lifespan)

_MODULE_ROUTERS = [
    (settings.module_discovery_enabled, discovery_router),
    (settings.module_downloader_enabled, downloader_router),
    (settings.module_importer_enabled, importer_router),
    (settings.module_tag_editor_enabled, tag_editor_router),
    (settings.module_audio_editor_enabled, audio_editor_router),
]

for enabled, router in _MODULE_ROUTERS:
    if enabled:
        app.include_router(router)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


# Populated by the frontend's `pnpm build`; absent in pure-backend dev, so only mount if present.
_frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
