from __future__ import annotations

import difflib
import math
import re
from collections import Counter, defaultdict

from sqlalchemy import and_, case, exists, func, or_, select, true, union_all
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


def _title_vocab(db: Session) -> set[str]:
    return {w for (t,) in db.execute(select(M.Course.title).where(M.Course.is_active == true()))
            for w in re.findall(r"[a-z][a-z0-9+#]{2,}", t.lower())}


def correct_query(db: Session, q: str) -> str | None:
    """Sửa lỗi gõ theo từ có trong tên khóa (difflib, ngưỡng 0,8): "marketting" → "marketing". None nếu không sửa được."""
    vocab = _title_vocab(db)
    words = q.lower().split()
    fixed = [w if w in vocab or len(w) < 4 else (difflib.get_close_matches(w, vocab, n=1, cutoff=0.8) or [w])[0]
             for w in words]
    return " ".join(fixed) if fixed != words else None


def list_courses(db: Session, user_id: int | None, q: str | None, domain: str | None, subdomain: str | None,
                 level: str | None, series: str | None, skill: str | None, sort: str, page: int, page_size: int,
                 include_inactive: bool = False, specialization: str | None = None, _corrected: str | None = None) -> dict:
    """Có từ khóa + sắp xếp mặc định (popular): xếp theo mức liên quan trước – tên chứa nguyên từ > tên chứa chuỗi >
    chỉ khớp mô tả/kỹ năng/đơn vị; trong mỗi mức, khóa học được ngay (đứng riêng hoặc mở đầu chuỗi) trước khóa giữa
    chuỗi; sau đó mới theo số người học. Không ra kết quả nào thì thử lại với từ khóa đã sửa lỗi gõ (`corrected_q`)."""
    cond = [] if include_inactive else [M.Course.is_active == true()]
    q = (q or "").strip() or None
    relevance = []
    if q:
        like = f"%{q}%"
        cond.append(or_(M.Course.title.ilike(like), M.Course.description.ilike(like), M.Course.skills_text.ilike(like),
                        M.Course.partner.ilike(like)))
        word = r"\m" + re.sub(r"([^\w\s])", r"\\\1", q) + r"\M"          # ranh giới từ của PostgreSQL
        relevance = [case((M.Course.title.op("~*")(word), 0), (M.Course.title.ilike(like), 1), else_=2),
                     case((or_(M.Course.series.is_(None), M.Course.series_order <= 1), 0), else_=1)]
    for kind, val in (("domain", domain), ("subdomain", subdomain), ("gained", skill)):
        if val:
            cond.append(exists().where(and_(M.CourseTag.course_id == M.Course.id, M.CourseTag.kind == kind,
                                            M.CourseTag.name == val)))
    if level:
        cond.append(M.Course.level == level)
    if series:
        cond.append(M.Course.series == series)
    if specialization:
        cond.append(M.Course.specialization == specialization)
    total = db.scalar(select(func.count()).select_from(M.Course).where(*cond)) or 0
    if not total and q and _corrected is None:
        fixed = correct_query(db, q)
        if fixed:
            return list_courses(db, user_id, fixed, domain, subdomain, level, series, skill, sort, page, page_size,
                                include_inactive, specialization, _corrected=fixed)
    stmt = select(M.Course).where(*cond)
    if SORTS.get(sort) is None:           # "popular": nhiều người học nhất trước – đúng con số hiện trên thẻ
        lc = learner_count_subquery()
        stmt = stmt.outerjoin(lc, lc.c.course_id == M.Course.id).order_by(*relevance, func.coalesce(lc.c.n, 0).desc(),
                                                                           M.Course.id)
    else:
        stmt = stmt.order_by(SORTS[sort], M.Course.id)
    courses = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    saved, status = user_course_state(db, user_id)
    cnt = learner_counts(db, [c.id for c in courses])
    items = [card(c, saved, status, cnt) for c in courses]
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": max(1, math.ceil(total / page_size)), "corrected_q": _corrected}


def subdomain_parents(db: Session) -> dict[str, str]:
    """Lĩnh vực cha của từng lĩnh vực con (Domain → Subdomain).

    Dữ liệu lưu hai danh sách rời ("A; B" / "x; y") và KHÔNG ghép theo vị trí, nhưng ở các khóa chỉ có một lĩnh vực,
    mỗi lĩnh vực con luôn đi với đúng một lĩnh vực → lấy lĩnh vực đó. Lĩnh vực con chỉ gặp ở khóa có hai lĩnh vực
    (6/48 giá trị) → lĩnh vực đi cùng nhiều nhất, hòa thì theo tên. Trên 278 khóa, cha của mọi lĩnh vực con đều nằm
    trong lĩnh vực của chính khóa đó, nên giao diện nhóm được "Lĩnh vực › Lĩnh vực con" cho từng khóa."""
    sure: dict[str, Counter] = defaultdict(Counter)
    co: dict[str, Counter] = defaultdict(Counter)
    for d, s in db.execute(select(M.Course.domain, M.Course.subdomain)):
        ds = split_list(d)
        for x in split_list(s):
            (sure if len(ds) == 1 else co)[x].update(ds)
    return {x: min((sure.get(x) or co[x]).items(), key=lambda t: (-t[1], t[0]))[0] for x in set(sure) | set(co)}


def facets(db: Session) -> dict:
    T = M.CourseTag
    cats = db.execute(select(T.kind, T.name, func.count()).where(T.kind.in_(("domain", "subdomain")))
                      .group_by(T.kind, T.name)).all()
    levels = db.execute(select(M.Course.level, func.count()).group_by(M.Course.level)).all()
    series = db.execute(select(M.Course.series, func.count()).where(M.Course.series.is_not(None))
                        .group_by(M.Course.series)).all()
    skills = db.execute(select(T.name, func.count()).where(T.kind == "gained").group_by(T.name)
                        .order_by(func.count().desc()).limit(60)).all()
    f = lambda rows: sorted([{"value": v, "count": n} for v, n in rows if v], key=lambda x: (-x["count"], x["value"]))
    parent = subdomain_parents(db)
    # chuyên ngành (chương trình / chứng chỉ mà khóa thuộc về) kèm các lĩnh vực của khóa trong đó – để lọc theo lĩnh vực
    spec_n: Counter = Counter()
    spec_dom: dict[str, set] = defaultdict(set)
    for sp, d in db.execute(select(M.Course.specialization, M.Course.domain).where(M.Course.specialization.is_not(None))):
        spec_n[sp] += 1
        spec_dom[sp].update(split_list(d))
    return {"domains": f([(n, c) for k, n, c in cats if k == "domain"]),
            "subdomains": [{**x, "domain": parent.get(x["value"])} for x in f([(n, c) for k, n, c in cats if k == "subdomain"])],
            "specializations": [{**x, "domains": sorted(spec_dom[x["value"]])} for x in f(spec_n.items())],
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
        **_syllabus(c.content, c.n_modules),
    })
    if user:
        log_event(db, user.id, "view_course", c.id)
    return d


_LESSON_COUNT_ONLY = re.compile(r"(?s)\s*(.*?)\s*Lessons:\s*\d+\s*\.?\s*")


def _syllabus(content: str | None, n_modules: int | None = None) -> dict:
    """Đề cương (chunk Syllabus = trường noi_dung) cho trang chi tiết. Hai dạng dữ liệu:
    - Coursera: 'Tên module. Mô tả.. Lessons: a; b | Module tiếp. …' → danh sách module. Module có thể không có bài học
      ('Final Assessment'), còn tên bài học có thể chứa ' | ' ('Definition of a Matrix | Lecture 1'). Tách theo ' | ' mà
      số đoạn khác n_modules của khóa → nối đoạn KHÔNG có 'Lessons:' vào bài học đứng trước;
    - Udemy (và khóa admin nhập văn bản tự do): 'Tóm tắt. Lessons: 78.' hoặc không có 'Lessons:' → chỉ có đoạn tóm tắt,
      không có cấu trúc module (syllabus_summary)."""
    empty = {"modules": [], "syllabus_summary": None}
    if not content or not content.strip():
        return empty
    m = _LESSON_COUNT_ONLY.fullmatch(content)
    if m or "Lessons:" not in content:
        return {**empty, "syllabus_summary": (m.group(1) if m else content).strip() or None}
    parts = content.split(" | ")
    if n_modules and len(parts) != n_modules:
        merged: list[str] = []
        for part in parts:
            if "Lessons:" in part or not merged:
                merged.append(part)
            else:
                merged[-1] += " | " + part
        parts = merged
    out = []
    for part in parts:
        head, _, lessons = part.partition("Lessons:")
        head = head.strip().rstrip(".")
        title, _, desc = head.partition(". ")
        out.append({"title": title.strip(), "description": desc.strip().rstrip(".") or None,
                    "lessons": [x.strip() for x in lessons.split(";") if x.strip()]})
    return {**empty, "modules": out}


# Gợi ý nhanh (chip) của form hồ sơ: 3 ngành CIP + 3 nghề O*NET chọn bằng phép quét 25/12/2026 – người dùng mới chỉ chọn
# MỘT mục, đo Top-10 Hybrid trên 559 ngành / 349 nghề (docs/DEMO.md, mục "Gợi ý nhanh"). Mỗi mục cho danh sách tập trung
# đúng chủ đề; xếp theo cặp ngành ↔ nghề cùng chủ đề (dữ liệu, lập trình web, kinh doanh trực tuyến).
SUGGESTED_FIELDS = ("30.7099", "11.0299", "52.1402")       # Data Science · Computer Programming · Marketing Research
SUGGESTED_CAREERS = ("15-2051.00", "15-1254.00", "13-1199.06")   # Data Scientists · Web Developers · Online Merchants


def options(db: Session) -> dict:
    """Danh sách gợi ý cho form hồ sơ – lấy từ dữ liệu thực tế (ngành / mục tiêu theo mã chuẩn, xem docs/TAXONOMY.md)."""
    cats = db.execute(select(M.CourseTag.name).where(M.CourseTag.kind == "subdomain").distinct()).scalars().all()
    doms = db.execute(select(M.CourseTag.name).where(M.CourseTag.kind == "domain").distinct()).scalars().all()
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
    n_fos = {r.code: r.count for r in fos}
    n_cg = {c: k for c, _, _, k in cg}
    sf = {r.code: r for r in db.execute(select(*cip_cols).where(M.CipProgram.code.in_(SUGGESTED_FIELDS)))}
    sc = {r.code: r for r in db.execute(select(M.OnetOccupation.code, M.OnetOccupation.title, M.OnetOccupation.soc_major)
                                        .where(M.OnetOccupation.code.in_(SUGGESTED_CAREERS)))}
    return {
        "interests": sorted(set(cats) | set(doms) | {x for x, _ in it.most_common(60)}),
        "fields_of_study": [r.title for r in fos],
        "career_goals": [t for _, t, _, _ in cg],
        # tên khóa giữ nguyên (popular_*) để giao diện không đổi; count = số người học của bộ dữ liệu chọn mục đó
        "popular_fields": [{**dict(sf[c]._mapping), "count": n_fos.get(c, 0)} for c in SUGGESTED_FIELDS if c in sf],
        "popular_careers": [{"code": c, "title": sc[c].title, "soc_major": sc[c].soc_major, "count": n_cg.get(c, 0)}
                            for c in SUGGESTED_CAREERS if c in sc],
        "levels": ["BEGINNER", "INTERMEDIATE", "ADVANCED", "MIXED"],
    }
