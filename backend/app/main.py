from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse

from app.api.routes import api_router
from app.core.config import get_settings
from app.db.session import init_db
from app.services.scheduler import DownloadScheduler


@asynccontextmanager
async def lifespan(application: FastAPI):
    init_db()
    settings = get_settings()
    scheduler = DownloadScheduler(settings)
    if settings.auto_download_enabled:
        scheduler.start()
    application.state.scheduler = scheduler
    try:
        yield
    finally:
        await scheduler.stop()


def create_app() -> FastAPI:
    application = FastAPI(
        title="Anime RSS Jellyfin Backend", version="0.1.0", lifespan=lifespan
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_router)
    mount_spa(application, get_settings().frontend_dist_path)

    return application


def mount_spa(application: FastAPI, frontend_dist_path: Path) -> None:
    static_dir = frontend_dist_path.resolve()
    index_file = static_dir / "index.html"
    if not index_file.is_file():
        return

    assets_dir = static_dir / "assets"
    if assets_dir.is_dir():
        application.mount(
            "/assets", StaticFiles(directory=assets_dir), name="frontend-assets"
        )

    @application.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="未找到")

        requested = (static_dir / full_path).resolve()
        try:
            requested.relative_to(static_dir)
        except ValueError:
            return FileResponse(index_file)

        if full_path and requested.is_file():
            return FileResponse(requested)
        return FileResponse(index_file)


app = create_app()
