"""FastAPI entrypoint.  uvicorn app.main:app --port 8000"""
from __future__ import annotations

import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, auth, catalog, learner
from app.core.config import get_settings
from app.core.errors import register_handlers
from app.core.logging import setup_logging
from app.db.session import SessionLocal, ping
from app.services.ai_runtime import runtime

settings = get_settings()
setup_logging(settings.log_level)
log = logging.getLogger("app")


def _warmup() -> None:
    from app.services.hybrid_service import hybrid_runtime
    from recsys.hybrid.encoder import semantic_encoder
    try:
        with SessionLocal() as db:
            hybrid_runtime.engine(db)      # mô hình lai (gợi ý)
    except Exception as e:  # noqa: BLE001
        log.error("Khởi tạo mô hình lai thất bại (sẽ thử lại khi có request): %s", e)
    try:
        runtime.artifacts()                # embedding bge-m3 của khóa (kiểm tra vector "Similar courses")
    except Exception as e:  # noqa: BLE001
        log.error("Nạp artifact embedding thất bại: %s", e)
    if settings.preload_model:
        runtime.preload()
        try:
            semantic_encoder.load()
        except Exception as e:  # noqa: BLE001
            log.error("Không nạp được %s: %s", semantic_encoder.model_name, e)


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.info("Khởi động %s (%s)", settings.app_name, settings.env)
    threading.Thread(target=_warmup, name="warmup", daemon=True).start()  # nạp mô hình nền, server lên ngay
    yield


app = FastAPI(
    title="CourseRec AI – API",
    description="Hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa (BGE-M3 + BM25 + NCF + Chuyển tiếp).",
    version="1.0.0", lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
register_handlers(app)


@app.middleware("http")
async def timing(request: Request, call_next):
    t0 = time.perf_counter()
    resp = await call_next(request)
    ms = (time.perf_counter() - t0) * 1000
    resp.headers["X-Response-Time-ms"] = f"{ms:.1f}"
    if request.url.path.startswith("/api"):
        log.info("%s %s -> %d (%.0f ms)", request.method, request.url.path, resp.status_code, ms)
    return resp


for r in (auth.router, learner.router, catalog.router, admin.router):
    app.include_router(r)


@app.get("/api/health", tags=["System"], summary="Kiểm tra trạng thái")
def health():
    db_ok, info = ping()
    from app.services.hybrid_service import hybrid_runtime
    from recsys.hybrid.encoder import semantic_encoder
    hy = hybrid_runtime._engine
    return {"status": "ok" if db_ok and hybrid_runtime.error is None and runtime.artifacts_error is None else "degraded",
            "database": {"ok": db_ok, "info": info},
            "engine": {"ready": hy is not None, "error": hybrid_runtime.error, "model_version": hy.B.version if hy else None},
            "embedding_artifact": {"ready": runtime._art is not None, "error": runtime.artifacts_error},
            "encoder": {"ready": semantic_encoder.ready, "model": semantic_encoder.model_name, "error": semantic_encoder.error},
            "taxonomy_encoder": {"ready": runtime.encoder.ready, "model": runtime.encoder.model_name, "error": runtime.encoder.error}}
