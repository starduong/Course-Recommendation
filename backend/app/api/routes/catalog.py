"""Khóa học, tìm kiếm ngữ nghĩa và gợi ý cá nhân hóa."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user
from app.db import models as M
from app.db.session import get_db
from app.services import course_service, recommendation_service, taxonomy_service

router = APIRouter(prefix="/api", tags=["Courses & AI"])


@router.get("/courses", summary="Danh sách khóa học (lọc, sắp xếp, phân trang)")
def list_courses(q: str | None = Query(None, max_length=200), domain: str | None = None, subdomain: str | None = None,
                 level: str | None = None, series: str | None = None, skill: str | None = None,
                 specialization: str | None = Query(None, max_length=255, description="Chuyên ngành (chương trình) của khóa"),
                 sort: Literal["popular", "rating", "enrollment", "duration_asc", "title"] = "popular",
                 page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=60),
                 user: M.User | None = Depends(optional_user), db: Session = Depends(get_db)):
    return course_service.list_courses(db, user.id if user else None, q, domain, subdomain, level, series, skill, sort,
                                       page, page_size, specialization=specialization)


@router.get("/courses/facets", summary="Các giá trị lọc (lĩnh vực, cấp độ, chuỗi, kỹ năng) từ dữ liệu")
def facets(db: Session = Depends(get_db)):
    return course_service.facets(db)


@router.get("/courses/{course_id}", summary="Chi tiết khóa học + các khóa cùng chuỗi, khóa liền trước")
def course_detail(course_id: int, user: M.User | None = Depends(optional_user), db: Session = Depends(get_db)):
    return course_service.detail(db, course_id, user)


@router.get("/meta/profile-options", summary="Gợi ý giá trị cho form hồ sơ (lấy từ dữ liệu)")
def profile_options(db: Session = Depends(get_db)):
    return course_service.options(db)


@router.get("/meta/taxonomy/cip", summary="Danh mục CIP 2020 chọn được (2.143 mã 6 chữ số; family=11 → một nhóm)")
def cip_all(family: str | None = Query(None, pattern=r"^\d{2}$"), db: Session = Depends(get_db)):
    return taxonomy_service.list_cip(db, family)


@router.get("/meta/taxonomy/cip/families", summary="Các nhóm CIP 2020 (2 chữ số) kèm số mã chọn được")
def cip_families(db: Session = Depends(get_db)):
    return taxonomy_service.list_cip_families(db)


@router.get("/meta/taxonomy/cip/search", summary="Ứng viên CIP 2020 cho chữ người học gõ (mã → quy ước → trùng tên → bảng tra → khớp chữ; không gợi ý gần nghĩa)")
def cip_search(q: str = Query(..., min_length=1, max_length=200), k: int = Query(10, ge=1, le=30),
               db: Session = Depends(get_db)):
    return taxonomy_service.search_fields(db, q, k)


@router.get("/meta/taxonomy/onet", summary="Danh mục 1.016 nghề O*NET-SOC 2019 (major=15-0000 → một nhóm)")
def onet_all(major: str | None = Query(None, pattern=r"^\d{2}-0000$"), db: Session = Depends(get_db)):
    return taxonomy_service.list_onet(db, major)


@router.get("/meta/taxonomy/soc-majors", summary="23 nhóm nghề lớn SOC 2018, kèm số nghề O*NET mỗi nhóm")
def soc_majors(db: Session = Depends(get_db)):
    return taxonomy_service.list_majors(db)


@router.get("/meta/taxonomy/onet/search", summary="Ứng viên nghề O*NET-SOC 2019 (trùng tên → chức danh thay thế → bảng tra → khớp chữ; không gợi ý gần nghĩa)")
def onet_search(q: str = Query(..., min_length=1, max_length=200), k: int = Query(12, ge=1, le=30),
                db: Session = Depends(get_db)):
    return taxonomy_service.search_careers(db, q, k)


Mode = Literal["hybrid", "markov", "lexical", "semantic"]


@router.get("/recommendations", summary="Gợi ý khóa học: công thức λ · Markov + BGE-M3 + BM25 (mode=hybrid) hoặc 1 trong 3 thành phần (markov, lexical, semantic)")
def recommendations(k: int = Query(10, ge=1, le=50), mode: Mode | None = None,
                    preset: str | None = Query(None, description="tên cũ của mode (lai_tat_ca = hybrid)"),
                    user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.recommend(db, user, k=k, mode=mode or preset)


@router.get("/recommendations/compare", summary="Compare: các chế độ cạnh nhau (lai, Markov, từ vựng, ngữ nghĩa) + bảng công thức λ của Hybrid (không lưu)")
def compare(k: int = Query(10, ge=1, le=20), user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.compare(db, user, k)


@router.get("/recommendations/presets", summary="4 chế độ gợi ý + kết quả đánh giá val/test")
def presets(db: Session = Depends(get_db)):
    return recommendation_service.modes(db)


# Khai báo SAU /cip/search, /cip/families, /onet/search: pattern của mã không trùng các đường dẫn đó
@router.get("/meta/taxonomy/cip/{code}", summary="Một mã CIP 2020 kèm định nghĩa đầy đủ (thẻ ngành học khi rê chuột)")
def cip_one(code: str = Path(..., pattern=r"^\d{2}\.\d{4}$"), db: Session = Depends(get_db)):
    return taxonomy_service.cip_detail(db, code)


@router.get("/meta/taxonomy/onet/{code}", summary="Một nghề O*NET-SOC 2019 kèm mô tả đầy đủ (thẻ mục tiêu nghề khi rê chuột)")
def onet_one(code: str = Path(..., pattern=r"^\d{2}-\d{4}\.\d{2}$"), db: Session = Depends(get_db)):
    return taxonomy_service.onet_detail(db, code)


@router.get("/recommendations/runs", summary="Các lần gợi ý gần đây của tôi")
def runs(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.history_runs(db, user.id)
