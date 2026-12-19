from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.db import models as M
from app.db.session import get_db
from app.schemas import AdminCourseUpdate, AdminUserUpdate
from app.services import admin_service

router = APIRouter(prefix="/api/admin", tags=["Admin"], dependencies=[Depends(admin_user)])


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
