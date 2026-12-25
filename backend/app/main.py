"""FastAPI entrypoint.  uvicorn app.main:app --port 8000"""
from __future__ import annotations

import os

from app.core.config import get_settings

# Đặt TRƯỚC khi numpy / scipy được import: OpenBLAS đọc biến này lúc nạp thư viện, kể cả bản OpenBLAS SciPy nạp muộn.
if get_settings().blas_threads > 0:
    os.environ.setdefault("OPENBLAS_NUM_THREADS", str(get_settings().blas_threads))

import logging  # noqa: E402
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from threadpoolctl import threadpool_limits

from app.api.routes import admin, auth, catalog, learner
from app.core.config import get_settings
from app.core.errors import register_handlers
from app.core.logging import setup_logging
from app.db.session import SessionLocal, ping
from app.services import perf_service
from app.services.ai_runtime import runtime

settings = get_settings()
setup_logging(settings.log_level)
log = logging.getLogger("app")
if settings.blas_threads > 0:          # áp cho cả tiến trình (numpy + scipy dùng OpenBLAS); torch / BGE-M3 không bị giới hạn
    threadpool_limits(limits=settings.blas_threads, user_api="blas")


def _warmup() -> None:
    from app.services.hybrid_service import hybrid_runtime
    from recsys.hybrid.encoder import semantic_encoder
    try:
        with SessionLocal() as db:
            hybrid_runtime.engine(db)      # mô hình lai (gợi ý)
    except Exception as e:  # noqa: BLE001
        log.error("Khởi tạo mô hình lai thất bại (sẽ thử lại khi có request): %s", e)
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
    description="Hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa (công thức λ: Markov + BGE-M3 + BM25).",
    version="1.0.0", lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
# Nén phản hồi ≥ 1 KB khi trình duyệt chấp nhận gzip: phản hồi gợi ý 111 KB → 19 KB (đo 25/12/2026)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
register_handlers(app)


@app.middleware("http")
async def timing(request: Request, call_next):
    t0 = time.perf_counter()
    resp = await call_next(request)
    ms = (time.perf_counter() - t0) * 1000
    resp.headers["X-Response-Time-ms"] = f"{ms:.1f}"
    if request.url.path.startswith("/api"):
        log.info("%s %s -> %d (%.0f ms)", request.method, request.url.path, resp.status_code, ms)
        route = request.scope.get("route")             # mẫu đường dẫn (/api/courses/{course_id}) để gộp thống kê
        perf_service.record(request.method, getattr(route, "path", request.url.path), resp.status_code, ms)
    return resp


for r in (auth.router, learner.router, catalog.router, admin.router):
    app.include_router(r)


@app.get("/api/health", tags=["System"], summary="Kiểm tra trạng thái")
def health():
    db_ok, info = ping()
    from app.services.hybrid_service import hybrid_runtime
    from recsys.hybrid.encoder import semantic_encoder
    hy = hybrid_runtime._engine
    return {"status": "ok" if db_ok and hybrid_runtime.error is None else "degraded",
            "database": {"ok": db_ok, "info": info},
            "engine": {"ready": hy is not None, "error": hybrid_runtime.error, "model_version": hy.B.version if hy else None},
            "encoder": {"ready": semantic_encoder.ready, "model": semantic_encoder.model_name, "error": semantic_encoder.error},
            "taxonomy_encoder": {"ready": runtime.encoder.ready, "model": runtime.encoder.model_name, "error": runtime.encoder.error}}
