"""Migration: ràng buộc Ngành → CIP 2020 và Mục tiêu nghề → O*NET-SOC 2019 cho hồ sơ người học.

    python -m scripts.migrate_taxonomy status                 # xem trạng thái (không ghi gì)
    python -m scripts.migrate_taxonomy apply                  # backup → tạo bảng danh mục → nạp dữ liệu → vector → gán mã
    python -m scripts.migrate_taxonomy apply --alt-vectors    # + mã hóa ~62 nghìn chức danh thay thế (≈70 phút CPU)
    python -m scripts.migrate_taxonomy sync                   # chỉ đồng bộ văn bản hồ sơ theo mã (có backup)
    python -m scripts.migrate_taxonomy curate                 # áp curated_texts.json lên DB (backup + vector mã đổi)
    python -m scripts.migrate_taxonomy rollback               # khôi phục văn bản từ backup, gỡ cột + bảng danh mục

Nguồn dữ liệu (backend/data/taxonomy/):
- CIPCode2020_nces.csv           file gốc NCES (https://nces.ed.gov/ipeds/cipcode/Files/CIPCode2020.csv)
- cip_2020.csv                   2.325 mã 6 chữ số làm sạch từ file trên + thứ bậc family › series; selectable = false
                                 cho mã "Reserved" và mã "Moved to" / "Deleted" (còn 2.143 mã chọn được)
- nganh_cip.json                 bảng tra ngành → CIP của notebook BaoCao54_Final_can_bang (69 giá trị gốc)
- onet_soc_2019_occupations.csv  1.016 nghề O*NET-SOC 2019 (O*NET 31.0, 08/2026) = 867 nghề chi tiết SOC 2018 (.00)
                                 + 149 nghề con O*NET; nạp mã, tên, mô tả, nghề chi tiết SOC, nhóm lớn SOC (23)
- onet_job_titles.txt            Job Titles (54.269 dòng, trước đây gọi là Alternate Titles)  ┐ chức danh thay thế,
- onet_reported_titles.txt       Sample of Reported Titles (8.189 dòng)                      ┘ chỉ dùng để tra mã
- curated_texts.json             văn bản bổ sung (scripts/build_curated_taxonomy.py): định nghĩa mới của 236 mã CIP
                                 "Other" / chip Suggested và mô tả nghề bổ sung của 2 nghề – áp lên bản gốc khi nạp
                                 (load_sources) hoặc bằng lệnh curate; file NCES / O*NET gốc giữ nguyên
- mo_ta_nghe.json                bảng tra mục tiêu → nghề O*NET của notebook BaoCao54_Final_can_bang (67 giá trị gốc,
                                 2.212/2.284 người) – ưu tiên trước mọi cách khớp khác, như nganh_cip.json.
                                 Bảng tra gom nhóm cũ (Kaggle, LLM đoán) không dùng: notebook không lấy các dòng đó.

Gán mã cho hồ sơ đã có (mọi tài khoản, dataset lẫn web):
- backfill: tài khoản dataset – gán lại mã từ CHỮ GỐC (field_input / career_input) mỗi lần chạy, để mã luôn theo
  bảng tra hiện hành; tài khoản web – chỉ gán mã cho giá trị chưa có mã.
- sync_text: field_of_study / career_goal = TÊN CHUẨN của mã; chữ gốc chuyển sang field_input / career_input.
  Chữ không khớp được → chuyển sang *_input, xóa khỏi field_of_study / career_goal (giao diện hiện ô chọn).
  Mô hình không đổi: chunk hồ sơ lấy theo mã (định nghĩa CIP, mô tả O*NET), không lấy theo chữ.
- add_checks: ck_profile_field_coded / ck_profile_career_onet / ck_profile_major_from_onet – có chữ thì phải có mã;
  mục tiêu nghề luôn là 1 trong 1.016 nghề (nhóm SOC major chỉ suy từ mã nghề).
Backup backups/taxonomy_migration_<ts>.json để rollback. Chạy lại nhiều lần vẫn an toàn.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from sqlalchemy import inspect, select, text  # noqa: E402
from sqlalchemy.dialects.postgresql import insert  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.services import taxonomy_service as T  # noqa: E402

log = logging.getLogger("migrate_taxonomy")
DATA = ROOT / "data" / "taxonomy"
BACKUP_DIR = ROOT / "backups"
TABLES = [M.CipProgram.__table__, M.SocMajorGroup.__table__, M.OnetOccupation.__table__, M.OnetAltTitle.__table__,
          M.TaxonomyAlias.__table__]
NEW_COLUMNS = {
    "field_cip_code": "VARCHAR(7) REFERENCES cip_programs(code)",
    "career_onet_code": "VARCHAR(10) REFERENCES onet_occupations(code)",
    "career_soc_major": "VARCHAR(7) REFERENCES soc_major_groups(code)",
    "field_input": "VARCHAR(255)", "career_input": "VARCHAR(255)",
    "field_match": "VARCHAR(20)", "career_match": "VARCHAR(20)",
}
OBSOLETE_CHECKS = ["ck_profile_career_coded"]          # cho phép "chỉ nhóm nghề" – đã bỏ
CHECKS = {
    "ck_profile_cip_format": "field_cip_code IS NULL OR field_cip_code ~ '^[0-9]{2}\\.[0-9]{4}$'",
    "ck_profile_onet_major": "career_onet_code IS NULL OR career_soc_major = left(career_onet_code, 2) || '-0000'",
    "ck_profile_field_coded": "field_of_study IS NULL OR field_cip_code IS NOT NULL",
    "ck_profile_career_onet": "career_goal IS NULL OR career_onet_code IS NOT NULL",
    "ck_profile_major_from_onet": "career_soc_major IS NULL OR career_onet_code IS NOT NULL",
}


# ---------------------------------------------------------------- trạng thái
def state() -> dict:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    cols = {c["name"] for c in insp.get_columns("learner_profiles")}
    out: dict = {"tables": {t.name: t.name in tables for t in TABLES},
                 "profile_columns": {c: c in cols for c in NEW_COLUMNS}}
    with engine.connect() as c:
        out["row_counts"] = {t.name: c.execute(text(f"SELECT count(*) FROM {t.name}")).scalar()
                             for t in TABLES if t.name in tables}
        if "cip_programs" in tables:
            out["vectors"] = {
                "cip": c.execute(text("SELECT count(*) FROM cip_programs WHERE vector IS NOT NULL")).scalar(),
                "onet_doc": c.execute(text("SELECT count(*) FROM onet_occupations WHERE vector_doc IS NOT NULL")).scalar(),
                "onet_title": c.execute(text("SELECT count(*) FROM onet_occupations WHERE vector_title IS NOT NULL")).scalar(),
                "alt_titles": c.execute(text("SELECT count(*) FROM onet_alt_titles WHERE vector IS NOT NULL")).scalar(),
            }
        if all(out["profile_columns"].values()):
            q = """SELECT u.is_dataset_user AS ds,
                          count(*) FILTER (WHERE p.field_of_study IS NOT NULL) AS field_text,
                          count(*) FILTER (WHERE p.field_cip_code IS NOT NULL) AS field_code,
                          count(*) FILTER (WHERE p.career_goal IS NOT NULL) AS career_text,
                          count(*) FILTER (WHERE p.career_onet_code IS NOT NULL) AS career_onet,
                          count(*) FILTER (WHERE p.career_input IS NOT NULL AND p.career_onet_code IS NULL) AS career_uncoded
                   FROM learner_profiles p JOIN users u ON u.id = p.user_id GROUP BY u.is_dataset_user"""
            out["profiles"] = {("dataset" if r.ds else "web"): {k: v for k, v in r._mapping.items() if k != "ds"}
                               for r in c.execute(text(q))}
            out["distinct_codes"] = {
                "cip": c.execute(text("SELECT count(DISTINCT field_cip_code) FROM learner_profiles")).scalar(),
                "onet": c.execute(text("SELECT count(DISTINCT career_onet_code) FROM learner_profiles")).scalar(),
            }
    return out


# ---------------------------------------------------------------- đọc file nguồn
def _csv(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _tsv(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def load_sources() -> dict:
    cip = _csv("cip_2020.csv")
    occ = _csv("onet_soc_2019_occupations.csv")
    codes = {r["onet_code"] for r in occ}
    # chức danh thay thế = Job Title + Short Title + Reported Job Title (như notebook, cell 12)
    alt: dict[tuple[str, str], None] = {}
    for r in _tsv("onet_job_titles.txt"):
        for t in (r.get("Job Title") or r.get("Alternate Title"), r.get("Short Title")):
            if t:
                alt[(r["O*NET-SOC Code"], t.strip())] = None
    for r in _tsv("onet_reported_titles.txt"):
        t = r.get("Reported Job Title") or r.get("Job Title")
        if t:
            alt[(r["O*NET-SOC Code"], t.strip())] = None
    alts = [(c, t) for c, t in alt if c in codes and t and t.lower() not in ("n/a", "na", "none") and len(t) <= 255]
    map_field = json.loads((DATA / "nganh_cip.json").read_text(encoding="utf-8"))
    map_career_nb = json.loads((DATA / "mo_ta_nghe.json").read_text(encoding="utf-8"))
    cur = curated()
    for r in cip:
        if r["code"] in cur["cip"]:
            r["definition"] = cur["cip"][r["code"]]["text"]
    for r in occ:
        if r["onet_code"] in cur["onet"]:
            r["mo_ta"] = cur["onet"][r["onet_code"]]["text"]
    return {"cip": cip, "occ": occ, "alts": alts, "map_field": map_field, "map_career_nb": map_career_nb}


def curated() -> dict:
    """curated_texts.json → {"cip": {mã: mục}, "onet": {mã: mục}}; không có file → rỗng (dùng nguyên bản gốc)."""
    p = DATA / "curated_texts.json"
    if not p.exists():
        return {"cip": {}, "onet": {}}
    d = json.loads(p.read_text(encoding="utf-8"))
    return {"cip": d.get("cip", {}), "onet": d.get("onet", {})}


def curate() -> None:
    """Áp curated_texts.json lên cip_programs.definition / onet_occupations.description đang có trong DB, không nạp lại
    danh mục. Backup văn bản + vector cũ của mọi mã sẽ đổi (backups/taxonomy_curate_<ts>.json), rồi mã hóa lại vector
    bge-m3 của đúng các mã đó (cùng văn bản như encode_vectors). Chunk hồ sơ của người học tự mã hóa lại ở lần gợi ý sau
    (hybrid_service.sync_profile_chunks so văn bản). Văn bản đích = bản gốc + curated_texts.json cho MỌI mã, nên mã bị bỏ
    khỏi file sẽ về lại văn bản gốc. Chạy lại nhiều lần vẫn an toàn: mã đã đúng văn bản thì bỏ qua."""
    from app.services.ai_runtime import runtime
    cur = curated()
    want_cip = {r["code"]: (cur["cip"].get(r["code"]) or {}).get("text") or r["definition"] for r in _csv("cip_2020.csv")}
    want_occ = {r["onet_code"]: (cur["onet"].get(r["onet_code"]) or {}).get("text") or r["mo_ta"] or None
                for r in _csv("onet_soc_2019_occupations.csv")}
    with SessionLocal() as db:
        cips = [r for r in db.execute(select(M.CipProgram)).scalars()
                if r.code in want_cip and (r.definition or "") != (want_cip[r.code] or "")]
        occs = [r for r in db.execute(select(M.OnetOccupation)).scalars()
                if r.code in want_occ and (r.description or "") != (want_occ[r.code] or "")]
        if not cips and not occs:
            log.info("curate: DB đã khớp curated_texts.json – không có gì để đổi")
            return
        BACKUP_DIR.mkdir(exist_ok=True)
        path = BACKUP_DIR / f"taxonomy_curate_{datetime.now():%Y%m%d_%H%M%S}.json"
        path.write_text(json.dumps({
            "created_at": datetime.now().isoformat(),
            "note": "Khôi phục: ghi lại definition / description và vector của từng mã.",
            "cip": [{"code": r.code, "definition": r.definition,
                     "vector": None if r.vector is None else [float(x) for x in r.vector]} for r in cips],
            "onet": [{"code": r.code, "description": r.description,
                      "vector_doc": None if r.vector_doc is None else [float(x) for x in r.vector_doc]} for r in occs],
        }, ensure_ascii=False), encoding="utf-8")
        log.info("Backup %d CIP + %d O*NET → %s", len(cips), len(occs), path)
        for r in cips:
            r.definition = want_cip[r.code]
        for r in occs:
            r.description = want_occ[r.code]
        t = time.time()
        if cips:
            E = runtime.encoder.encode([T.cip_doc(r.title, r.series_title, r.family_title, r.definition) for r in cips],
                                       batch_size=16).astype(np.float32)
            for r, v in zip(cips, E):
                r.vector = v
        if occs:
            E = runtime.encoder.encode([f"{r.title}. {r.description or ''}" for r in occs], batch_size=16).astype(np.float32)
            for r, v in zip(occs, E):
                r.vector_doc = v
        db.commit()
        log.info("curate: %d định nghĩa CIP, %d mô tả O*NET, vector %.0f s", len(cips), len(occs), time.time() - t)
    T.reset_index()


# ---------------------------------------------------------------- lược đồ
def create_schema() -> None:
    Base.metadata.create_all(engine, tables=TABLES)
    with engine.begin() as c:
        for col, ddl in NEW_COLUMNS.items():
            c.execute(text(f"ALTER TABLE learner_profiles ADD COLUMN IF NOT EXISTS {col} {ddl}"))
        # nhóm nhỏ / nhóm nghề SOC từng được suy bằng cách cắt mã – sai với SOC 2018 (113 / 460 thay vì 98 / 459) → bỏ
        c.execute(text("ALTER TABLE onet_occupations DROP COLUMN IF EXISTS soc_broad"))
        c.execute(text("ALTER TABLE onet_occupations DROP COLUMN IF EXISTS soc_minor"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_learner_profiles_cip ON learner_profiles (field_cip_code)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_learner_profiles_onet ON learner_profiles (career_onet_code)"))
    log.info("Lược đồ: %s + %d cột learner_profiles", ", ".join(t.name for t in TABLES), len(NEW_COLUMNS))


def _upsert(c, table, rows: list[dict], keys: list[str], batch: int = 2000) -> None:
    for i in range(0, len(rows), batch):
        part = rows[i:i + batch]
        st = insert(table).values(part)
        upd = {k: st.excluded[k] for k in part[0] if k not in keys}
        c.execute(st.on_conflict_do_update(index_elements=keys, set_=upd) if upd else st.on_conflict_do_nothing())


def seed(src: dict) -> None:
    with engine.begin() as c:
        _upsert(c, M.SocMajorGroup.__table__, [{"code": f"{k}-0000", "name": v} for k, v in T.SOC_MAJOR.items()], ["code"])
        _upsert(c, M.CipProgram.__table__, [
            {"code": r["code"], "title": r["title"], "definition": r["definition"], "series_code": r["series_code"],
             "series_title": r["series_title"], "family_code": r["family_code"], "family_title": r["family_title"],
             "action": r["action"] or None, "cross_references": r["cross_references"] or None,
             "examples": r["examples"] or None, "selectable": r["selectable"] == "True"} for r in src["cip"]], ["code"])
        _upsert(c, M.OnetOccupation.__table__, [
            {"code": r["onet_code"], "title": r["onet_ten"], "description": r["mo_ta"] or None,
             "soc_detailed": r["onet_code"][:7], "soc_major": r["onet_code"][:2] + "-0000"} for r in src["occ"]], ["code"])
        _upsert(c, M.OnetAltTitle.__table__, [{"onet_code": code, "title": t, "title_key": T.goal_key(t)}
                                              for code, t in src["alts"]], ["onet_code", "title"])
        # bảng tra: quy ước dự án (CIP) + bảng tra ngành → CIP của notebook (nganh_cip.json)
        n_by_text = dict(c.execute(text(
            "SELECT p.field_of_study, count(*) FROM learner_profiles p JOIN users u ON u.id = p.user_id "
            "WHERE u.is_dataset_user AND p.field_of_study IS NOT NULL GROUP BY 1")).all())
        alias: dict[tuple[str, str], dict] = {}
        for k, code in T.QUY_TAC_NGANH.items():
            alias[("field", k)] = {"kind": "field", "key": k, "raw_example": None, "cip_code": code, "onet_code": None,
                                   "soc_major": None, "method": "quy_tac", "needs_review": False, "n_learners": 0}
        for raw, v in src["map_field"].items():
            k = T.nganh_key(raw)
            if not k or not v.get("cip"):
                continue
            a = alias.setdefault(("field", k), {"kind": "field", "key": k, "raw_example": raw[:255], "cip_code": v["cip"],
                                                "onet_code": None, "soc_major": None, "method": "notebook",
                                                "needs_review": False, "n_learners": 0})
            if a["cip_code"] != v["cip"]:
                raise SystemExit(f"Quy ước dự án lệch bảng tra notebook: {raw!r} → {a['cip_code']} ≠ {v['cip']}")
            a["n_learners"] += int(n_by_text.get(raw, 0))
            a["raw_example"] = a["raw_example"] or raw[:255]
        # mục tiêu: bảng tra notebook (mo_ta_nghe.json, theo TÊN nghề O*NET)
        code_of = {r["onet_ten"]: r["onet_code"] for r in src["occ"]}
        n_goal = dict(c.execute(text(
            "SELECT COALESCE(p.career_input, p.career_goal), count(*) FROM learner_profiles p JOIN users u ON u.id = p.user_id "
            "WHERE u.is_dataset_user AND COALESCE(p.career_input, p.career_goal) IS NOT NULL GROUP BY 1")).all())
        for raw, v in src["map_career_nb"].items():
            k, onet = T.goal_key(raw), code_of.get(v["ten"])
            if not k or not onet:
                raise SystemExit(f"Bảng tra nghề notebook: {raw!r} → {v['ten']!r} không có trong O*NET-SOC 2019")
            a = alias.setdefault(("career", k), {"kind": "career", "key": k[:255], "raw_example": raw[:255], "cip_code": None,
                                                 "onet_code": onet, "soc_major": onet[:2] + "-0000", "method": "notebook",
                                                 "needs_review": False, "n_learners": 0})
            if a["onet_code"] != onet:
                raise SystemExit(f"Bảng tra nghề notebook mâu thuẫn: {raw!r} → {a['onet_code']} ≠ {onet}")
            a["n_learners"] += int(n_goal.get(raw, 0))
        c.execute(text("DELETE FROM taxonomy_aliases"))      # nạp lại trọn vẹn: không sót dòng của bảng tra cũ
        _upsert(c, M.TaxonomyAlias.__table__, list(alias.values()), ["kind", "key"])
    log.info("Đã nạp: %d CIP, %d SOC major, %d O*NET, %d chức danh thay thế, %d alias",
             len(src["cip"]), len(T.SOC_MAJOR), len(src["occ"]), len(src["alts"]), len(alias))


# ---------------------------------------------------------------- vector bge-m3 (cache theo nội dung văn bản)
def _encode_cached(name: str, texts: list[str], batch_size: int = 32) -> np.ndarray:
    from recsys import config as RC
    from app.services.ai_runtime import runtime
    h = hashlib.sha1(("\n".join(texts) + RC.EMBED_MODEL).encode()).hexdigest()[:12]
    cache = get_settings().artifacts_dir / f"taxonomy_{name}_{h}.npy"
    if cache.exists():
        return np.load(cache)
    t = time.time()
    E = runtime.encoder.encode(texts, batch_size=batch_size).astype(np.float32)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, E)
    log.info("Mã hóa %s: %d văn bản, %.0f s → %s", name, len(texts), time.time() - t, cache.name)
    return E


def encode_vectors(alt_vectors: bool) -> None:
    with SessionLocal() as db:
        cip = db.execute(select(M.CipProgram.code, M.CipProgram.title, M.CipProgram.series_title,
                                M.CipProgram.family_title, M.CipProgram.definition)
                         .where(M.CipProgram.selectable.is_(True)).order_by(M.CipProgram.code)).all()
        E = _encode_cached("cip", [T.cip_doc(t, st, ft, d) for _, t, st, ft, d in cip])
        for (code, *_), v in zip(cip, E):
            db.get(M.CipProgram, code).vector = v
        occ = db.execute(select(M.OnetOccupation.code, M.OnetOccupation.title, M.OnetOccupation.description)
                         .order_by(M.OnetOccupation.code)).all()
        Ed = _encode_cached("onet_doc", [f"{t}. {d or ''}" for _, t, d in occ])
        Et = _encode_cached("onet_title", [t for _, t, _ in occ], batch_size=128)
        for (code, *_), vd, vt in zip(occ, Ed, Et):
            o = db.get(M.OnetOccupation, code)
            o.vector_doc, o.vector_title = vd, vt
        db.commit()
        log.info("Vector: %d CIP, %d O*NET (tên + mô tả, riêng tên)", len(cip), len(occ))
        if not alt_vectors:
            return
        from app.services.ai_runtime import runtime
        todo = db.execute(select(M.OnetAltTitle.id, M.OnetAltTitle.title).where(M.OnetAltTitle.vector.is_(None))
                          .order_by(M.OnetAltTitle.id)).all()
        log.info("Mã hóa %d chức danh thay thế (có thể dừng giữa chừng, chạy lại sẽ làm tiếp)…", len(todo))
        t0, B = time.time(), 1024
        for i in range(0, len(todo), B):
            part = todo[i:i + B]
            V = runtime.encoder.encode([t for _, t in part], batch_size=128).astype(np.float16)
            for (aid, _), v in zip(part, V):
                db.execute(M.OnetAltTitle.__table__.update().where(M.OnetAltTitle.id == aid).values(vector=v))
            db.commit()
            done = i + len(part)
            log.info("  %d/%d (%.0f s, còn ~%.0f phút)", done, len(todo), time.time() - t0,
                     (time.time() - t0) / done * (len(todo) - done) / 60)
        with engine.begin() as c:
            c.execute(text("CREATE INDEX IF NOT EXISTS ix_onet_alt_titles_vec ON onet_alt_titles "
                           "USING hnsw (vector halfvec_cosine_ops)"))


# ---------------------------------------------------------------- gán mã cho hồ sơ đã có
def backfill() -> dict:
    """Dataset: gán lại mã cho MỌI hồ sơ từ chữ gốc (*_input, hoặc chữ đang lưu nếu chưa có *_input).
    Web: chỉ gán cho giá trị chưa có mã (người học đã tự chọn thì giữ nguyên)."""
    T.reset_index()
    stats: dict = {"field": {}, "career": {}}
    count = lambda part, tag: stats[part].__setitem__(tag, stats[part].get(tag, 0) + 1)  # noqa: E731
    with SessionLocal() as db:
        ix = T.index(db)
        for p, ds in db.execute(select(M.LearnerProfile, M.User.is_dataset_user)
                                .join(M.User, M.User.id == M.LearnerProfile.user_id)).all():
            who = "dataset" if ds else "web"
            # ---- ngành
            if ds:
                raw = p.field_input or p.field_of_study
                if raw:
                    m = T.resolve_field(ix, raw)
                    count("field", f"dataset:{m.method if m else 'unresolved'}")
                    p.field_input = raw
                    p.field_cip_code, p.field_match = (m.cip_code, m.method) if m else (None, None)
                    p.field_of_study = ix.cip[m.cip_code].title if m else None
            elif p.field_of_study and not p.field_cip_code:
                for t in [x for x in (p.field_input, p.field_of_study) if x]:
                    m = T.resolve_field(ix, t)
                    if m:
                        p.field_cip_code, p.field_input, p.field_match = m.cip_code, t, m.method
                        p.field_of_study = ix.cip[m.cip_code].title
                        break
                count("field", f"web:{m.method if m else 'unresolved'}")
            # ---- mục tiêu nghề (luôn là 1 nghề O*NET)
            if ds:
                raw = p.career_input or p.career_goal
                if raw:
                    m = T.resolve_career(ix, raw)
                    count("career", f"dataset:{m.method if m else 'unresolved'}")
                    p.career_input = raw
                    p.career_onet_code, p.career_soc_major, p.career_match = (
                        (m.onet_code, m.soc_major, m.method) if m else (None, None, None))
                    p.career_goal = ix.onet[m.onet_code].title if m else None
            elif p.career_goal and not p.career_onet_code:
                for t in [x for x in (p.career_input, p.career_goal) if x]:
                    m = T.resolve_career(ix, t)
                    if m:
                        p.career_onet_code, p.career_soc_major, p.career_input = m.onet_code, m.soc_major, t
                        p.career_match, p.career_goal = m.method, ix.onet[m.onet_code].title
                        break
                count("career", f"web:{m.method if m else 'unresolved'}")
        db.commit()
    log.info("Gán mã hồ sơ: ngành %s | mục tiêu %s", stats["field"], stats["career"])
    return stats


def sync_text() -> dict:
    """Văn bản hồ sơ = tên chuẩn của mã; chữ gốc giữ ở *_input; chữ không có mã → chuyển sang *_input."""
    with engine.begin() as c:
        n = {
            "field_renamed": c.execute(text(
                "UPDATE learner_profiles p SET field_input = COALESCE(p.field_input, p.field_of_study), field_of_study = cp.title "
                "FROM cip_programs cp WHERE cp.code = p.field_cip_code AND p.field_of_study IS DISTINCT FROM cp.title")).rowcount,
            "field_uncoded_cleared": c.execute(text(
                "UPDATE learner_profiles SET field_input = COALESCE(field_input, field_of_study), field_of_study = NULL, "
                "field_match = NULL WHERE field_cip_code IS NULL AND field_of_study IS NOT NULL")).rowcount,
            "career_renamed": c.execute(text(
                "UPDATE learner_profiles p SET career_input = COALESCE(p.career_input, p.career_goal), career_goal = o.title, "
                "career_soc_major = o.soc_major FROM onet_occupations o WHERE o.code = p.career_onet_code "
                "AND (p.career_goal IS DISTINCT FROM o.title OR p.career_soc_major IS DISTINCT FROM o.soc_major)")).rowcount,
            "career_uncoded_cleared": c.execute(text(       # không có nghề cụ thể (kể cả hồ sơ cũ chỉ có nhóm SOC major)
                "UPDATE learner_profiles SET career_input = COALESCE(career_input, career_goal), career_goal = NULL, "
                "career_soc_major = NULL, career_match = NULL WHERE career_onet_code IS NULL "
                "AND (career_goal IS NOT NULL OR career_soc_major IS NOT NULL)")).rowcount,
        }
    log.info("Đồng bộ văn bản hồ sơ: %s", n)
    return n


def add_checks() -> None:
    with engine.begin() as c:
        for name in OBSOLETE_CHECKS:
            c.execute(text(f"ALTER TABLE learner_profiles DROP CONSTRAINT IF EXISTS {name}"))
        for name, cond in CHECKS.items():
            if not c.execute(text("SELECT 1 FROM pg_constraint WHERE conname = :n"), {"n": name}).scalar():
                c.execute(text(f"ALTER TABLE learner_profiles ADD CONSTRAINT {name} CHECK ({cond})"))
    log.info("Ràng buộc: %s", ", ".join(CHECKS))


def backup() -> Path:
    BACKUP_DIR.mkdir(exist_ok=True)
    cols = {c["name"] for c in inspect(engine).get_columns("learner_profiles")}
    extra = [c for c in NEW_COLUMNS if c in cols]
    with engine.connect() as c:
        rows = [dict(r._mapping) for r in c.execute(text(
            "SELECT user_id, field_of_study, career_goal" + "".join(f", {x}" for x in extra) +
            " FROM learner_profiles WHERE field_of_study IS NOT NULL OR career_goal IS NOT NULL ORDER BY user_id"))]
    path = BACKUP_DIR / f"taxonomy_migration_{datetime.now():%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps({"created_at": datetime.now().isoformat(), "profiles": rows}, ensure_ascii=False, indent=0),
                    encoding="utf-8")
    log.info("Backup %d hồ sơ → %s", len(rows), path)
    return path


def apply(alt_vectors: bool, skip_vectors: bool) -> None:
    backup()
    create_schema()
    seed(load_sources())
    if not skip_vectors:
        encode_vectors(alt_vectors)
    backfill()
    sync_text()
    add_checks()
    from scripts.init_db import export_ddl
    export_ddl(ROOT.parent / "database" / "schema.sql")
    print(json.dumps(state(), ensure_ascii=False, indent=2))


def rollback(backup_file: str | None) -> None:
    files = sorted(BACKUP_DIR.glob("taxonomy_migration_*.json"))
    path = Path(backup_file) if backup_file else (files[0] if files else None)   # bản đầu tiên = trước lần apply đầu
    with engine.begin() as c:
        for name in CHECKS:              # gỡ ràng buộc trước khi trả chữ cũ (có thể chưa có mã) về
            c.execute(text(f"ALTER TABLE learner_profiles DROP CONSTRAINT IF EXISTS {name}"))
        if path and path.exists():
            rows = json.loads(path.read_text(encoding="utf-8"))["profiles"]
            for r in rows:
                c.execute(text("UPDATE learner_profiles SET field_of_study = :f, career_goal = :g WHERE user_id = :u"),
                          {"f": r["field_of_study"], "g": r["career_goal"], "u": r["user_id"]})
            log.info("Khôi phục văn bản %d hồ sơ từ %s", len(rows), path.name)
        for col in NEW_COLUMNS:
            c.execute(text(f"ALTER TABLE learner_profiles DROP COLUMN IF EXISTS {col}"))
        for t in reversed(TABLES):
            c.execute(text(f"DROP TABLE IF EXISTS {t.name}"))
    log.info("Đã gỡ cột + bảng danh mục. Lưu ý: models.py vẫn khai báo chúng – rollback mã nguồn nếu muốn dùng bản cũ.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "sync", "curate", "rollback"])
    ap.add_argument("--alt-vectors", action="store_true", help="mã hóa cả chức danh thay thế (lâu)")
    ap.add_argument("--skip-vectors", action="store_true", help="không mã hóa (chỉ gợi ý theo chữ)")
    ap.add_argument("--backup-file", help="file backup dùng cho rollback (mặc định: bản sớm nhất)")
    a = ap.parse_args()
    if a.action == "status":
        print(json.dumps(state(), ensure_ascii=False, indent=2, default=str))
    elif a.action == "apply":
        apply(a.alt_vectors, a.skip_vectors)
    elif a.action == "curate":
        curate()
    elif a.action == "sync":
        backup()
        sync_text()
        add_checks()
        from scripts.init_db import export_ddl
        export_ddl(ROOT.parent / "database" / "schema.sql")
        print(json.dumps(state(), ensure_ascii=False, indent=2, default=str))
    else:
        rollback(a.backup_file)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
