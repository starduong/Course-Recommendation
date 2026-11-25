"""Hồ sơ người học, khóa học của tôi, khóa đã lưu, lịch sử hoạt động, dashboard."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db import models as M
from app.db.session import get_db
from app.schemas import EnrollIn, EnrollUpdateIn, ProfileIn
from app.services import dashboard_service, interaction_service, profile_service, search_service

router = APIRouter(prefix="/api/me", tags=["Learner"])


@router.get("/profile", summary="Hồ sơ người học")
def get_profile(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return profile_service.serialize(db, user)


@router.put("/profile", summary="Cập nhật hồ sơ (tự động mã hóa lại vector ngữ nghĩa)")
def put_profile(data: ProfileIn, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return profile_service.update(db, user, data)


@router.get("/profile/representation", summary="Biểu diễn ngữ nghĩa của hồ sơ (vector BGE-M3, khóa gần nhất)")
def representation(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return profile_service.representation(db, user)


@router.get("/courses", summary="Lịch sử học (đang học / đã hoàn thành)")
def my_courses(status: Literal["in_progress", "completed", "not_learned"] | None = None, user: M.User = Depends(current_user),
               db: Session = Depends(get_db)):
    return interaction_service.my_courses(db, user.id, status)


@router.post("/courses", status_code=201, summary="Bắt đầu học / đánh dấu hoàn thành một khóa")
def enroll(data: EnrollIn, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return interaction_service.enroll(db, user.id, data)


@router.patch("/courses/{course_id}", summary="Cập nhật trạng thái / đánh giá")
def update_course(course_id: int, data: EnrollUpdateIn, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return interaction_service.update(db, user.id, course_id, data)


@router.delete("/courses/{course_id}", status_code=204, summary="Xóa khóa khỏi lịch sử học")
def unenroll(course_id: int, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    interaction_service.remove(db, user.id, course_id)


@router.get("/saved", summary="Khóa học đã lưu")
def saved(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return interaction_service.saved(db, user.id)


@router.put("/saved/{course_id}", status_code=204, summary="Lưu khóa học")
def save(course_id: int, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    interaction_service.save(db, user.id, course_id)


@router.delete("/saved/{course_id}", status_code=204, summary="Bỏ lưu khóa học")
def unsave(course_id: int, user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    interaction_service.unsave(db, user.id, course_id)


@router.get("/activity", summary="Nhật ký hoạt động (phân trang)")
def activity(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), event: str | None = None,
             user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return interaction_service.activity(db, user.id, page, page_size, event)


@router.get("/searches", summary="Lịch sử tìm kiếm gần đây")
def searches(limit: int = Query(20, ge=1, le=100), user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return search_service.recent(db, user.id, limit)


@router.get("/dashboard", summary="Dữ liệu Learning Dashboard")
def dashboard(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return dashboard_service.learner_dashboard(db, user)
