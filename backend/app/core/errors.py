from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError

log = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details or {}


class NotFound(AppError):
    def __init__(self, what: str):
        super().__init__(404, "not_found", f"Không tìm thấy {what}")


class ServiceUnavailable(AppError):
    def __init__(self, message: str, code: str = "service_unavailable"):
        super().__init__(503, code, message)


def _body(code: str, message: str, details=None):
    return {"error": {"code": code, "message": message, "details": details or {}}}


def register_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app(_: Request, e: AppError):
        return JSONResponse(_body(e.code, e.message, e.details), status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, e: RequestValidationError):
        errs = [{"field": ".".join(str(x) for x in er["loc"][1:]), "message": er["msg"]} for er in e.errors()]
        return JSONResponse(_body("validation_error", "Dữ liệu không hợp lệ", {"errors": errs}), status_code=422)

    @app.exception_handler(DBAPIError)
    async def _db(_: Request, e: DBAPIError):
        # Mất kết nối (OperationalError / InterfaceError / connection_invalidated) → 503; lỗi câu lệnh → 500
        if isinstance(e, (OperationalError, InterfaceError)) or e.connection_invalidated:
            log.error("Mất kết nối cơ sở dữ liệu: %s", str(e.orig).splitlines()[0] if e.orig else e)
            return JSONResponse(_body("database_unavailable", "Không kết nối được cơ sở dữ liệu. Vui lòng thử lại sau."),
                                status_code=503)
        log.exception("Lỗi truy vấn cơ sở dữ liệu")
        return JSONResponse(_body("database_error", "Lỗi truy vấn cơ sở dữ liệu"), status_code=500)

    @app.exception_handler(Exception)
    async def _any(_: Request, e: Exception):
        log.exception("Lỗi không xử lý được")
        return JSONResponse(_body("internal_error", "Đã có lỗi xảy ra phía máy chủ"), status_code=500)
