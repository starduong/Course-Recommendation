"""Migration: ràng buộc Ngành → ISCED-F 2013 và Mục tiêu nghề → O*NET-SOC 2019 cho hồ sơ người học.

    python -m scripts.migrate_taxonomy status                 # xem trạng thái (không ghi gì)
    python -m scripts.migrate_taxonomy apply                  # backup → tạo bảng danh mục → nạp dữ liệu → vector → gán mã
    python -m scripts.migrate_taxonomy apply --alt-vectors    # + mã hóa ~62 nghìn chức danh thay thế (≈70 phút CPU)
    python -m scripts.migrate_taxonomy rollback               # khôi phục văn bản từ backup, gỡ cột + bảng danh mục

Nguồn dữ liệu (backend/data/taxonomy/, chép từ D:/DATN/grouping):
- isced_f_2013.csv               110 mã ISCED-F 2013 detailed (kèm 9999 Field unknown – không cho chọn)
- onet_soc_2019_occupations.csv  1.016 nghề O*NET-SOC 2019 (db 31.0) + thứ bậc SOC
- onet_job_titles.txt            Alternate Titles (O*NET 31.0)    ┐ chức danh thay thế, như notebook
- onet_reported_titles.txt       Sample of Reported Titles        ┘
- bang_tra_nganh.csv / bang_tra_muctieu.csv   kết quả notebook Kaggle (giá trị gốc → mã) → bảng taxonomy_aliases

Gán mã cho hồ sơ đã có:
- Tài khoản dataset: GIỮ NGUYÊN văn bản gốc (vector User Profile phải khớp notebook), chỉ thêm mã + field_match.
- Tài khoản web: khớp tất định được → đổi văn bản sang tên chuẩn; không khớp → giữ chữ cũ, chưa có mã
  (giao diện yêu cầu chọn lại). Backup backups/taxonomy_migration_<ts>.json để rollback.
Chạy lại nhiều lần vẫn an toàn (upsert, chỉ gán mã cho hồ sơ chưa có mã).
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
TABLES = [M.IscedField.__table__, M.SocMajorGroup.__table__, M.OnetOccupation.__table__, M.OnetAltTitle.__table__,
          M.TaxonomyAlias.__table__]
NEW_COLUMNS = {
    "field_isced_code": "VARCHAR(4) REFERENCES isced_fields(code)",
    "career_onet_code": "VARCHAR(10) REFERENCES onet_occupations(code)",
    "career_soc_major": "VARCHAR(7) REFERENCES soc_major_groups(code)",
    "field_input": "VARCHAR(255)", "career_input": "VARCHAR(255)",
    "field_match": "VARCHAR(20)", "career_match": "VARCHAR(20)",
}
CHECKS = {
    "ck_profile_isced_known": "field_isced_code IS NULL OR field_isced_code <> '9999'",
    "ck_profile_onet_major": "career_onet_code IS NULL OR career_soc_major = left(career_onet_code, 2) || '-0000'",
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
        if "isced_fields" in tables:
            out["vectors"] = {
                "isced": c.execute(text("SELECT count(*) FROM isced_fields WHERE vector IS NOT NULL")).scalar(),
                "onet_doc": c.execute(text("SELECT count(*) FROM onet_occupations WHERE vector_doc IS NOT NULL")).scalar(),
                "onet_title": c.execute(text("SELECT count(*) FROM onet_occupations WHERE vector_title IS NOT NULL")).scalar(),
                "alt_titles": c.execute(text("SELECT count(*) FROM onet_alt_titles WHERE vector IS NOT NULL")).scalar(),
            }
        if all(out["profile_columns"].values()):
            q = """SELECT u.is_dataset_user AS ds,
                          count(*) FILTER (WHERE p.field_of_study IS NOT NULL) AS field_text,
                          count(*) FILTER (WHERE p.field_isced_code IS NOT NULL) AS field_code,
                          count(*) FILTER (WHERE p.career_goal IS NOT NULL) AS career_text,
                          count(*) FILTER (WHERE p.career_onet_code IS NOT NULL) AS career_onet,
                          count(*) FILTER (WHERE p.career_onet_code IS NULL AND p.career_soc_major IS NOT NULL) AS career_major_only
                   FROM learner_profiles p JOIN users u ON u.id = p.user_id GROUP BY u.is_dataset_user"""
            out["profiles"] = {("dataset" if r.ds else "web"): {k: v for k, v in r._mapping.items() if k != "ds"}
                               for r in c.execute(text(q))}
            out["distinct_codes"] = {
                "isced": c.execute(text("SELECT count(DISTINCT field_isced_code) FROM learner_profiles")).scalar(),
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
    isced = _csv("isced_f_2013.csv")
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
    return {"isced": isced, "occ": occ, "alts": alts,
            "map_field": _csv("bang_tra_nganh.csv"), "map_career": _csv("bang_tra_muctieu.csv")}


# ---------------------------------------------------------------- lược đồ
def create_schema() -> None:
    Base.metadata.create_all(engine, tables=TABLES)
    with engine.begin() as c:
        for col, ddl in NEW_COLUMNS.items():
            c.execute(text(f"ALTER TABLE learner_profiles ADD COLUMN IF NOT EXISTS {col} {ddl}"))
        for name, cond in CHECKS.items():
            if not c.execute(text("SELECT 1 FROM pg_constraint WHERE conname = :n"), {"n": name}).scalar():
                c.execute(text(f"ALTER TABLE learner_profiles ADD CONSTRAINT {name} CHECK ({cond})"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_learner_profiles_isced ON learner_profiles (field_isced_code)"))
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
        _upsert(c, M.IscedField.__table__, [
            {"code": r["isced_detailed"], "name": r["isced_detailed_ten"], "narrow_code": r["isced_narrow"],
             "narrow_name": r["isced_narrow_ten"], "broad_code": r["isced_broad"], "broad_name": r["isced_broad_ten"],
             "scope_hint": r["mo_ta_pham_vi_du_an"] or None, "selectable": r["isced_detailed"] != T.UNKNOWN_ISCED}
            for r in src["isced"]], ["code"])
        _upsert(c, M.OnetOccupation.__table__, [
            {"code": r["onet_code"], "title": r["onet_ten"], "description": r["mo_ta"] or None,
             "soc_detailed": r["soc_detailed"], "soc_broad": r["soc_broad"], "soc_minor": r["soc_minor"],
             "soc_major": r["soc_major"]} for r in src["occ"]], ["code"])
        _upsert(c, M.OnetAltTitle.__table__, [{"onet_code": code, "title": t, "title_key": T.goal_key(t)}
                                              for code, t in src["alts"]], ["onet_code", "title"])
        # bảng tra: quy ước dự án + kết quả notebook Kaggle (bỏ 9999 / không có đích nghề – không phải mã)
        alias: dict[tuple[str, str], dict] = {}
        for k, code in T.QUY_TAC_NGANH.items():
            alias[("field", k)] = {"kind": "field", "key": k, "raw_example": None, "isced_code": code, "onet_code": None,
                                   "soc_major": None, "method": "quy_tac", "needs_review": False, "n_learners": 0}
        for r in src["map_field"]:
            k = T.nganh_key(r["nganh_goc"])
            if not k or not r["isced_detailed"] or r["isced_detailed"] == T.UNKNOWN_ISCED:
                continue
            a = alias.setdefault(("field", k), {"kind": "field", "key": k, "raw_example": r["nganh_goc"][:255],
                                                "isced_code": r["isced_detailed"], "onet_code": None, "soc_major": None,
                                                "method": r["phuong_phap"] or "llm",
                                                "needs_review": r["can_xem_lai"] == "True", "n_learners": 0})
            a["n_learners"] += int(r["so_nguoi"] or 0)
            a["raw_example"] = a["raw_example"] or r["nganh_goc"][:255]
        for r in src["map_career"]:
            k = T.goal_key(r["muc_tieu_goc"])
            onet = r["onet_code"] or None
            major = r["soc_major"] or None
            if not k or not (onet or major):
                continue
            a = alias.setdefault(("career", k), {"kind": "career", "key": k[:255], "raw_example": r["muc_tieu_goc"][:255],
                                                 "isced_code": None, "onet_code": onet,
                                                 "soc_major": (onet[:2] + "-0000") if onet else major,
                                                 "method": r["phuong_phap"] or "llm",
                                                 "needs_review": r["can_xem_lai"] == "True", "n_learners": 0})
            a["n_learners"] += int(r["so_nguoi"] or 0)
        _upsert(c, M.TaxonomyAlias.__table__, list(alias.values()), ["kind", "key"])
    log.info("Đã nạp: %d ISCED, %d SOC major, %d O*NET, %d chức danh thay thế, %d alias",
             len(src["isced"]), len(T.SOC_MAJOR), len(src["occ"]), len(src["alts"]), len(alias))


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
        isced = db.execute(select(M.IscedField.code, M.IscedField.name, M.IscedField.narrow_name, M.IscedField.broad_name,
                                  M.IscedField.scope_hint).where(M.IscedField.selectable.is_(True))
                           .order_by(M.IscedField.code)).all()
        E = _encode_cached("isced", [T.isced_doc(n, nn, bn, h) for _, n, nn, bn, h in isced])
        for (code, *_), v in zip(isced, E):
            db.get(M.IscedField, code).vector = v
        occ = db.execute(select(M.OnetOccupation.code, M.OnetOccupation.title, M.OnetOccupation.description)
                         .order_by(M.OnetOccupation.code)).all()
        Ed = _encode_cached("onet_doc", [f"{t}. {d or ''}" for _, t, d in occ])
        Et = _encode_cached("onet_title", [t for _, t, _ in occ], batch_size=128)
        for (code, *_), vd, vt in zip(occ, Ed, Et):
            o = db.get(M.OnetOccupation, code)
            o.vector_doc, o.vector_title = vd, vt
        db.commit()
        log.info("Vector: %d ISCED, %d O*NET (tên + mô tả, riêng tên)", len(isced), len(occ))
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
    T.reset_index()
    stats = {"field": {}, "career": {}}
    with SessionLocal() as db:
        ix = T.index(db)
        rows = db.execute(select(M.LearnerProfile, M.User.is_dataset_user)
                          .join(M.User, M.User.id == M.LearnerProfile.user_id)
                          .where((M.LearnerProfile.field_of_study.is_not(None) & M.LearnerProfile.field_isced_code.is_(None)) |
                                 (M.LearnerProfile.career_goal.is_not(None) & M.LearnerProfile.career_onet_code.is_(None)
                                  & M.LearnerProfile.career_soc_major.is_(None)))).all()
        for p, ds in rows:
            who = "dataset" if ds else "web"
            if p.field_of_study and not p.field_isced_code:
                m = T.resolve_field(ix, p.field_of_study)
                tag = f"{who}:{m.method if m else 'unresolved'}"
                stats["field"][tag] = stats["field"].get(tag, 0) + 1
                if m:
                    p.field_isced_code, p.field_input = m.isced_code, p.field_of_study
                    p.field_match = "dataset_map" if ds else m.method
                    if not ds:
                        p.field_of_study = ix.isced[m.isced_code].name
            if p.career_goal and not (p.career_onet_code or p.career_soc_major):
                m = T.resolve_career(ix, p.career_goal)
                tag = f"{who}:{m.method if m else 'unresolved'}"
                stats["career"][tag] = stats["career"].get(tag, 0) + 1
                if m:
                    p.career_onet_code, p.career_soc_major, p.career_input = m.onet_code, m.soc_major, p.career_goal
                    p.career_match = "dataset_map" if ds else (m.method if m.onet_code else "soc_major")
                    if not ds:
                        p.career_goal = ix.onet[m.onet_code].title if m.onet_code else ix.majors[m.soc_major]
        db.commit()
    log.info("Gán mã hồ sơ: ngành %s | mục tiêu %s", stats["field"], stats["career"])
    return stats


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
    from scripts.init_db import export_ddl
    export_ddl(ROOT.parent / "database" / "schema.sql")
    print(json.dumps(state(), ensure_ascii=False, indent=2))


def rollback(backup_file: str | None) -> None:
    files = sorted(BACKUP_DIR.glob("taxonomy_migration_*.json"))
    path = Path(backup_file) if backup_file else (files[0] if files else None)   # bản đầu tiên = trước lần apply đầu
    with engine.begin() as c:
        if path and path.exists():
            rows = json.loads(path.read_text(encoding="utf-8"))["profiles"]
            for r in rows:
                c.execute(text("UPDATE learner_profiles SET field_of_study = :f, career_goal = :g WHERE user_id = :u"),
                          {"f": r["field_of_study"], "g": r["career_goal"], "u": r["user_id"]})
            log.info("Khôi phục văn bản %d hồ sơ từ %s", len(rows), path.name)
        for name in CHECKS:
            c.execute(text(f"ALTER TABLE learner_profiles DROP CONSTRAINT IF EXISTS {name}"))
        for col in NEW_COLUMNS:
            c.execute(text(f"ALTER TABLE learner_profiles DROP COLUMN IF EXISTS {col}"))
        for t in reversed(TABLES):
            c.execute(text(f"DROP TABLE IF EXISTS {t.name}"))
    log.info("Đã gỡ cột + bảng danh mục. Lưu ý: models.py vẫn khai báo chúng – rollback mã nguồn nếu muốn dùng bản cũ.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    ap.add_argument("--alt-vectors", action="store_true", help="mã hóa cả chức danh thay thế (lâu)")
    ap.add_argument("--skip-vectors", action="store_true", help="không mã hóa (chỉ gợi ý theo chữ)")
    ap.add_argument("--backup-file", help="file backup dùng cho rollback (mặc định: bản sớm nhất)")
    a = ap.parse_args()
    if a.action == "status":
        print(json.dumps(state(), ensure_ascii=False, indent=2, default=str))
    elif a.action == "apply":
        apply(a.alt_vectors, a.skip_vectors)
    else:
        rollback(a.backup_file)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
