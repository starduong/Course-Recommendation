"""Gọn lược đồ 27 → 19 bảng (25/12/2026) – không đổi kết quả gợi ý, không mất dữ liệu.

    python -m scripts.migrate_schema_compact status
    python -m scripts.migrate_schema_compact apply

Gộp (một giao dịch; lỗi ở bất kỳ bước nào → không đổi gì):
  1. embedding_models (1 dòng)          → rec_model_versions.embedding_model, embedding_dim
  2. lexical_terms (từ điển BM25)       → rec_model_versions.vocab (text[], vị trí = chiều sparsevec)
  3. fusion_weights (54 ô × 2 họ)       → rec_model_versions.features (JSONB, đúng thứ tự đặc trưng XGBoost)
  4. course_chunk_embeddings            → course_chunks.embedding vector(1024)
  5. course_chunk_lexical               → course_chunks.bm25, bm25_doc_len
  6. learner_profile_chunk_embeddings   → learner_profile_chunks.embedding vector(1024)
  7. skills + course_skills + course_categories → course_tags (course_id, kind, name)
Sau đó VACUUM FULL + ANALYZE các bảng đã ghi lại. Quay lại: pg_restore bản sao lưu chụp trước khi chạy
(D:\\DATN\\_archive\\schema_compact_20261225\\courserec_before.dump) rồi git checkout mã trước commit này.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from app.db import models as M  # noqa: E402
from app.db.ddl_extras import install  # noqa: E402
from app.db.session import engine  # noqa: E402
from recsys.config import EMBED_DIM  # noqa: E402

log = logging.getLogger("migrate_schema_compact")
OLD = ("fusion_weights", "course_chunk_lexical", "lexical_terms", "course_chunk_embeddings",
       "learner_profile_chunk_embeddings", "course_skills", "skills", "course_categories", "embedding_models")


def q(c, sql: str, **p):
    return c.execute(text(sql), p)


def tables(c) -> list[str]:
    return [r[0] for r in q(c, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")]


def status() -> None:
    with engine.connect() as c:
        t = tables(c)
        size = q(c, "SELECT pg_size_pretty(pg_database_size(current_database()))").scalar()
        log.info("%d bảng, %s. Bảng cũ còn: %s", len(t), size, [x for x in OLD if x in t] or "không")
        log.info("course_tags: %s", "có" if "course_tags" in t else "chưa")


def apply() -> None:
    with engine.begin() as c:
        t = set(tables(c))
        if "course_tags" in t and not (set(OLD) & t):
            log.info("Đã gộp từ trước – không làm gì")
            return
        mv = q(c, "SELECT id, version, embedding_model_id, vocab_size FROM rec_model_versions WHERE is_active").one()
        em = q(c, "SELECT id, name, dim FROM embedding_models WHERE id = :i", i=mv.embedding_model_id).one()
        if em.dim != EMBED_DIM:
            raise SystemExit(f"Mô hình {em.name} có {em.dim} chiều, lược đồ mới cố định {EMBED_DIM}")
        before = {x: q(c, f"SELECT count(*) FROM {x}").scalar() for x in OLD}
        n_chunks = q(c, "SELECT count(*) FROM course_chunks").scalar()
        n_pchunks = q(c, "SELECT count(*) FROM learner_profile_chunks").scalar()
        n_pvec = q(c, "SELECT count(*) FROM learner_profile_chunks p JOIN learner_profile_chunk_embeddings e "
                      "ON e.user_id = p.user_id AND e.chunk_key = p.chunk_key AND e.model_id = :m "
                      "AND e.content_sha1 = p.content_sha1", m=em.id).scalar()
        log.info("Phiên bản %s; %d chunk khóa, %d chunk hồ sơ (%d có vector khớp); bảng cũ: %s",
                 mv.version, n_chunks, n_pchunks, n_pvec, before)

        # 1–3. rec_model_versions
        q(c, "ALTER TABLE rec_model_versions ADD COLUMN embedding_model VARCHAR(100), ADD COLUMN embedding_dim INTEGER, "
             "ADD COLUMN vocab TEXT[], ADD COLUMN features JSONB")
        q(c, "UPDATE rec_model_versions r SET embedding_model = e.name, embedding_dim = e.dim "
             "FROM embedding_models e WHERE e.id = r.embedding_model_id")
        for r in q(c, "SELECT id FROM rec_model_versions").all():
            ok = q(c, "SELECT count(*) = coalesce(max(term_id) + 1, 0) FROM lexical_terms WHERE model_version_id = :v",
                   v=r.id).scalar()
            if not ok:
                raise SystemExit(f"lexical_terms của phiên bản {r.id} không liên tục 0..V-1")
        q(c, "UPDATE rec_model_versions r SET vocab = coalesce((SELECT array_agg(term ORDER BY term_id) FROM lexical_terms "
             "WHERE model_version_id = r.id), '{}')")
        q(c, """UPDATE rec_model_versions r SET features = (
                  SELECT jsonb_object_agg(family, cells) FROM (
                    SELECT family, jsonb_agg(jsonb_build_object('side', query_side, 'q', query_chunk, 'd', doc_chunk,
                                                                'agg', aggregation, 'importance', coef) ORDER BY position) cells
                    FROM fusion_weights WHERE model_version_id = r.id GROUP BY family) f)""")
        q(c, "UPDATE rec_model_versions SET features = '{}'::jsonb WHERE features IS NULL")
        bad = q(c, "SELECT count(*) FROM rec_model_versions WHERE cardinality(vocab) <> vocab_size").scalar()
        if bad:
            raise SystemExit(f"{bad} phiên bản có từ điển khác vocab_size")
        for col in ("embedding_model", "embedding_dim", "vocab", "features"):
            q(c, f"ALTER TABLE rec_model_versions ALTER COLUMN {col} SET NOT NULL")
        q(c, "ALTER TABLE rec_model_versions ADD CONSTRAINT ck_rec_model_vocab_size CHECK (cardinality(vocab) = vocab_size), "
             f"ADD CONSTRAINT ck_rec_model_embedding_dim CHECK (embedding_dim = {EMBED_DIM})")

        # 4–5. course_chunks
        q(c, f"ALTER TABLE course_chunks ADD COLUMN embedding vector({EMBED_DIM}), ADD COLUMN bm25 sparsevec, "
             "ADD COLUMN bm25_doc_len DOUBLE PRECISION")
        q(c, f"UPDATE course_chunks c SET embedding = e.vector::vector({EMBED_DIM}) FROM course_chunk_embeddings e "
             "WHERE e.chunk_id = c.id AND e.model_id = :m AND e.content_sha1 = c.content_sha1", m=em.id)
        q(c, "UPDATE course_chunks c SET bm25 = l.weights, bm25_doc_len = l.doc_len FROM course_chunk_lexical l "
             "WHERE l.chunk_id = c.id AND l.model_version_id = :v", v=mv.id)
        miss = q(c, "SELECT count(*) FILTER (WHERE embedding IS NULL), count(*) FILTER (WHERE bm25 IS NULL) "
                    "FROM course_chunks").one()
        if any(miss):
            raise SystemExit(f"Chunk khóa thiếu vector sau khi chép: embedding {miss[0]}, bm25 {miss[1]}")
        q(c, "ALTER TABLE course_chunks ADD CONSTRAINT ck_course_chunk_bm25 CHECK ((bm25 IS NULL) = (bm25_doc_len IS NULL))")

        # 6. learner_profile_chunks
        q(c, f"ALTER TABLE learner_profile_chunks ADD COLUMN embedding vector({EMBED_DIM})")
        q(c, f"UPDATE learner_profile_chunks p SET embedding = e.vector::vector({EMBED_DIM}) "
             "FROM learner_profile_chunk_embeddings e WHERE e.user_id = p.user_id AND e.chunk_key = p.chunk_key "
             "AND e.model_id = :m AND e.content_sha1 = p.content_sha1", m=em.id)
        got = q(c, "SELECT count(*) FROM learner_profile_chunks WHERE embedding IS NOT NULL").scalar()
        if got != n_pvec:
            raise SystemExit(f"Chép {got} vector hồ sơ, cần {n_pvec}")

        # 7. course_tags
        M.CourseTag.__table__.create(c)
        q(c, "INSERT INTO course_tags (course_id, kind, name) SELECT cs.course_id, cs.kind, s.name FROM course_skills cs "
             "JOIN skills s ON s.id = cs.skill_id ON CONFLICT DO NOTHING")
        q(c, "INSERT INTO course_tags (course_id, kind, name) SELECT course_id, kind, name FROM course_categories "
             "ON CONFLICT DO NOTHING")
        n_tags = q(c, "SELECT count(*) FROM course_tags").scalar()
        if n_tags != before["course_skills"] + before["course_categories"]:
            raise SystemExit(f"course_tags có {n_tags} dòng, cần {before['course_skills'] + before['course_categories']}")

        # xóa bảng / cột / hàm cũ
        q(c, "ALTER TABLE rec_model_versions DROP COLUMN embedding_model_id")
        for x in OLD:
            q(c, f"DROP TABLE {x}")
        q(c, "DROP FUNCTION IF EXISTS check_embedding_dim() CASCADE")
        q(c, "DROP FUNCTION IF EXISTS check_lexical_dim() CASCADE")
        install(c)
        log.info("Đã gộp: %d chunk khóa (vector + BM25), %d vector hồ sơ, %d nhãn khóa học, từ điển %d thuật ngữ",
                 n_chunks, got, n_tags, mv.vocab_size)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        for x in ("course_chunks", "learner_profile_chunks", "rec_model_versions", "course_tags"):
            q(c, f"VACUUM FULL ANALYZE {x}")
    status()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "apply"])
    a = ap.parse_args()
    {"status": status, "apply": apply}[a.cmd]()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
