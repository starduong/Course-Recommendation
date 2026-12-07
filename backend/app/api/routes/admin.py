from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.db import models as M
from app.db.session import get_db
from app.schemas import AdminCourseUpdate, AdminUserUpdate
from app.services import admin_service, manual_test_service
from app.services.ai_runtime import runtime

router = APIRouter(prefix="/api/admin", tags=["Admin"], dependencies=[Depends(admin_user)])


@router.get("/stats", summary="Thống kê tổng quan")
def stats(db: Session = Depends(get_db)):
    return admin_service.stats(db)


@router.get("/users", summary="Danh sách người dùng")
def users(q: str | None = None, kind: Literal["web", "dataset"] | None = None, page: int = Query(1, ge=1),
          page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    return admin_service.users(db, q, kind, page, page_size)


@router.patch("/users/{user_id}", summary="Đổi quyền / khóa tài khoản")
def update_user(user_id: int, data: AdminUserUpdate, admin: M.User = Depends(admin_user), db: Session = Depends(get_db)):
    return admin_service.update_user(db, admin, user_id, data)


@router.get("/courses", summary="Danh sách khóa học (kèm số lần được gợi ý)")
def courses(q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
            db: Session = Depends(get_db)):
    return admin_service.courses(db, q, page, page_size)


@router.patch("/courses/{course_id}", summary="Ẩn / hiện khóa học")
def update_course(course_id: int, data: AdminCourseUpdate, db: Session = Depends(get_db)):
    return admin_service.update_course(db, course_id, data)


@router.get("/activity", summary="Nhật ký tìm kiếm / gợi ý")
def activity(kind: Literal["recommendations"] = "recommendations", page: int = Query(1, ge=1),
             page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    return admin_service.activity(db, kind, page, page_size)


@router.get("/system", summary="Trạng thái hệ thống: DB, mô hình, artifacts, kiểm chứng notebook")
def system(db: Session = Depends(get_db)):
    return admin_service.system(db)


@router.post("/system/reload-engine", summary="Nạp lại artifact embedding và mô hình lai")
def reload_engine(db: Session = Depends(get_db)):
    runtime.reload()
    from app.services.hybrid_service import hybrid_runtime
    hybrid_runtime.reset()          # nạp lại mô hình lai (phiên bản đang hoạt động) ở lần dùng tiếp theo
    hybrid_runtime.engine(db)
    return admin_service.system(db)


@router.get("/manual-test", summary="Kiểm thử thủ công: khóa học cuối cùng (đã chuyển not_learned) có được gợi ý lại không")
def manual_test(db: Session = Depends(get_db)):
    """Đọc TEST_USER_n_ID / TEST_USER_n_COURSE_ID trong .env; chỉ đọc, không ghi log gợi ý."""
    return manual_test_service.report(db)
