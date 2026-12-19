"""Đưa mô hình NCF huấn luyện trên Kaggle (dữ liệu data_cf_4114) vào chế độ CF của web app.

    python -m scripts.publish_cf_kaggle --src D:\\DATN\\data_cf_4114\\ket_qua_kaggle --dry-run   # chỉ kiểm tra
    python -m scripts.publish_cf_kaggle --src D:\\DATN\\data_cf_4114\\ket_qua_kaggle             # xuất bản + kích hoạt

NCF chỉ phục vụ chế độ `cf` (không nằm trong công thức λ của chế độ lai). Script tạo một phiên bản MỚI từ phiên bản
lai λ đang hoạt động: sao chép mọi artifact khác (2 mô hình XGBoost, …) và các dòng DB (từ điển BM25, trọng số BM25 của
chunk, 54 ô), chỉ thay ncf.pt + cf_users.json + kaggle_manifest.json và cấu hình / kết quả CF.

Thư mục --src (đầu ra notebook Kaggle): app_artifacts/{manifest.json, cf_users.json, <model>.pt}, <model>_xong.json,
bang_2_loc_cong_tac_4114.csv, bang_2b_so_sanh_cap.csv, tom_tat.json.
Kiểm tra trước khi ghi: thứ tự khóa của manifest = vector_index trong DB; state_dict nạp vào đúng lớp NeuMF của app
(weights_only); số người = cf_users.json; điểm và fold-in hữu hạn. Một giao dịch; phiên bản cũ giữ nguyên (quay lại:
đặt is_active cho phiên bản cũ, khởi động lại backend).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
from sqlalchemy import select, text, update  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models as M  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from recsys.hybrid import cf as CF  # noqa: E402
from recsys.hybrid import config as C  # noqa: E402

log = logging.getLogger("publish_cf_kaggle")
SSM_K = 256                     # số khóa âm / batch của NCF softmax lấy mẫu (MODELS["ncf_sm"]["k"] trong notebook)
CF_FILES = ("ncf.pt", "cf_users.json", "kaggle_manifest.json")
COPIED_TABLES = ("lexical_terms", "course_chunk_lexical", "fusion_weights")
METHOD_ROWS = {                 # tên dòng trong bang_2_loc_cong_tac_4114.csv → khóa trong metrics["cf_4114"]
    "Phổ biến": "pop", "Luật chuỗi (khóa kế tiếp)": "chain_rule", "Markov": "markov", "Item-based CF": "itemknn",
    "BPR-MF": "bpr", "NCF": "ncf", "MF nâng cấp": "mf_sm", "NCF nâng cấp": "ncf_sm",
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def kaggle_metrics(src: Path) -> dict:
    t = pd.read_csv(src / "bang_2_loc_cong_tac_4114.csv", index_col=0, encoding="utf-8-sig")
    pr = pd.read_csv(src / "bang_2b_so_sanh_cap.csv", index_col=0, encoding="utf-8-sig")
    tom = json.loads((src / "tom_tat.json").read_text(encoding="utf-8"))
    methods = {}
    for name, key in METHOD_ROWS.items():
        if name not in t.index:
            continue
        r = t.loc[name]
        methods[key] = {"label": name, "val_ndcg10": round(float(r["val nDCG@10"]), 4),
                        **{f"test_{c}": round(float(r[c]), 4) for c in ("nDCG@10", "HR@10", "HR@5", "MRR", "nDCG@5", "nDCG@20")
                           if c in r}}
    return {"source": "Kaggle notebook CF_NCF_4114 – data_cf_4114; giao thức mục 2 BaoCao54: CF chỉ dùng lượt học trước "
                      "quý của đáp án, huấn luyện lại từng quý",
            "data": tom.get("du_lieu"), "methods": methods,
            "paired": [{"pair": idx, "delta_ndcg10": row.iloc[0], "delta_hr10": row.iloc[1], "delta_mrr": row.iloc[2]}
                       for idx, row in pr.iterrows()],
            "training_minutes": tom.get("phut_huan_luyen")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="thư mục kết quả Kaggle đã giải nén (có app_artifacts/)")
    ap.add_argument("--ncf", help="mô hình NeuMF (ncf | ncf_sm); mặc định theo manifest (chọn theo val)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    src = Path(a.src)
    art = src / "app_artifacts"
    man = json.loads((art / "manifest.json").read_text(encoding="utf-8"))
    key = a.ncf or man["de_xuat_cho_app (chon theo val)"]["ncf_slot"].removesuffix(".pt")
    info = json.loads((src / f"{key}_xong.json").read_text(encoding="utf-8"))
    if info["arch"] != "neumf":
        raise SystemExit(f"{key}: cần mô hình NeuMF, nhận {info['arch']}")
    users = {int(u): int(j) for u, j in json.loads((art / "cf_users.json").read_text(encoding="utf-8")).items()}
    nu, ni = man["n_users"], man["n_items"]
    if len(users) != nu or sorted(users.values()) != list(range(nu)):
        raise SystemExit("cf_users.json không khớp manifest")
    s = get_settings()
    with SessionLocal() as db:
        src_v = db.scalar(select(M.RecModelVersion).where(M.RecModelVersion.is_active))
        if src_v is None or (src_v.config or {}).get("method") != "lambda":
            raise SystemExit("Cần một phiên bản lai λ đang hoạt động (chạy extend_hybrid_catalog trước)")
        keys_db = [k_ for (k_,) in db.execute(select(M.Course.course_key).order_by(M.Course.vector_index))]
        ds_users = [u for (u,) in db.execute(select(M.User.dataset_user_id).where(M.User.is_dataset_user))]
    if keys_db[:ni] != man["course_ids"]:
        raise SystemExit(f"Thứ tự khóa của Kaggle ({len(man['course_ids'])}) khác vector_index trong DB ({len(keys_db)})")
    cov = np.mean([u in users for u in ds_users]) if ds_users else 0.0
    loss, f = info["loss"], info["app"]["f"]
    log.info("Nguồn: phiên bản %s | Kaggle: %d người × %d khóa | NCF ← %s (%s, f=%s) | tài khoản dataset có vector: %.2f%%",
             src_v.version, nu, ni, key, loss, f, 100 * cov)
    ncf = CF.NeuMF(nu, ni, f)
    ncf.load_state_dict(torch.load(art / f"{key}.pt", map_location="cpu", weights_only=True))
    ncf.eval()
    probe = np.array(sorted(users.values())[:64])
    z = ncf.score_all(probe)
    assert z.shape == (len(probe), ni) and np.isfinite(z).all(), "điểm NCF không hợp lệ"
    fn = CF.fold_in_ncf(ncf, [0, 5, min(300, ni - 1)], loss, SSM_K)
    assert np.isfinite(fn).all() and fn.shape == (ni,), "fold-in NCF không hợp lệ"
    log.info("Kiểm tra: nạp vào lớp NeuMF của app OK; điểm hữu hạn; fold-in (%s) OK", loss)
    if a.dry_run:
        log.info("--dry-run: không ghi gì")
        return

    version = f"{C.MODEL_VERSION_PREFIX}-{datetime.now():%Y%m%d-%H%M%S}"
    old_dir = s.artifacts_dir / src_v.artifact_dir
    out = s.artifacts_dir / "hybrid" / version
    out.mkdir(parents=True, exist_ok=False)
    for p in old_dir.iterdir():                    # XGBoost, manifest… của phiên bản λ đang chạy
        if p.is_file() and p.name not in CF_FILES and p.name != "bpr.pt":
            shutil.copy2(p, out / p.name)
    shutil.copy2(art / f"{key}.pt", out / "ncf.pt")
    shutil.copy2(art / "cf_users.json", out / "cf_users.json")
    (out / "kaggle_manifest.json").write_text(json.dumps({k_: v for k_, v in man.items() if k_ != "course_ids"},
                                                         ensure_ascii=False, indent=1), encoding="utf-8")
    files = {p.name: sha256(p) for p in sorted(out.iterdir()) if p.name != "manifest.json"}
    cfg = json.loads(json.dumps(src_v.config))
    cfg["cf"] = {"ncf": {"f": f, "loss": loss, "k": SSM_K, "lr": info["app"]["lr"], "wd": info["app"]["wd"],
                         "epochs": info["app"]["epochs"], "kaggle_model": key, "label": C.CF_LOSS_LABELS["ncf"][loss]},
                 "users": nu, "n_items": ni, "interactions": info["app"].get("interactions"),
                 "trained_on": "data_cf_4114 – Kaggle, toàn bộ lượt học, cấu hình chọn trên val"}
    cfg.setdefault("catalog", {})["n_cf_items"] = ni
    cfg["cf_source"] = str(src)
    metrics = json.loads(json.dumps(src_v.metrics))
    metrics["cf_4114"] = kaggle_metrics(src)
    with SessionLocal() as db:
        mv = M.RecModelVersion(version=version, method=src_v.method, embedding_model_id=src_v.embedding_model_id,
                               bm25_k1=src_v.bm25_k1, bm25_b=src_v.bm25_b, vocab_size=src_v.vocab_size,
                               tokenizer=src_v.tokenizer, config=cfg, metrics=metrics,
                               artifact_dir=str(out.relative_to(s.artifacts_dir)), artifact_sha256=files, is_active=False)
        db.add(mv)
        db.flush()
        p = {"n": mv.id, "o": src_v.id}
        db.execute(text("INSERT INTO lexical_terms (model_version_id, term_id, term) "
                        "SELECT :n, term_id, term FROM lexical_terms WHERE model_version_id = :o"), p)
        db.execute(text("INSERT INTO course_chunk_lexical (chunk_id, model_version_id, weights, n_terms, doc_len) "
                        "SELECT chunk_id, :n, weights, n_terms, doc_len FROM course_chunk_lexical WHERE model_version_id = :o"), p)
        db.execute(text("INSERT INTO fusion_weights (model_version_id, family, query_side, query_chunk, doc_chunk, position, "
                        "aggregation, coef, fill_value) SELECT :n, family, query_side, query_chunk, doc_chunk, position, "
                        "aggregation, coef, fill_value FROM fusion_weights WHERE model_version_id = :o"), p)
        cnt = {t: db.execute(text(f"SELECT count(*) FROM {t} WHERE model_version_id = :v"), {"v": mv.id}).scalar()
               for t in COPIED_TABLES}
        old = {t: db.execute(text(f"SELECT count(*) FROM {t} WHERE model_version_id = :v"), {"v": src_v.id}).scalar()
               for t in COPIED_TABLES}
        if cnt != old:
            raise SystemExit(f"Sao chép thiếu dòng: {cnt} ≠ {old}")
        db.execute(update(M.RecModelVersion).where(M.RecModelVersion.id != mv.id).values(is_active=False))
        db.flush()
        mv.is_active = True
        db.commit()
    log.info("Đã xuất bản + kích hoạt %s (từ %s); sao chép %s dòng. Khởi động lại backend để nạp. Quay lại: kích hoạt %s",
             version, src_v.version, cnt, src_v.version)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
