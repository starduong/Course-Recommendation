"""Khóa học, tìm kiếm ngữ nghĩa và gợi ý cá nhân hóa."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user
from app.db import models as M
from app.db.session import get_db
from app.services import course_service, recommendation_service, taxonomy_service

router = APIRouter(prefix="/api", tags=["Courses & AI"])


@router.get("/courses", summary="Danh sách khóa học (lọc, sắp xếp, phân trang)")
def list_courses(q: str | None = Query(None, max_length=200), domain: str | None = None, subdomain: str | None = None,
                 level: str | None = None, series: str | None = None, skill: str | None = None,
                 sort: Literal["popular", "rating", "enrollment", "duration_asc", "title"] = "popular",
                 page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=60),
                 user: M.User | None = Depends(optional_user), db: Session = Depends(get_db)):
    return course_service.list_courses(db, user.id if user else None, q, domain, subdomain, level, series, skill, sort,
                                       page, page_size)


@router.get("/courses/facets", summary="Các giá trị lọc (lĩnh vực, cấp độ, chuỗi, kỹ năng) từ dữ liệu")
def facets(db: Session = Depends(get_db)):
    return course_service.facets(db)


@router.get("/courses/{course_id}", summary="Chi tiết khóa học + khóa tương đồng (BGE-M3) + khóa học tiếp theo")
def course_detail(course_id: int, user: M.User | None = Depends(optional_user), db: Session = Depends(get_db)):
    return course_service.detail(db, course_id, user)


@router.get("/meta/profile-options", summary="Gợi ý giá trị cho form hồ sơ (lấy từ dữ liệu)")
def profile_options(db: Session = Depends(get_db)):
    return course_service.options(db)


@router.get("/meta/taxonomy/isced", summary="Danh mục ISCED-F 2013 chọn được (109 mã detailed, bỏ 9999)")
def isced_all(db: Session = Depends(get_db)):
    return taxonomy_service.list_isced(db)


@router.get("/meta/taxonomy/isced/search", summary="Ứng viên ISCED cho chữ người học gõ (quy ước → trùng tên → bảng tra → chữ → bge-m3)")
def isced_search(q: str = Query(..., min_length=1, max_length=200), k: int = Query(10, ge=1, le=30),
                 semantic: bool = True, db: Session = Depends(get_db)):
    return taxonomy_service.search_fields(db, q, k, semantic)


@router.get("/meta/taxonomy/soc-majors", summary="23 nhóm nghề lớn SOC 2018")
def soc_majors(db: Session = Depends(get_db)):
    return taxonomy_service.list_majors(db)


@router.get("/meta/taxonomy/onet/search", summary="Ứng viên nghề O*NET-SOC 2019 (trùng tên → chức danh thay thế → bảng tra → chữ → bge-m3)")
def onet_search(q: str = Query(..., min_length=1, max_length=200), k: int = Query(12, ge=1, le=30),
                semantic: bool = True, db: Session = Depends(get_db)):
    return taxonomy_service.search_careers(db, q, k, semantic)


Mode = Literal["hybrid", "cf", "lexical", "semantic"]


@router.get("/recommendations", summary="Gợi ý khóa học: Lai CombSUM · CF + từ vựng + ngữ nghĩa (mode=hybrid) hoặc 1 trong 3 mô hình")
def recommendations(k: int = Query(10, ge=1, le=50), mode: Mode | None = None,
                    preset: str | None = Query(None, description="tên cũ của mode (lai_tat_ca = hybrid)"),
                    user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.recommend(db, user, k=k, mode=mode or preset)


@router.get("/recommendations/insights", summary="Toàn bộ pipeline gợi ý cho trang Technical Demo")
def insights(k: int = Query(10, ge=1, le=50), mode: Mode | None = None, preset: str | None = None,
             user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.recommend(db, user, k=k, mode=mode or preset, insights=True)


@router.get("/recommendations/compare", summary="4 danh sách cạnh nhau: lai, CF, từ vựng, ngữ nghĩa (không lưu)")
def compare(k: int = Query(10, ge=1, le=20), user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.compare(db, user, k)


@router.get("/recommendations/presets", summary="4 chế độ gợi ý + kết quả đánh giá val/test")
def presets(db: Session = Depends(get_db)):
    return recommendation_service.modes(db)


@router.get("/recommendations/runs", summary="Các lần gợi ý gần đây của tôi")
def runs(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.history_runs(db, user.id)


@router.get("/recommendations/benchmark", summary="Kết quả đánh giá từng phương pháp (dữ liệu ứng dụng + tham chiếu notebook)")
def benchmark(db: Session = Depends(get_db)):
    return recommendation_service.benchmark(db)
