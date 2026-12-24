"""Ràng buộc Ngành học → CIP 2020 và Mục tiêu nghề nghiệp → O*NET-SOC 2019 (docs/TAXONOMY.md).

Ngành dùng CIP 2020 (NCES) như notebook BaoCao54_Final_can_bang (nganh_cip.json + CIPCode2020.csv): chunk "field" của
mô hình = định nghĩa CIP của mã ("mô tả thay tên"), giống chunk "career" = mô tả nghề O*NET. Người học tự chọn một mã
trong danh sách ứng viên (không có LLM phân xử).

    Ngành                                          Mục tiêu nghề
    1. nganh_key: chữ thường, & → and, viết tắt,   1. goal_key: chữ thường, dồn khoảng trắng
       bỏ tiền tố bằng cấp
    2. Khớp tất định (không cần AI):               2. Khớp tất định:
       mã → quy ước dự án (QUY_TAC_NGANH) → bảng      mã → bảng tra notebook (mo_ta_nghe.json) → trùng
       tra notebook (nganh_cip.json) → trùng tên CIP   tên nghề → trùng đúng một chức danh thay thế
    3. Gợi ý theo chữ (tên / series / định nghĩa)  3. Gợi ý theo chữ (tên nghề, chức danh thay thế)
    4. Gợi ý ngữ nghĩa bge-m3 top-6 (pgvector)     4. Gợi ý ngữ nghĩa bge-m3 top-12 = max(tên+mô tả, tên)
    5. Người học chọn 1 mã 6 chữ số (mã Reserved /  5. Người học chọn 1 trong 1.016 nghề (23 nhóm SOC
       đã dời / đã xóa ở bản 2020 không chọn được)     major chỉ để duyệt, không lưu riêng)

Mọi mã lưu vào hồ sơ đều là khóa ngoại tới bảng danh mục → không thể lưu mã ngoài danh mục. Chữ tự do chỉ được nhận
khi khớp tất định đúng một mục (trùng tên / mã / chức danh / bảng tra). Văn bản hồ sơ luôn là tên chuẩn của mã (CHECK
ck_profile_field_coded / ck_profile_career_onet); giá trị không có mã không thành chunk mô hình (hybrid_service._chunks_of).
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

TOPK_CIP = 6        # như bước gợi ý ngành của notebook gom nhóm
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


# ---------------------------------------------------------------- quy ước ngành của dự án → CIP 2020
# Khóa trùng bảng tra notebook (nganh_cip.json) dùng ĐÚNG mã của notebook; các khóa còn lại chọn theo tên CIP 2020.
QUY_TAC_NGANH = {
    "computer science": "11.0701", "computer science and engineering": "11.0701", "software engineering": "14.0903",
    "computer applications": "11.0201", "programming": "11.0201", "python": "11.0201", "web development": "11.0801",
    "information technology": "11.0103", "computer networks": "11.0103", "networking": "11.0901",
    "cybersecurity": "11.1003", "cyber security": "11.1003", "information security": "11.1003",
    "artificial intelligence": "11.0102", "machine learning": "11.0102",
    "data science": "30.7001", "data analytics": "30.7001", "data analysis": "30.7101", "information systems": "11.0401",
    "management information systems": "52.1201", "bioinformatics": "26.1103",
    "electronics": "14.1001", "electronics and communication engineering": "14.1001", "telecommunications": "14.1004",
    "electrical engineering": "14.1001", "electrical and electronics engineering": "14.1001",
    "mechanical engineering": "14.1901", "civil engineering": "14.0801", "chemical engineering": "14.0701",
    "industrial engineering": "14.3501", "aerospace engineering": "14.0201", "architecture": "04.0201",
    "engineering": "14.0101",
    "mathematics": "27.0101", "applied mathematics": "27.0301", "calculus": "27.0101", "linear algebra": "27.0101",
    "algebra": "27.0101", "statistics": "27.0501",
    "physics": "40.0801", "chemistry": "40.0501", "biology": "26.0101", "microbiology": "26.0101", "biochemistry": "26.0202",
    "biotechnology": "26.1201", "environmental science": "03.0104", "neuroscience": "26.1501", "human physiology": "26.0901",
    "business administration": "52.0201", "business": "52.0201", "management": "52.0201", "business management": "52.0201",
    "human resources": "52.1001", "accounting": "52.0301", "finance": "52.0801", "banking": "52.0803",
    "marketing": "52.1401", "economics": "45.0601", "psychology": "42.0101", "sociology": "45.1101",
    "political science": "45.1001", "law": "22.0101",
    "linguistics": "16.0102", "english literature": "23.0101", "journalism": "09.0401", "education": "13.0101",
    "korean": "16.0303",
    "medicine": "51.1201", "nursing": "51.3801", "pharmacy": "51.2001", "public health": "51.2201",
    "graphic design": "50.0409",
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

# Văn bản đưa vào bge-m3 để gợi ý gần nghĩa (cùng mẫu "tên. Field of education: …" của notebook gom nhóm)
def cip_doc(title: str, series: str, family: str, definition: str | None) -> str:
    return f"{title}. Field of education: {series}; {family}. {definition or ''}".strip()


def field_query(text: str) -> str:
    return f"Field of study / academic major: {text}"


def career_query(text: str) -> str:
    return f"Career goal / target job: {text}"


MATCH_LABELS = {
    "rule": "Quy ước dự án", "exact_name": "Trùng tên CIP", "exact_title": "Trùng tên nghề O*NET",
    "alt_title": "Trùng chức danh thay thế", "dataset_map": "Bảng tra từ dữ liệu", "code": "Nhập đúng mã",
    "lexical": "Khớp theo chữ", "semantic": "Gần nghĩa (bge-m3)",
    "browse": "Chọn từ danh mục", "user_pick": "Người học chọn",
}
CLIENT_MATCH_HINTS = {"lexical", "semantic", "browse"}

_CODE_CIP = re.compile(r"^(\d{2})\.?(\d{4})$")
_CODE_ONET = re.compile(r"^\d{2}-\d{4}(\.\d{2})?$")


@dataclass
class Match:
    method: str
    cip_code: str | None = None
    onet_code: str | None = None
    soc_major: str | None = None
    needs_review: bool = False
    via: str | None = None      # chức danh thay thế / giá trị gốc đã khớp


# ---------------------------------------------------------------- chỉ mục trong bộ nhớ (nạp một lần từ DB)
def _rows(db: Session, *cols) -> list[SimpleNamespace]:
    """Đọc cột thành đối tượng thuần (không gắn session) – chỉ mục dùng chung giữa các request."""
    return [SimpleNamespace(**r._asdict()) for r in db.execute(select(*cols))]


def _cip_keys(rows) -> dict[str, str]:
    """Khóa tên → mã cho các mã chọn được: tên đầy đủ; tên bỏ ", General"; từng vế của tên có "/" (vd. "Registered
    Nursing/Registered Nurse"). Khóa phụ chỉ giữ khi trỏ tới ĐÚNG MỘT mã; tên đầy đủ luôn được ưu tiên."""
    full: dict[str, str] = {}
    extra: dict[str, set[str]] = {}
    for r in rows:
        if not r.selectable:
            continue
        full.setdefault(nganh_key(r.title), r.code)
        base = re.sub(r",\s*general$", "", r.title.strip(), flags=re.I)
        for v in {base, *base.split("/")}:
            k = nganh_key(v)
            if k and len(k) > 2:
                extra.setdefault(k, set()).add(r.code)
    out = {k: next(iter(c)) for k, c in extra.items() if len(c) == 1}
    out.update(full)
    return out


class _Index:
    def __init__(self, db: Session):
        I, O, A = M.CipProgram, M.OnetOccupation, M.TaxonomyAlias
        self.cip = {r.code: r for r in _rows(db, I.code, I.title, I.definition, I.series_code, I.series_title,
                                              I.family_code, I.family_title, I.selectable)}
        self.cip_by_key = _cip_keys(self.cip.values())
        # khóa chữ tính sẵn cho gợi ý theo chữ: (mã, tên, series, định nghĩa)
        self.cip_lex = [(r.code, nganh_key(r.title) or "", nganh_key(r.series_title) or "", nganh_key(r.definition) or "")
                        for r in self.cip.values() if r.selectable]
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
        for a in _rows(db, A.kind, A.key, A.raw_example, A.cip_code, A.onet_code, A.method, A.needs_review):
            (self.field_alias if a.kind == "field" else self.career_alias)[a.key] = a
        self.n_alt_vectors = db.scalar(select(func.count()).select_from(M.OnetAltTitle)
                                       .where(M.OnetAltTitle.vector.is_not(None))) or 0
        self.has_vectors = bool(db.scalar(select(func.count()).select_from(I).where(I.vector.is_not(None))))

    @property
    def ready(self) -> bool:
        return bool(self.cip) and bool(self.onet)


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
                                   "Chưa nạp danh mục CIP / O*NET. Chạy: python -m scripts.migrate_taxonomy apply")
                _index = ix
                log.info("Taxonomy: %d CIP, %d O*NET, %d chức danh thay thế, %d alias, vector=%s",
                         len(ix.cip), len(ix.onet), len(ix.alt), len(ix.field_alias) + len(ix.career_alias), ix.has_vectors)
    return _index


def reset_index() -> None:
    global _index
    with _lock:
        _index = None


# ---------------------------------------------------------------- mô tả 1 mã
def cip_out(ix: _Index, code: str | None, definition: bool = True) -> dict | None:
    r = ix.cip.get(code) if code else None
    if r is None:
        return None
    out = {"code": r.code, "title": r.title, "series_code": r.series_code, "series_title": r.series_title,
           "family_code": r.family_code, "family_title": r.family_title}
    if definition:
        out["definition"] = r.definition
    return out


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
    mc = _CODE_CIP.match(t)
    if mc:
        code = f"{mc.group(1)}.{mc.group(2)}"
        if code in ix.cip and ix.cip[code].selectable:
            return Match("code", cip_code=code)
    k = nganh_key(t)
    if k in QUY_TAC_NGANH:
        return Match("rule", cip_code=QUY_TAC_NGANH[k])
    # bảng tra notebook đứng trước trùng tên CIP: tên ngành của dataset phải ra đúng mã notebook đã dùng
    # (vd. "English as a second language": notebook 23.0101, trùng tên CIP lại là 16.1701)
    a = ix.field_alias.get(k)
    if a is not None and a.cip_code and a.cip_code in ix.cip and ix.cip[a.cip_code].selectable:
        return Match("dataset_map", cip_code=a.cip_code, needs_review=a.needs_review, via=a.raw_example)
    if k in ix.cip_by_key:
        return Match("exact_name", cip_code=ix.cip_by_key[k])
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
    a = ix.career_alias.get(k)
    ok = a is not None and a.onet_code in ix.onet
    # bảng tra notebook (mo_ta_nghe.json) đứng trước trùng tên: mục tiêu của dataset phải ra đúng nghề notebook đã dùng
    if ok and a.method == "notebook" and ix.onet_by_key.get(k) != a.onet_code:   # cùng mã với trùng tên → nhãn trùng tên
        return Match("dataset_map", onet_code=a.onet_code, soc_major=ix.onet[a.onet_code].soc_major, via=a.raw_example)
    if k in ix.onet_by_key:
        c = ix.onet_by_key[k]
        return Match("exact_title", onet_code=c, soc_major=ix.onet[c].soc_major)
    codes = ix.alt_by_key.get(k, set())
    if len(codes) == 1:                                  # chỉ nhận khi chức danh thuộc ĐÚNG MỘT nghề
        c = next(iter(codes))
        return Match("alt_title", onet_code=c, soc_major=ix.onet[c].soc_major, via=t)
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
        if code in out or code not in ix.cip or not ix.cip[code].selectable:
            return
        out[code] = {**cip_out(ix, code), "match": match, "match_label": MATCH_LABELS[match],
                     "score": round(float(score), 3), "via": via, "needs_review": review}

    if not q:
        return {"query": q, "items": [], "semantic_used": False}
    m = resolve_field(ix, q)
    if m:
        add(m.cip_code, m.method, 1.0, m.via, m.needs_review)
    qk, qt = nganh_key(q) or "", _tokens(nganh_key(q) or "")
    lex = []
    for code, tk, sk, dk in ix.cip_lex:
        s = max(_lex_score(qt, qk, tk), 0.9 * _lex_score(qt, qk, sk), 0.7 * _lex_score(qt, qk, dk))
        if s > 0:
            lex.append((s, code))
    for s, c in sorted(lex, key=lambda x: (-x[0], x[1]))[:k]:
        add(c, "lexical", s)
    used = False
    if semantic and ix.has_vectors and len(q) >= 2:
        v = _encode(field_query(q))
        if v is not None:
            used = True
            dist = M.CipProgram.vector.cosine_distance(v)
            rows = db.execute(select(M.CipProgram.code, (1 - dist).label("s"))
                              .where(M.CipProgram.selectable.is_(True)).order_by(dist).limit(TOPK_CIP)).all()
            for c, s in rows:
                add(c, "semantic", s)
    return {"query": q, "items": list(out.values())[: max(k, TOPK_CIP + 1)], "semantic_used": used}


def search_careers(db: Session, q: str, k: int = 12, semantic: bool = True) -> dict:
    ix = index(db)
    q = (q or "").strip()[:200]
    out: dict[str, dict] = {}

    def add(code: str, match: str, score: float, via: str | None = None, review: bool = False):
        if code in out or code not in ix.onet:
            return
        out[code] = {**onet_out(ix, code), "match": match, "match_label": MATCH_LABELS[match],
                     "score": round(float(score), 3), "via": via, "needs_review": review}

    if not q:
        return {"query": q, "items": [], "semantic_used": False}
    m = resolve_career(ix, q)
    if m:
        add(m.onet_code, m.method, 1.0, m.via, m.needs_review)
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
    return {"query": q, "items": list(out.values())[: max(k, TOPK_ONET + 1)], "semantic_used": used}


def list_cip(db: Session, family: str | None = None) -> list[dict]:
    """Mã chọn được (2.143), theo thứ bậc family → series → program; không kèm định nghĩa để danh sách nhẹ.
    family = "11" → chỉ một nhóm."""
    ix = index(db)
    return [cip_out(ix, c, definition=False) for c in sorted(ix.cip)
            if ix.cip[c].selectable and (family is None or ix.cip[c].family_code == family)]


def list_cip_families(db: Session) -> list[dict]:
    """Các nhóm CIP 2 chữ số có ít nhất một mã chọn được, kèm số mã."""
    ix = index(db)
    fam: dict[str, dict] = {}
    for r in ix.cip.values():
        if r.selectable:
            f = fam.setdefault(r.family_code, {"code": r.family_code, "title": r.family_title, "n_programs": 0})
            f["n_programs"] += 1
    return [fam[k] for k in sorted(fam)]


def list_majors(db: Session) -> list[dict]:
    """23 nhóm nghề lớn SOC, kèm số nghề O*NET trong nhóm (dùng làm bước 1 khi duyệt 1.016 nghề)."""
    ix = index(db)
    n: dict[str, int] = {}
    for r in ix.onet.values():
        n[r.soc_major] = n.get(r.soc_major, 0) + 1
    return [{**major_out(ix, c), "n_occupations": n.get(c, 0)} for c in sorted(ix.majors)]


def list_onet(db: Session, major: str | None = None) -> list[dict]:
    """Danh mục 1.016 nghề O*NET-SOC 2019 (không kèm mô tả để danh sách nhẹ); major = "15-0000" → một nhóm."""
    ix = index(db)
    return [{"code": r.code, "title": r.title, "soc_major": r.soc_major, "soc_major_name": ix.majors.get(r.soc_major),
             "description": None}
            for c, r in sorted(ix.onet.items()) if major is None or r.soc_major == major]


# ---------------------------------------------------------------- áp vào hồ sơ khi lưu
def _bad(field: str, message: str, candidates: list | None = None) -> AppError:
    return AppError(422, "taxonomy_unresolved", message, {"field": field, "candidates": candidates or []})


@dataclass
class Choice:
    """Một ngành / nghề đã ra mã, chờ ghi vào hồ sơ."""
    code: str
    raw_input: str | None
    hint: str | None


MAX_CHOICES = M.MAX_PROFILE_CHOICES      # tối đa 5 ngành và 5 nghề mỗi hồ sơ
_KIND_LABEL = {"field": "ngành", "career": "mục tiêu nghề"}


def _existing(p: M.LearnerProfile, kind: str) -> list[tuple[str, str | None, str | None]]:
    """Các lựa chọn đang lưu theo thứ tự: (mã, chữ đã gõ, cách ra mã). Thứ nhất ở learner_profiles, còn lại ở
    learner_profile_extras."""
    if kind == "field":
        out = [(p.field_cip_code, p.field_input, p.field_match)] if p.field_cip_code else []
        return out + [(e.cip_code, e.input_text, e.match_method) for e in p.extras if e.kind == "field"]
    out = [(p.career_onet_code, p.career_input, p.career_match)] if p.career_onet_code else []
    return out + [(e.onet_code, e.input_text, e.match_method) for e in p.extras if e.kind == "career"]


def legacy_field_items(code: str | None, text: str | None, raw_input: str | None, hint: str | None) -> list[dict]:
    """Các trường đơn lẻ cũ (field_cip_code / field_of_study) → danh sách 0 hoặc 1 lựa chọn."""
    if not (code or "").strip() and not (text or "").strip():
        return []
    return [{"code": code, "text": text, "input": raw_input, "match": hint}]


def legacy_career_items(db: Session, code: str | None, major: str | None, text: str | None, raw_input: str | None,
                        hint: str | None) -> list[dict]:
    """Như legacy_field_items cho mục tiêu nghề; giữ các kiểm tra nhóm SOC major của API cũ."""
    code, major = (code or "").strip() or None, (major or "").strip() or None
    if code is None and major is not None:
        raise _bad("career_onet_code", "Mục tiêu nghề phải là 1 trong 1.016 nghề O*NET-SOC 2019; nhóm nghề lớn SOC "
                   "chỉ dùng để duyệt, không lưu riêng. Hãy chọn một nghề cụ thể.")
    if code is not None and major is not None:
        r = index(db).onet.get(code)
        if r is not None and major != r.soc_major:
            raise _bad("career_soc_major", f"Nghề {code} thuộc nhóm {r.soc_major}, không phải {major}.")
    if code is None and not (text or "").strip():
        return []
    return [{"code": code, "text": text, "input": raw_input, "match": hint}]


def resolve_choices(db: Session, p: M.LearnerProfile, kind: str, items: list[dict], err_field) -> list[Choice]:
    """Danh sách lựa chọn người học gửi → mã chuẩn, theo thứ tự, bỏ phần tử rỗng và mã trùng. KHÔNG ghi gì: lỗi 422
    (taxonomy_unresolved) nếu một phần tử không thuộc danh mục, để cả hồ sơ được giữ nguyên.

    - có mã → phải thuộc danh mục (ngành: mã CIP chọn được; nghề: 1 trong 1.016 nghề O*NET);
    - chỉ có chữ → trùng tên một lựa chọn đang lưu thì giữ nguyên; ngược lại phải khớp tất định đúng một mục;
    - err_field(n, "code" | "text") → tên trường báo trong lỗi (API cũ: field_cip_code / field_of_study…)."""
    ix = index(db)
    field = kind == "field"
    table = ix.cip if field else ix.onet
    by_title = {table[c].title: c for c, _, _ in _existing(p, kind) if c in table}
    out: list[Choice] = []
    seen: set[str] = set()
    for n, it in enumerate(items):
        code = (it.get("code") or "").strip() or None
        text = (it.get("text") or "").strip() or None
        raw = (it.get("input") or "").strip()[:255] or None
        hint = it.get("match")
        if code is None and text is None:
            continue
        if code is None:
            if text in by_title:                 # không sửa, đã thuộc danh mục → giữ nguyên
                code = by_title[text]
            else:
                m = resolve_field(ix, text) if field else resolve_career(ix, text)
                if m is None:
                    if field:
                        raise _bad(err_field(n, "text"), f"Ngành “{text}” không thuộc danh mục CIP 2020. Hãy chọn một "
                                   "ngành trong danh sách gợi ý (hoặc để trống).", search_fields(db, text, 8)["items"])
                    raise _bad(err_field(n, "text"), f"Mục tiêu “{text}” không thuộc danh mục O*NET-SOC 2019. Hãy chọn "
                               "một nghề trong danh sách gợi ý (hoặc để trống).", search_careers(db, text, 8)["items"])
                code, raw, hint = (m.cip_code if field else m.onet_code), raw or text, m.method
        r = table.get(code)
        if r is None:
            raise _bad(err_field(n, "code"), f"Mã {code} không có trong danh mục {'CIP 2020' if field else 'O*NET-SOC 2019'}.")
        if field and not r.selectable:
            raise _bad(err_field(n, "code"), f"Mã {code} ({r.title}) không được chọn: mã giữ chỗ hoặc đã dời / xóa ở CIP 2020.")
        if code in seen:
            continue
        seen.add(code)
        out.append(Choice(code, raw, hint))
    if len(out) > MAX_CHOICES:
        raise _bad(err_field(MAX_CHOICES, "code"), f"Chỉ chọn tối đa {MAX_CHOICES} {_KIND_LABEL[kind]}.")
    return out


def write_choices(db: Session, p: M.LearnerProfile, kind: str, choices: list[Choice]) -> None:
    """Ghi danh sách đã kiểm (resolve_choices): lựa chọn thứ nhất → cột của learner_profiles, các lựa chọn sau →
    learner_profile_extras (vị trí 2…). Chữ hiển thị luôn là tên chuẩn của mã. Mã đã lưu mà người học không chọn lại
    trong phiên (không gửi chữ đã gõ) giữ nguyên chữ đã gõ và cách ra mã cũ."""
    ix = index(db)
    field = kind == "field"
    cur = {c: (inp, mm) for c, inp, mm in _existing(p, kind)}

    def meta(ch: Choice) -> tuple[str | None, str]:
        if ch.raw_input is None and ch.code in cur:
            return cur[ch.code]
        m = (resolve_field(ix, ch.raw_input) if field else resolve_career(ix, ch.raw_input)) if ch.raw_input else None
        same = m is not None and (m.cip_code if field else m.onet_code) == ch.code
        return ch.raw_input, (m.method if same else (ch.hint if ch.hint in CLIENT_MATCH_HINTS | set(MATCH_LABELS)
                                                      else "user_pick"))

    metas = [meta(c) for c in choices]
    if field:
        c0 = choices[0] if choices else None
        p.field_cip_code = c0.code if c0 else None
        p.field_of_study = ix.cip[c0.code].title if c0 else None
        p.field_input, p.field_match = metas[0] if c0 else (None, None)
    else:
        c0 = choices[0] if choices else None
        r = ix.onet[c0.code] if c0 else None
        p.career_onet_code, p.career_soc_major, p.career_goal = (r.code, r.soc_major, r.title) if r else (None, None, None)
        p.career_input, p.career_match = metas[0] if c0 else (None, None)
    old = [e for e in p.extras if e.kind == kind]
    new = [(pos, c.code, *mt) for pos, (c, mt) in enumerate(zip(choices[1:], metas[1:]), start=2)]
    if [(e.position, e.cip_code if field else e.onet_code, e.input_text, e.match_method) for e in old] == new:
        return                                   # bổ sung không đổi
    for e in old:
        p.extras.remove(e)
    if old:
        db.flush()                               # xóa trước khi thêm: (user, kind, position) và mã là duy nhất
    for pos, code, inp, mm in new:
        p.extras.append(M.LearnerProfileExtra(kind=kind, position=pos, cip_code=code if field else None,
                                              onet_code=None if field else code, input_text=inp, match_method=mm))


def choice_titles(p: M.LearnerProfile, db: Session) -> tuple[list[str], list[str]]:
    """(tên các ngành, tên các mục tiêu nghề) đã chọn, theo thứ tự – tên chuẩn của mã."""
    try:
        ix = index(db)
    except AppError:
        return ([p.field_of_study] if p.field_of_study else []), ([p.career_goal] if p.career_goal else [])
    return ([ix.cip[c].title for c, _, _ in _existing(p, "field") if c in ix.cip],
            [ix.onet[c].title for c, _, _ in _existing(p, "career") if c in ix.onet])


def profile_view(db: Session, p: M.LearnerProfile) -> dict:
    """Phần danh mục của hồ sơ để hiển thị (mã, thứ bậc, cách ra mã, trạng thái chuẩn hóa)."""
    try:
        ix = index(db)
    except AppError:
        return {"available": False}
    field_state = "ok" if p.field_cip_code else "empty"          # chữ luôn đi kèm mã (CHECK *_coded)
    career_state = "ok" if p.career_onet_code else "empty"
    return {
        "available": True,
        "field_cip": cip_out(ix, p.field_cip_code),
        "field_input": p.field_input, "field_match": p.field_match,
        "field_match_label": MATCH_LABELS.get(p.field_match or "", None),
        "field_state": field_state,
        "career_onet": onet_out(ix, p.career_onet_code),
        "career_soc_major": major_out(ix, p.career_soc_major),
        "career_input": p.career_input, "career_match": p.career_match,
        "career_match_label": MATCH_LABELS.get(p.career_match or "", None),
        "career_state": career_state,
        # mọi lựa chọn theo thứ tự (phần tử đầu = field_cip / career_onet ở trên) – giao diện chọn nhiều
        "fields": [{"field": cip_out(ix, c), "input": inp, "match": mm, "match_label": MATCH_LABELS.get(mm or "", None)}
                   for c, inp, mm in _existing(p, "field") if c in ix.cip],
        "careers": [{"onet": onet_out(ix, c), "major": major_out(ix, ix.onet[c].soc_major), "input": inp, "match": mm,
                     "match_label": MATCH_LABELS.get(mm or "", None)}
                    for c, inp, mm in _existing(p, "career") if c in ix.onet],
        "max_choices": MAX_CHOICES,
    }
