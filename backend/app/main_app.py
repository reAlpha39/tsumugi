import threading
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.gzip import GZipMiddleware

from app.api import (
    assistant,
    characters,
    dump,
    extract,
    glossary,
    jobs,
    lines,
    overview,
    patch,
    projects,
    prompts,
    qc as qc_api,
    session,
    settings as settings_api,
    setup,
    style_guide,
    spot_check,
    vndb,
)
from app.agy_usage import AgyUsageService
from app.codex_usage import read_codex_usage
from app.assistant.engine import TurnRegistry
from app.core.config import Settings
from app.core.security import host_origin_middleware, require_session
from app.project_requests import ProjectRequests

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}
_RECHECK = {"Cache-Control": "no-cache"}  # index.html must name the newest bundle after a deploy


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="Game Translator")
    app.state.assistant_turns = TurnRegistry()
    app.state.agy_usage = AgyUsageService()
    app.state.codex_usage = AgyUsageService(read_codex_usage, cli="Codex")
    app.state.settings = settings
    app.state.sessions = set()
    app.state.settings_lock = threading.Lock()
    # Innermost, so it sees each reply whole and its 500-byte floor holds (the middlewares added after it stream
    # every reply). Replies over 500 bytes go out gzip-compressed for slow links; Starlette leaves
    # text/event-stream (the job stream) alone, which tests/api/test_compression.py pins.
    app.add_middleware(GZipMiddleware, compresslevel=6)  # level 9 costs ~3x the CPU for ~2% smaller replies
    app.middleware("http")(host_origin_middleware)
    app.state.open_changes = set()  # Quit asks before it cuts one of these off
    app.add_middleware(ProjectRequests, changes=app.state.open_changes)
    app.include_router(session.router)
    app.include_router(assistant.router, dependencies=[Depends(require_session)])
    app.include_router(projects.router, dependencies=[Depends(require_session)])
    app.include_router(lines.router, dependencies=[Depends(require_session)])
    app.include_router(prompts.router, dependencies=[Depends(require_session)])
    app.include_router(qc_api.router, dependencies=[Depends(require_session)])
    app.include_router(spot_check.router, dependencies=[Depends(require_session)])
    app.include_router(setup.router, dependencies=[Depends(require_session)])
    app.include_router(style_guide.router, dependencies=[Depends(require_session)])
    app.include_router(characters.router, dependencies=[Depends(require_session)])
    app.include_router(glossary.router, dependencies=[Depends(require_session)])
    app.include_router(vndb.router, dependencies=[Depends(require_session)])
    app.include_router(jobs.router, dependencies=[Depends(require_session)])
    app.include_router(patch.router, dependencies=[Depends(require_session)])
    app.include_router(overview.router, dependencies=[Depends(require_session)])
    app.include_router(dump.router, dependencies=[Depends(require_session)])
    app.include_router(extract.router, dependencies=[Depends(require_session)])
    app.include_router(settings_api.router, dependencies=[Depends(require_session)])

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:  # registered last: only unmatched GETs land here
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        root = FRONTEND_DIST.resolve()
        target = (root / path).resolve()
        if target.is_file() and target.is_relative_to(root):
            hashed = target.is_relative_to(root / "assets")  # Vite puts a content hash in these names
            return FileResponse(target, headers=_IMMUTABLE if hashed else _RECHECK)
        index = root / "index.html"
        if not index.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(index, headers=_RECHECK)

    return app
