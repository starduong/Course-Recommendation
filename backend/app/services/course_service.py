from __future__ import annotations

import math
from collections import Counter

from sqlalchemy import and_, exists, func, or_, select, true, union_all
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.db import models as M
from app.services.common import card, learner_count_subquery, learner_counts, log_event, user_course_state
from recsys.text import split_list

SORTS = {
    "popular": None,          # số người học hiện có (learner_count_subquery) – xem list_courses
    "rating": M.Course.rating.desc(),
    "enrollment": M.Course.enrollment_count.desc(),
    "duration_asc": M.Course.duration_hours.asc(),
    "title": M.Course.title.asc(),
}


def list_courses(db: Session, user_id: int | None, q: str | None, domain: str | None, subdomain: str | None,
                 level: str | None, series: str | None, skill: str | None, sort: str, page: int, page_size: int,
                 include_inactive: bool = False) -> dict:
    cond = [] if include_inactive else [M.Course.is_active == true()]
    if q:
        like = f"%{q.strip()}%"
        cond.append(or_(M.Course.title.ilike(like), M.Course.description.ilike(like), M.Course.skills_text.ilike(like),
                        M.Course.partner.ilike(like)))
    for kind, val in (("domain", domain), ("subdomain", subdomain)):
        if val:
            cond.append(exists().where(and_(M.CourseCategory.course_id == M.Course.id, M.CourseCategory.kind == kind,
                                            M.CourseCategory.name == val)))
    if skill:
        cond.append(exists().where(and_(M.CourseSkill.course_id == M.Course.id, M.CourseSkill.kind == "gained",
                                        M.CourseSkill.skill_id == select(M.Skill.id).where(M.Skill.name == skill).scalar_subquery())))
    if level:
        cond.append(M.Course.level == level)
    if series:
        cond.append(M.Course.series == series)
    total = db.scalar(select(func.count()).select_from(M.Course).where(*cond)) or 0
    stmt = select(M.Course).where(*cond)
    if SORTS.get(sort) is None:           # "popular": nhiều người học nhất trước – đúng con số hiện trên thẻ
        lc = learner_count_subquery()
        stmt = stmt.outerjoin(lc, lc.c.course_id == M.Course.id).order_by(func.coalesce(lc.c.n, 0).desc(), M.Course.id)
    else:
        stmt = stmt.order_by(SORTS[sort], M.Course.id)
    courses = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    saved, status = user_course_state(db, user_id)
    cnt = learner_counts(db, [c.id for c in courses])
    items = [card(c, saved, status, cnt) for c in courses]
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": max(1, math.ceil(total / page_size))}


def facets(db: Session) -> dict:
    cats = db.execute(select(M.CourseCategory.kind, M.CourseCategory.name, func.count())
                      .group_by(M.CourseCategory.kind, M.CourseCategory.name)).all()
    levels = db.execute(select(M.Course.level, func.count()).group_by(M.Course.level)).all()
    series = db.execute(select(M.Course.series, func.count()).where(M.Course.series.is_not(None))
                        .group_by(M.Course.series)).all()
    skills = db.execute(select(M.Skill.name, func.count()).join(M.CourseSkill, M.CourseSkill.skill_id == M.Skill.id)
                        .where(M.CourseSkill.kind == "gained").group_by(M.Skill.name)
                        .order_by(func.count().desc()).limit(60)).all()
    f = lambda rows: sorted([{"value": v, "count": n} for v, n in rows if v], key=lambda x: (-x["count"], x["value"]))
    return {"domains": f([(n, c) for k, n, c in cats if k == "domain"]),
            "subdomains": f([(n, c) for k, n, c in cats if k == "subdomain"]),
            "levels": f(levels), "series": f(series), "skills": f(skills)}


def detail(db: Session, course_id: int, user: M.User | None) -> dict:
    c = db.get(M.Course, course_id)
    if c is None or (not c.is_active and not (user and user.role == "admin")):
        raise NotFound("khóa học")
    saved, status = user_course_state(db, user.id if user else None)
    sc = db.scalars(select(M.Course).where(M.Course.series == c.series).order_by(M.Course.series_order)).all() \
        if c.series else []
    cnt = learner_counts(db, [c.id] + [x.id for x in sc])
    d = card(c, saved, status, cnt)
    rating_user = history_source = None
    if user:
        # nguồn của bản ghi lịch sử: giao diện chỉ cho xóa bản ghi tạo trên web (lịch sử gốc → Not Learned)
        row = db.execute(select(M.Interaction.rating, M.Interaction.source).where(
            M.Interaction.user_id == user.id, M.Interaction.course_id == c.id)).one_or_none()
        if row is not None:
            rating_user, history_source = row
    series_courses, pred = [], None
    if c.series:
        series_courses = [card(x, saved, status, cnt) for x in sc]
        if c.prerequisite_source == "spec_prev" and c.series_order and c.series_order > 1:
            p = next((x for x in sc if x.series_order == c.series_order - 1), None)
            pred = card(p, saved, status, cnt) if p else None
    d.update({
        "content": c.content, "n_modules": c.n_modules, "n_lessons": c.n_lessons,
        "learning_objectives": c.learning_objectives, "skills": split_list(c.skills_text),
        "required_skills": split_list(c.required_skills_text), "recommended_background": c.recommended_background,
        "prerequisite_raw": c.prerequisite_raw, "prerequisite_source": c.prerequisite_source,
        "instructors": c.instructors, "language": c.language, "review_count": c.review_count,
        "in_specialization": c.in_specialization, "rating_user": rating_user, "history_source": history_source, "predecessor": pred,
        "series_courses": series_courses,
        "modules": _modules(c.content),
    })
    if user:
        log_event(db, user.id, "view_course", c.id)
    return d


def _modules(content: str | None) -> list[dict]:
    """Tách trường noi_dung ('Tên module. Mô tả.. Lessons: a; b | Module tiếp...') thành danh sách module."""
    if not content:
        return []
    out = []
    for part in content.split(" | "):
        head, _, lessons = part.partition("Lessons:")
        head = head.strip().rstrip(".")
        title, _, desc = head.partition(". ")
        out.append({"title": title.strip(), "description": desc.strip().rstrip(".") or None,
                    "lessons": [x.strip() for x in lessons.split(";") if x.strip()]})
    return out


def options(db: Session) -> dict:
    """Danh sách gợi ý cho form hồ sơ – lấy từ dữ liệu thực tế (ngành / mục tiêu theo mã chuẩn, xem docs/TAXONOMY.md)."""
    cats = db.execute(select(M.CourseCategory.name).where(M.CourseCategory.kind == "subdomain").distinct()).scalars().all()
    doms = db.execute(select(M.CourseCategory.name).where(M.CourseCategory.kind == "domain").distinct()).scalars().all()
    rows = db.execute(select(M.LearnerProfile.interests)
                      .join(M.User, M.User.id == M.LearnerProfile.user_id).where(M.User.is_dataset_user)).scalars().all()
    it = Counter(x for i in rows for x in split_list(i))
    cip_cols = (M.CipProgram.code, M.CipProgram.title, M.CipProgram.series_code, M.CipProgram.series_title,
                M.CipProgram.family_code, M.CipProgram.family_title)
    # mọi lựa chọn đều được đếm: ngành / nghề chính (learner_profiles) + bổ sung (learner_profile_extras)
    cip_sel = union_all(select(M.LearnerProfile.field_cip_code.label("code")),
                        select(M.LearnerProfileExtra.cip_code.label("code")).where(M.LearnerProfileExtra.kind == "field")
                        ).subquery()
    onet_sel = union_all(select(M.LearnerProfile.career_onet_code.label("code")),
                         select(M.LearnerProfileExtra.onet_code.label("code")).where(M.LearnerProfileExtra.kind == "career")
                         ).subquery()
    fos = db.execute(select(*cip_cols, func.count().label("count"))
                     .join(cip_sel, cip_sel.c.code == M.CipProgram.code)
                     .group_by(*cip_cols).order_by(func.count().desc(), M.CipProgram.code).limit(40)).all()
    cg = db.execute(select(M.OnetOccupation.code, M.OnetOccupation.title, M.OnetOccupation.soc_major, func.count())
                    .join(onet_sel, onet_sel.c.code == M.OnetOccupation.code)
                    .group_by(M.OnetOccupation.code, M.OnetOccupation.title, M.OnetOccupation.soc_major)
                    .order_by(func.count().desc(), M.OnetOccupation.code).limit(40)).all()
    return {
        "interests": sorted(set(cats) | set(doms) | {x for x, _ in it.most_common(60)}),
        "fields_of_study": [r.title for r in fos],
        "career_goals": [t for _, t, _, _ in cg],
        "popular_fields": [dict(r._mapping) for r in fos],
        "popular_careers": [{"code": c, "title": t, "soc_major": mj, "count": k} for c, t, mj, k in cg],
        "levels": ["BEGINNER", "INTERMEDIATE", "ADVANCED", "MIXED"],
    }
