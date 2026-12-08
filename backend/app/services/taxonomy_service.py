"""Ràng buộc Ngành học → ISCED-F 2013 và Mục tiêu nghề nghiệp → O*NET-SOC 2019 (docs/TAXONOMY.md).

Quy trình giống notebook `phan_tich_nganh_muctieunghenghiep.ipynb` (grouping/cach_gom_nhom_nganh_muctieu.md),
chỉ khác bước cuối: thay vì Qwen3 làm "người phân xử", NGƯỜI HỌC tự chọn một mã trong danh sách ứng viên.

    Ngành                                          Mục tiêu nghề
    1. nganh_key: chữ thường, & → and, viết tắt,   1. goal_key: chữ thường, dồn khoảng trắng
       bỏ tiền tố bằng cấp
    2. Khớp tất định (không cần AI):               2. Khớp tất định:
       quy ước dự án (QUY_TAC_NGANH) → trùng tên      trùng tên nghề O*NET → trùng đúng một chức danh
       ISCED → bảng tra Kaggle                        thay thế → bảng tra Kaggle
    3. Gợi ý theo chữ (tên / phạm vi ISCED)        3. Gợi ý theo chữ (tên nghề, chức danh thay thế)
    4. Gợi ý ngữ nghĩa bge-m3 top-6 (pgvector)     4. Gợi ý ngữ nghĩa bge-m3 top-12 = max(tên+mô tả, tên)
    5. Người học chọn 1 mã (9999 không chọn được)  5. Người học chọn 1 nghề, hoặc chỉ 1 nhóm SOC major

Mọi mã lưu vào hồ sơ đều là khóa ngoại tới bảng danh mục → không thể lưu mã ngoài danh mục. Chữ tự do chỉ được nhận
khi khớp tất định đúng một mục (trùng tên / mã / chức danh / bảng tra); chữ cũ chưa có mã không được giữ lại khi lưu
(08/12/2026) và không được đưa vào mô hình gợi ý (hybrid_service._chunks_of).
"""
from __future__ import annotations

import logging
import re
import threading
import unicodedata
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import models as M

log = logging.getLogger(__name__)

UNKNOWN_ISCED = "9999"
TOPK_ISCED = 6      # như notebook
TOPK_ONET = 12      # như notebook

# ---------------------------------------------------------------- chuẩn hóa chữ (giữ nguyên notebook, cell 16)
ABBR = {
    "cs": "computer science", "comp sci": "computer science", "compsci": "computer science",
    "cse": "computer science and engineering", "it": "information technology",
    "ict": "information and communication technology", "math": "mathematics", "maths": "mathematics",
    "stats": "statistics", "econ": "economics", "mba": "business administration", "bba": "business administration",
    "ee": "electrical engineering", "eee": "electrical and electronics engineering",
    "ece": "electronics and communication engineering", "mech": "mechanical engineering",
    "ai": "artificial intelligence", "ml": "machine learning", "ds": "data science",
    "hr": "human resources", "pr": "public relations", "ux": "user experience design", "mis": "management information systems",
}
DEGREE_PREFIX = re.compile(
    r"^(bachelors?|masters?|b\s?sc|m\s?sc|b\s?tech|m\s?tech|b\s?eng|m\s?eng|bs|ms|ba|ma|phd|doctorate|degree|diploma|undergraduate|graduate|postgraduate)"
    r"(\s+degree)?(\s+(of|in))?\s+", re.I)


def _basic(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).strip().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[’'`\"]", "", s)
    s = re.sub(r"(?<=\b[a-z])\.(?=[a-z]\b)", "", s)    # b.sc -> bsc
    s = re.sub(r"[^\w+#/ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def nganh_key(raw: str | None) -> str | None:
    if raw is None or not str(raw).strip():
        return None
    s = _basic(raw)
    s = ABBR.get(s, s)
    s2 = DEGREE_PREFIX.sub("", s).strip()
    if s2:
        s = ABBR.get(s2, s2)
    return s or str(raw).strip().lower() or None


def goal_key(raw: str | None) -> str | None:
    if raw is None or not str(raw).strip():
        return None
    s = unicodedata.normalize("NFKC", str(raw)).strip().lower()
    s = re.sub(r"\s+", " ", s).strip(" .,;:!")
    return s or str(raw).strip().lower() or None


# ---------------------------------------------------------------- quy ước ngành của dự án (notebook, cell 27)
QUY_TAC_NGANH = {
    "computer science": "0613", "software engineering": "0613", "computer science and engineering": "0613",
    "computer applications": "0613", "programming": "0613",
    "information technology": "0619",
    "cybersecurity": "0612", "cyber security": "0612", "information security": "0612", "networking": "0612",
    "data science": "0688", "data analytics": "0688", "data analysis": "0688", "information systems": "0688",
    "management information systems": "0688", "bioinformatics": "0688",
    "electronics": "0714", "electronics and communication engineering": "0714", "telecommunications": "0714",
    "electrical engineering": "0713", "electrical and electronics engineering": "0713",
    "mechanical engineering": "0715", "civil engineering": "0732", "chemical engineering": "0711",
    "industrial engineering": "0719", "aerospace engineering": "0716", "architecture": "0731",
    "mathematics": "0541", "applied mathematics": "0541", "calculus": "0541", "linear algebra": "0541", "algebra": "0541",
    "statistics": "0542",
    "physics": "0533", "chemistry": "0531", "biology": "0511", "microbiology": "0511", "biochemistry": "0512",
    "biotechnology": "0512", "environmental science": "0521",
    "business administration": "0413", "management": "0413", "business management": "0413", "human resources": "0413",
    "accounting": "0411", "finance": "0412", "banking": "0412", "marketing": "0414", "economics": "0311",
    "psychology": "0313", "sociology": "0314", "political science": "0312", "law": "0421",
    "linguistics": "0232", "english literature": "0232", "journalism": "0321",
    "medicine": "0912", "nursing": "0913", "pharmacy": "0916", "public health": "0919",
    "graphic design": "0212",
}

# 23 nhóm nghề lớn SOC 2018 (notebook, cell 14)
SOC_MAJOR = {
    "11": "Management Occupations",
    "13": "Business and Financial Operations Occupations",
    "15": "Computer and Mathematical Occupations",
    "17": "Architecture and Engineering Occupations",
    "19": "Life, Physical, and Social Science Occupations",
    "21": "Community and Social Service Occupations",
    "23": "Legal Occupations",
    "25": "Educational Instruction and Library Occupations",
    "27": "Arts, Design, Entertainment, Sports, and Media Occupations",
    "29": "Healthcare Practitioners and Technical Occupations",
    "31": "Healthcare Support Occupations",
    "33": "Protective Service Occupations",
    "35": "Food Preparation and Serving Related Occupations",
    "37": "Building and Grounds Cleaning and Maintenance Occupations",
    "39": "Personal Care and Service Occupations",
    "41": "Sales and Related Occupations",
    "43": "Office and Administrative Support Occupations",
    "45": "Farming, Fishing, and Forestry Occupations",
    "47": "Construction and Extraction Occupations",
    "49": "Installation, Maintenance, and Repair Occupations",
    "51": "Production Occupations",
    "53": "Transportation and Material Moving Occupations",
    "55": "Military Specific Occupations",
}

# Văn bản đưa vào bge-m3 – giữ đúng mẫu của notebook (cell 30)
def isced_doc(name: str, narrow: str, broad: str, hint: str | None) -> str:
    return f"{name}. Field of education: {narrow}; {broad}. Includes: {hint or ''}."


def field_query(text: str) -> str:
    return f"Field of study / academic major: {text}"


def career_query(text: str) -> str:
    return f"Career goal / target job: {text}"


MATCH_LABELS = {
    "rule": "Quy ước dự án", "exact_name": "Trùng tên ISCED", "exact_title": "Trùng tên nghề O*NET",
    "alt_title": "Trùng chức danh thay thế", "dataset_map": "Bảng tra từ dữ liệu", "code": "Nhập đúng mã",
    "lexical": "Khớp theo chữ", "semantic": "Gần nghĩa (bge-m3)", "soc_major": "Chỉ nhóm nghề lớn",
    "browse": "Chọn từ danh mục", "user_pick": "Người học chọn",
}
CLIENT_MATCH_HINTS = {"lexical", "semantic", "browse", "soc_major"}

_CODE_ISCED = re.compile(r"^\d{4}$")
_CODE_ONET = re.compile(r"^\d{2}-\d{4}(\.\d{2})?$")


@dataclass
class Match:
    method: str
    isced_code: str | None = None
    onet_code: str | None = None
    soc_major: str | None = None
    needs_review: bool = False
    via: str | None = None      # chức danh thay thế / giá trị gốc đã khớp


# ---------------------------------------------------------------- chỉ mục trong bộ nhớ (nạp một lần từ DB)
def _rows(db: Session, *cols) -> list[SimpleNamespace]:
    """Đọc cột thành đối tượng thuần (không gắn session) – chỉ mục dùng chung giữa các request."""
    return [SimpleNamespace(**r._asdict()) for r in db.execute(select(*cols))]


class _Index:
    def __init__(self, db: Session):
        I, O, A = M.IscedField, M.OnetOccupation, M.TaxonomyAlias
        self.isced = {r.code: r for r in _rows(db, I.code, I.name, I.narrow_code, I.narrow_name, I.broad_code,
                                                I.broad_name, I.scope_hint, I.selectable)}
        self.isced_by_key = {nganh_key(r.name): r.code for r in self.isced.values() if r.selectable}
        self.majors = {r.code: r.name for r in _rows(db, M.SocMajorGroup.code, M.SocMajorGroup.name)}
        self.onet = {r.code: r for r in _rows(db, O.code, O.title, O.description, O.soc_major)}
        self.onet_by_key = {goal_key(r.title): r.code for r in self.onet.values()}
        self.alt: list[tuple[str, str, str]] = []           # (title_key, title, code)
        self.alt_by_key: dict[str, set[str]] = {}
        for key, title, code in db.execute(select(M.OnetAltTitle.title_key, M.OnetAltTitle.title, M.OnetAltTitle.onet_code)):
            self.alt.append((key, title, code))
            self.alt_by_key.setdefault(key, set()).add(code)
        self.field_alias: dict[str, SimpleNamespace] = {}
        self.career_alias: dict[str, SimpleNamespace] = {}
        for a in _rows(db, A.kind, A.key, A.raw_example, A.isced_code, A.onet_code, A.soc_major, A.needs_review):
            (self.field_alias if a.kind == "field" else self.career_alias)[a.key] = a
        self.n_alt_vectors = db.scalar(select(func.count()).select_from(M.OnetAltTitle)
                                       .where(M.OnetAltTitle.vector.is_not(None))) or 0
        self.has_vectors = bool(db.scalar(select(func.count()).select_from(I).where(I.vector.is_not(None))))

    @property
    def ready(self) -> bool:
        return bool(self.isced) and bool(self.onet)


_lock = threading.Lock()
_index: _Index | None = None


def index(db: Session) -> _Index:
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                ix = _Index(db)
                if not ix.ready:
                    raise AppError(503, "taxonomy_missing",
                                   "Chưa nạp danh mục ISCED / O*NET. Chạy: python -m scripts.migrate_taxonomy apply")
                _index = ix
                log.info("Taxonomy: %d ISCED, %d O*NET, %d chức danh thay thế, %d alias, vector=%s",
                         len(ix.isced), len(ix.onet), len(ix.alt), len(ix.field_alias) + len(ix.career_alias), ix.has_vectors)
    return _index


def reset_index() -> None:
    global _index
    with _lock:
        _index = None


# ---------------------------------------------------------------- mô tả 1 mã
def isced_out(ix: _Index, code: str | None) -> dict | None:
    r = ix.isced.get(code) if code else None
    if r is None:
        return None
    return {"code": r.code, "name": r.name, "narrow_code": r.narrow_code, "narrow_name": r.narrow_name,
            "broad_code": r.broad_code, "broad_name": r.broad_name}


def onet_out(ix: _Index, code: str | None) -> dict | None:
    r = ix.onet.get(code) if code else None
    if r is None:
        return None
    return {"code": r.code, "title": r.title, "soc_major": r.soc_major, "soc_major_name": ix.majors.get(r.soc_major),
            "description": (r.description or "")[:300] or None}


def major_out(ix: _Index, code: str | None) -> dict | None:
    return {"code": code, "name": ix.majors[code]} if code in ix.majors else None


# ---------------------------------------------------------------- bước 1–2: khớp tất định
def resolve_field(ix: _Index, text: str | None) -> Match | None:
    if not text or not text.strip():
        return None
    t = text.strip()
    if _CODE_ISCED.match(t) and t in ix.isced and ix.isced[t].selectable:
        return Match("code", isced_code=t)
    k = nganh_key(t)
    if k in QUY_TAC_NGANH:
        return Match("rule", isced_code=QUY_TAC_NGANH[k])
    if k in ix.isced_by_key:
        return Match("exact_name", isced_code=ix.isced_by_key[k])
    a = ix.field_alias.get(k)
    if a is not None and a.isced_code and a.isced_code != UNKNOWN_ISCED:
        return Match("dataset_map", isced_code=a.isced_code, needs_review=a.needs_review, via=a.raw_example)
    return None


def resolve_career(ix: _Index, text: str | None) -> Match | None:
    if not text or not text.strip():
        return None
    t = text.strip()
    if _CODE_ONET.match(t):
        code = t if "." in t else f"{t}.00"
        if code in ix.onet:
            return Match("code", onet_code=code, soc_major=ix.onet[code].soc_major)
    k = goal_key(t)
    if k in ix.onet_by_key:
        c = ix.onet_by_key[k]
        return Match("exact_title", onet_code=c, soc_major=ix.onet[c].soc_major)
    codes = ix.alt_by_key.get(k, set())
    if len(codes) == 1:                                  # chỉ nhận khi chức danh thuộc ĐÚNG MỘT nghề
        c = next(iter(codes))
        return Match("alt_title", onet_code=c, soc_major=ix.onet[c].soc_major, via=t)
    a = ix.career_alias.get(k)
    if a is not None and (a.onet_code or a.soc_major):
        major = ix.onet[a.onet_code].soc_major if a.onet_code else a.soc_major
        return Match("dataset_map", onet_code=a.onet_code, soc_major=major, needs_review=a.needs_review, via=a.raw_example)
    return None


# ---------------------------------------------------------------- bước 3: gợi ý theo chữ
def _tokens(s: str) -> list[str]:
    return [w for w in re.split(r"[^\w+#]+", s.lower()) if w]


def _lex_score(q_tokens: list[str], q_key: str, text_key: str) -> float:
    """1.0 trùng hẳn; 0.9 bắt đầu bằng; 0.8 chứa nguyên cụm; 0.6 chứa mọi từ; 0 nếu thiếu từ."""
    if not q_tokens:
        return 0.0
    if text_key == q_key:
        return 1.0
    if text_key.startswith(q_key):
        return 0.9
    if q_key in text_key:
        return 0.8
    words = set(_tokens(text_key))
    if all(any(w.startswith(t) for w in words) for t in q_tokens):
        return 0.6
    return 0.0


def _encode(text: str) -> np.ndarray | None:
    from app.services.ai_runtime import runtime
    try:
        return runtime.encode([text])[0].astype(np.float32)
    except AppError as e:
        log.warning("Bỏ qua gợi ý ngữ nghĩa: %s", e.message)
        return None


# ---------------------------------------------------------------- tìm ứng viên (API autocomplete)
def search_fields(db: Session, q: str, k: int = 10, semantic: bool = True) -> dict:
    ix = index(db)
    q = (q or "").strip()[:200]
    out: dict[str, dict] = {}

    def add(code: str, match: str, score: float, via: str | None = None, review: bool = False):
        if code in out or code not in ix.isced or not ix.isced[code].selectable:
            return
        out[code] = {**isced_out(ix, code), "match": match, "match_label": MATCH_LABELS[match],
                     "score": round(float(score), 3), "via": via, "needs_review": review}

    if not q:
        return {"query": q, "items": [], "semantic_used": False}
    m = resolve_field(ix, q)
    if m:
        add(m.isced_code, m.method, 1.0, m.via, m.needs_review)
    qk, qt = nganh_key(q) or "", _tokens(nganh_key(q) or "")
    lex = []
    for r in ix.isced.values():
        if not r.selectable:
            continue
        s = max(_lex_score(qt, qk, nganh_key(r.name) or ""), 0.9 * _lex_score(qt, qk, nganh_key(r.narrow_name) or ""),
                0.7 * _lex_score(qt, qk, (r.scope_hint or "").lower()))
        if s > 0:
            lex.append((s, r.code))
    for s, c in sorted(lex, key=lambda x: (-x[0], x[1]))[:k]:
        add(c, "lexical", s)
    used = False
    if semantic and ix.has_vectors and len(q) >= 2:
        v = _encode(field_query(q))
        if v is not None:
            used = True
            dist = M.IscedField.vector.cosine_distance(v)
            rows = db.execute(select(M.IscedField.code, (1 - dist).label("s"))
                              .where(M.IscedField.selectable.is_(True)).order_by(dist).limit(TOPK_ISCED)).all()
            for c, s in rows:
                add(c, "semantic", s)
    return {"query": q, "items": list(out.values())[: max(k, TOPK_ISCED + 1)], "semantic_used": used}


def search_careers(db: Session, q: str, k: int = 12, semantic: bool = True) -> dict:
    ix = index(db)
    q = (q or "").strip()[:200]
    out: dict[str, dict] = {}
    majors: dict[str, dict] = {}

    def add(code: str, match: str, score: float, via: str | None = None, review: bool = False):
        if code in out or code not in ix.onet:
            return
        out[code] = {**onet_out(ix, code), "match": match, "match_label": MATCH_LABELS[match],
                     "score": round(float(score), 3), "via": via, "needs_review": review}

    if not q:
        return {"query": q, "items": [], "soc_majors": [], "semantic_used": False}
    m = resolve_career(ix, q)
    if m and m.onet_code:
        add(m.onet_code, m.method, 1.0, m.via, m.needs_review)
    elif m and m.soc_major:
        majors[m.soc_major] = {**major_out(ix, m.soc_major), "match": m.method, "match_label": MATCH_LABELS[m.method],
                               "needs_review": m.needs_review}
    qk, qt = goal_key(q) or "", _tokens(goal_key(q) or "")
    best: dict[str, tuple[float, str | None]] = {}
    for c, r in ix.onet.items():
        s = _lex_score(qt, qk, goal_key(r.title) or "")
        if s > 0:
            best[c] = (s, None)
    if len(qk) >= 2:
        for key, title, c in ix.alt:
            s = 0.95 * _lex_score(qt, qk, key)
            if s > best.get(c, (0.0, None))[0]:
                best[c] = (s, title)
    for c, (s, via) in sorted(best.items(), key=lambda x: (-x[1][0], ix.onet[x[0]].title))[:k]:
        add(c, "lexical", s, via)
    used = False
    if semantic and ix.has_vectors and len(q) >= 2:
        v = _encode(career_query(q))
        if v is not None:
            used = True
            sim = func.greatest(1 - M.OnetOccupation.vector_doc.cosine_distance(v),
                                1 - M.OnetOccupation.vector_title.cosine_distance(v)).label("s")
            rows = list(db.execute(select(M.OnetOccupation.code, sim).order_by(sim.desc()).limit(TOPK_ONET)).all())
            if ix.n_alt_vectors:   # (c) chức danh thay thế gần nhất – chỉ khi đã mã hóa (--alt-vectors)
                hv = M.OnetAltTitle.vector.cosine_distance(v.astype(np.float16))
                near = db.execute(select(M.OnetAltTitle.onet_code, (1 - hv).label("s"))
                                  .order_by(hv).limit(200)).all()
                agg: dict[str, float] = {c: float(s) for c, s in rows}
                for c, s in near:
                    agg[c] = max(agg.get(c, -1.0), float(s))
                rows = sorted(agg.items(), key=lambda x: -x[1])[:TOPK_ONET]
            for c, s in rows:
                add(c, "semantic", s)
    for it in list(out.values())[:5]:          # nhóm nghề lớn của các ứng viên đầu – để chọn khi không có nghề khớp
        mj = it["soc_major"]
        if mj not in majors:
            majors[mj] = {**major_out(ix, mj), "match": "soc_major", "match_label": MATCH_LABELS["soc_major"],
                          "needs_review": False}
    return {"query": q, "items": list(out.values())[: max(k, TOPK_ONET + 1)], "soc_majors": list(majors.values()),
            "semantic_used": used}


def list_isced(db: Session) -> list[dict]:
    """Toàn bộ mã chọn được (109 = 110 − 9999), theo thứ bậc broad → narrow → detailed."""
    ix = index(db)
    return [isced_out(ix, c) for c in sorted(ix.isced) if ix.isced[c].selectable]


def list_majors(db: Session) -> list[dict]:
    ix = index(db)
    return [major_out(ix, c) for c in sorted(ix.majors)]


# ---------------------------------------------------------------- áp vào hồ sơ khi lưu
def _bad(field: str, message: str, candidates: list | None = None) -> AppError:
    return AppError(422, "taxonomy_unresolved", message, {"field": field, "candidates": candidates or []})


def apply_field(db: Session, p: M.LearnerProfile, code: str | None, text: str | None, raw_input: str | None,
                hint: str | None) -> None:
    """Gán ngành: ưu tiên mã người học đã chọn; chỉ có chữ → phải khớp tất định MỘT mục của danh mục, nếu không thì báo
    lỗi kèm ứng viên. Chữ cũ chưa có mã (legacy_text) KHÔNG được giữ lại khi lưu – phải chọn lại hoặc để trống."""
    ix = index(db)
    code = (code or "").strip() or None
    text = (text or "").strip() or None
    raw_input = (raw_input or "").strip()[:255] or None
    if code is None and text is None:
        p.field_isced_code = p.field_of_study = p.field_input = p.field_match = None
        return
    if code is None:
        if text == p.field_of_study and p.field_isced_code:
            return                       # không sửa, đã thuộc danh mục → giữ nguyên (tài khoản dataset giữ chữ gốc)
        m = resolve_field(ix, text)
        if m is None:
            raise _bad("field_of_study", f"Ngành “{text}” không thuộc danh mục ISCED-F 2013. Hãy chọn một ngành trong danh "
                       "sách gợi ý (hoặc để trống).", search_fields(db, text, 8)["items"])
        code, raw_input, hint = m.isced_code, raw_input or text, m.method
    r = ix.isced.get(code)
    if r is None:
        raise _bad("field_isced_code", f"Mã ISCED {code} không có trong danh mục ISCED-F 2013.")
    if not r.selectable:
        raise _bad("field_isced_code", "Mã 9999 (Field unknown) không được chọn – để trống nếu chưa rõ ngành.")
    if code == p.field_isced_code and raw_input is None:
        return                           # không đổi → giữ nguyên văn bản (tài khoản dataset giữ chữ gốc)
    m = resolve_field(ix, raw_input) if raw_input else None
    p.field_isced_code, p.field_of_study, p.field_input = code, r.name, raw_input
    p.field_match = m.method if m and m.isced_code == code else (hint if hint in CLIENT_MATCH_HINTS | set(MATCH_LABELS) else "user_pick")


def apply_career(db: Session, p: M.LearnerProfile, code: str | None, major: str | None, text: str | None,
                 raw_input: str | None, hint: str | None) -> None:
    ix = index(db)
    code = (code or "").strip() or None
    major = (major or "").strip() or None
    text = (text or "").strip() or None
    raw_input = (raw_input or "").strip()[:255] or None
    if code is None and major is None and text is None:
        p.career_onet_code = p.career_soc_major = p.career_goal = p.career_input = p.career_match = None
        return
    if code is None and major is None:
        if text == p.career_goal and (p.career_onet_code or p.career_soc_major):
            return                       # không sửa, đã thuộc danh mục → giữ nguyên
        m = resolve_career(ix, text)
        if m is None:
            res = search_careers(db, text, 8)
            raise _bad("career_goal", f"Mục tiêu “{text}” không thuộc danh mục O*NET-SOC 2019. Hãy chọn một nghề (hoặc "
                       "một nhóm nghề) trong danh sách gợi ý (hoặc để trống).", res["items"])
        code, major, raw_input, hint = m.onet_code, m.soc_major, raw_input or text, m.method
    if code is not None:
        r = ix.onet.get(code)
        if r is None:
            raise _bad("career_onet_code", f"Mã {code} không có trong O*NET-SOC 2019.")
        if major is not None and major != r.soc_major:
            raise _bad("career_soc_major", f"Nghề {code} thuộc nhóm {r.soc_major}, không phải {major}.")
        new = (code, r.soc_major, r.title)
    else:
        if major not in ix.majors:
            raise _bad("career_soc_major", f"Nhóm nghề {major} không có trong 23 nhóm SOC major.")
        new = (None, major, ix.majors[major])
    if (new[0], new[1]) == (p.career_onet_code, p.career_soc_major) and raw_input is None:
        return
    m = resolve_career(ix, raw_input) if raw_input else None
    p.career_onet_code, p.career_soc_major, p.career_goal = new
    p.career_input = raw_input
    if m and (m.onet_code, m.soc_major) == (new[0], new[1]):
        p.career_match = m.method
    elif new[0] is None:
        p.career_match = "soc_major"
    else:
        p.career_match = hint if hint in CLIENT_MATCH_HINTS | set(MATCH_LABELS) else "user_pick"


def profile_view(db: Session, p: M.LearnerProfile) -> dict:
    """Phần danh mục của hồ sơ để hiển thị (mã, thứ bậc, cách ra mã, trạng thái chuẩn hóa)."""
    try:
        ix = index(db)
    except AppError:
        return {"available": False}
    field_state = "ok" if p.field_isced_code else ("legacy_text" if p.field_of_study else "empty")
    career_state = ("ok" if (p.career_onet_code or p.career_soc_major) else ("legacy_text" if p.career_goal else "empty"))
    return {
        "available": True,
        "field_isced": isced_out(ix, p.field_isced_code),
        "field_input": p.field_input, "field_match": p.field_match,
        "field_match_label": MATCH_LABELS.get(p.field_match or "", None),
        "field_state": field_state,
        "career_onet": onet_out(ix, p.career_onet_code),
        "career_soc_major": major_out(ix, p.career_soc_major),
        "career_input": p.career_input, "career_match": p.career_match,
        "career_match_label": MATCH_LABELS.get(p.career_match or "", None),
        "career_state": career_state,
    }
