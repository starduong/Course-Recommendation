from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.db import models as M
from app.db.session import get_db
from app.schemas import AdminCourseCreate, AdminCourseUpdate, AdminUserCreate, AdminUserUpdate
from app.services import admin_service, catalog_admin_service, perf_service

router = APIRouter(prefix="/api/admin", tags=["Admin"], dependencies=[Depends(admin_user)])


@router.get("/users", summary="Danh sách người dùng")
def users(q: str | None = None, kind: Literal["web", "dataset"] | None = None, page: int = Query(1, ge=1),
          page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    return admin_service.users(db, q, kind, page, page_size)


@router.post("/users", status_code=201, summary="Tạo tài khoản người dùng (web)")
def create_user(data: AdminUserCreate, admin: M.User = Depends(admin_user), db: Session = Depends(get_db)):
    return catalog_admin_service.create_user(db, admin, data)


@router.patch("/users/{user_id}", summary="Đổi quyền / khóa tài khoản")
def update_user(user_id: int, data: AdminUserUpdate, admin: M.User = Depends(admin_user), db: Session = Depends(get_db)):
    return admin_service.update_user(db, admin, user_id, data)


@router.get("/courses", summary="Danh sách khóa học (kèm số lần được gợi ý)")
def courses(q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
            db: Session = Depends(get_db)):
    return admin_service.courses(db, q, page, page_size)


@router.post("/courses", status_code=201,
             summary="Thêm khóa học – đánh chỉ mục BM25 + BGE-M3 ngay trên mô hình đang phục vụ (không huấn luyện lại)")
def create_course(data: AdminCourseCreate, admin: M.User = Depends(admin_user), db: Session = Depends(get_db)):
    return catalog_admin_service.create_course(db, admin, data)


@router.patch("/courses/{course_id}", summary="Ẩn / hiện khóa học")
def update_course(course_id: int, data: AdminCourseUpdate, db: Session = Depends(get_db)):
    return admin_service.update_course(db, course_id, data)


@router.get("/performance", summary="Hiệu suất: thời gian từng bước của các lần gợi ý gần đây, request API, hệ thống")
def performance(limit: int = Query(120, ge=10, le=500), db: Session = Depends(get_db)):
    return perf_service.overview(db, limit)


@router.post("/performance/benchmark", summary="Đo engine ngay lúc này trên vài kiểu người học (trung vị n lần)")
def performance_benchmark(repeats: int = Query(5, ge=1, le=20), db: Session = Depends(get_db)):
    return perf_service.benchmark(db, repeats)


@router.get("/activity", summary="Nhật ký tìm kiếm / gợi ý")
def activity(kind: Literal["recommendations"] = "recommendations", page: int = Query(1, ge=1),
             page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    return admin_service.activity(db, kind, page, page_size)
