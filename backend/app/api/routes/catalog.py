"""Khóa học, tìm kiếm ngữ nghĩa và gợi ý cá nhân hóa."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user
from app.db import models as M
from app.db.session import get_db
from app.schemas import SearchIn
from app.services import course_service, recommendation_service, search_service
from app.services.llm_explainer import explainer, parse_ranks
from recsys.presets import BENCHMARK, BENCHMARK_HYBRID, BENCHMARK_SOURCE, DEFAULT_PRESET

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


@router.post("/search", summary="Tìm kiếm ngữ nghĩa (BGE-M3) / từ khóa (BM25) / so sánh")
def search(data: SearchIn, user: M.User | None = Depends(optional_user), db: Session = Depends(get_db)):
    return search_service.search(db, user, data)


@router.get("/recommendations", summary="Gợi ý khóa học cá nhân hóa (Top-K + giải thích)")
def recommendations(k: int = Query(10, ge=1, le=50), preset: str = DEFAULT_PRESET,
                    user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.recommend(db, user, k=k, preset=preset)


@router.get("/recommendations/insights", summary="Toàn bộ pipeline gợi ý cho trang Technical Demo")
def insights(k: int = Query(10, ge=1, le=50), preset: str = DEFAULT_PRESET,
             user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.recommend(db, user, k=k, preset=preset, insights=True)


@router.get("/recommendations/explanations/status", summary="Trạng thái tầng giải thích LLM (model, cache, độ trễ)")
def explanations_status(user: M.User = Depends(current_user)):
    return explainer.status()


@router.get("/recommendations/{run_id}/explanations",
            summary="Giải thích bằng LLM cho một lần gợi ý (bất đồng bộ, có cache, tự fallback về câu mẫu)")
def explanations(run_id: int, ranks: str = Query("1-5", max_length=40, description="vd. 1-5 hoặc 6-10 hoặc 1,2,3"),
                 user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return explainer.explain_run(db, user, run_id, parse_ranks(ranks))


@router.get("/recommendations/presets", summary="Các cấu hình lai đã thực nghiệm trong notebook")
def presets():
    return recommendation_service.presets()


@router.get("/recommendations/runs", summary="Các lần gợi ý gần đây của tôi")
def runs(user: M.User = Depends(current_user), db: Session = Depends(get_db)):
    return recommendation_service.history_runs(db, user.id)


@router.get("/recommendations/benchmark", summary="Kết quả test của từng phương pháp trong notebook (tên chuẩn tiếng Anh)")
def benchmark():
    return {"source": BENCHMARK_SOURCE, "groups": {"CF": "Collaborative Filtering", "CBF": "Content-Based Filtering",
                                                   "Baseline": "Baseline (phương pháp đối chứng)"},
            "methods": BENCHMARK, "hybrid": BENCHMARK_HYBRID}
