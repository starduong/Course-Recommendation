# Thiết kế cơ sở dữ liệu – `courserec` (PostgreSQL 17 + pgvector)

- **DDL đầy đủ:** [`../database/schema.sql`](../database/schema.sql). File này được sinh tự động từ `backend/app/db/models.py`, bằng `python -m scripts.init_db` hoặc `migrate_db_optimize apply`.
- **Hệ quản trị:** PostgreSQL 17.10 (service `postgresql-x64-17`, port 5432), extension **pgvector 0.8.7**.
- **Kết nối:** SQLAlchemy 2 + psycopg 3 (`postgresql+psycopg://`). Kiểu `Vector` / `SPARSEVEC` / `HALFVEC` lấy từ gói `pgvector`.
- **Quy ước kiểu dữ liệu:**
  - `VARCHAR(n)` cho văn bản ngắn, `TEXT` cho văn bản dài (UTF-8).
  - `TIMESTAMP` theo UTC (`timezone('UTC', now())`).
  - `JSONB` cho cấu hình / số liệu / nhật ký có cấu trúc.
  - Vector dense dùng `vector`, vector thưa dùng `sparsevec`.
- **Quy mô (17/12/2026):** **25 bảng**, **370 MB**. Trước lần tối ưu ngày 17/12/2026 là 28 bảng, 922 MB (mục 6).

## 1. Sơ đồ quan hệ

Có 4 nhóm bảng: người học, khóa học, danh mục chuẩn và mô hình lai. Các bảng nhật ký xem ở mục 2.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B"}}}%%
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  users ||--o{ interactions : "lịch sử học"
  users ||--o{ saved_courses : ""
  users ||--o{ learner_profile_chunks : "≤ 3 chunk"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector / mô hình"
  courses ||--o{ interactions : ""
  courses ||--o{ saved_courses : ""
  courses ||--o{ course_skills : ""
  skills ||--o{ course_skills : ""
  courses ||--o{ course_categories : ""
  courses ||--o{ course_chunks : "≤ 6 chunk"
  course_chunks ||--o{ course_chunk_embeddings : "vector / mô hình"
  course_chunks ||--o{ course_chunk_lexical : "sparsevec / phiên bản"
  embedding_models ||--o{ course_chunk_embeddings : ""
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
  embedding_models ||--o{ rec_model_versions : ""
  rec_model_versions ||--o{ course_chunk_lexical : ""
  rec_model_versions ||--o{ lexical_terms : "từ điển BM25"
  rec_model_versions ||--o{ fusion_weights : "54 ô"
  learner_profiles }o--o| cip_programs : "field_cip_code"
  learner_profiles }o--o| onet_occupations : "career_onet_code"
  onet_occupations }o--|| soc_major_groups : ""
  onet_occupations ||--o{ onet_alt_titles : ""
```

## 2. Các bảng

Số dòng và dung lượng đo ngày 17/12/2026, sau VACUUM FULL. Dung lượng đã gồm chỉ mục và TOAST.

**Người học và hoạt động**

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `users` | 78.514 | 25 MB | Tài khoản: 78.512 người học của bộ dữ liệu (`is_dataset_user`, `dataset_user_id` = userId gốc; 20.544 của tập đánh giá + 57.968 bổ sung từ `data_cf_4114`), người đăng ký trên web, admin |
| `learner_profiles` | 78.514 | 8,4 MB | Hồ sơ (người học bổ sung: hồ sơ trống): ngành (`field_cip_code` → CIP 2020), mục tiêu nghề (`career_onet_code` → O\*NET-SOC), sở thích; `*_input` / `*_match` = chữ đã gõ và cách ra mã |
| `interactions` | 359.642 | 51 MB | **Lịch sử học**, đầu vào của gợi ý và ma trận Markov. Unique (user, course) |
| `saved_courses` | 0 | – | Khóa đã lưu (nút Lưu trên giao diện); không ảnh hưởng điểm gợi ý |
| `activity_logs` | 887 | 0,3 MB | Nhật ký sự kiện (đăng nhập, xem khóa, gợi ý, cập nhật hồ sơ…) |
| `recommendation_runs` / `recommendation_items` | 411 / 3.505 | 1 MB | Mỗi lần gợi ý: chế độ, **trọng số (JSONB)**, độ trễ; từng khóa với điểm và **đóng góp từng thành phần (JSONB)** |

**Khóa học**

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `courses` | 4.114 | 16 MB | Catalog. `vector_index` = thứ tự dòng của `khoa_hoc.csv` = hàng trong ma trận của mô hình lai; `skills_text` = kỹ năng đạt được (nguồn của Knowledge & Skills); `required_skills_text` = yêu cầu đầu vào |
| `skills`, `course_skills` | 2.464 / 71.863 | 6,6 MB | Kỹ năng chuẩn hóa và liên kết khóa – kỹ năng (`kind` ∈ gained, required) – phục vụ bộ lọc |
| `course_categories` | 12.970 | 1,5 MB | Lĩnh vực / lĩnh vực con (`kind` ∈ domain, subdomain) – phục vụ bộ lọc |

**Danh mục chuẩn** (chi tiết: [TAXONOMY.md](TAXONOMY.md))

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `cip_programs` | 2.325 | 13 MB | CIP 2020 (định nghĩa ngành = chunk `field`); `vector` BGE-M3 để gợi ý gần nghĩa khi gõ |
| `soc_major_groups` | 23 | – | 23 nhóm nghề lớn SOC 2018 |
| `onet_occupations` | 1.016 | 11 MB | Nghề O\*NET-SOC (mô tả nghề = chunk `career`); `vector_doc`, `vector_title` |
| `onet_alt_titles` | 58.575 | 12 MB | Chức danh thay thế để tra nghề; `vector` (halfvec) tùy chọn, chỉ có khi chạy `migrate_taxonomy --alt-vectors` |
| `taxonomy_aliases` | 162 | – | Bảng tra tất định "chữ đã chuẩn hóa → mã" |

**Mô hình lai** (chi tiết: [VECTOR_DB.md](VECTOR_DB.md), [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md))

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `embedding_models` | 1 | – | Danh mục mô hình mã hóa (`BAAI/bge-m3`, 1.024 chiều) |
| `rec_model_versions` | 1 | – | Phiên bản mô hình đang phục vụ: μ, β, BM25, đường dẫn + sha256 artifact, kết quả đánh giá (JSONB). Chỉ một bản `is_active` (chỉ mục duy nhất có điều kiện) |
| `course_chunks` | 20.931 | 18 MB | Văn bản 6 chunk của khóa (chỉ chunk khác rỗng) |
| `course_chunk_embeddings` | 20.931 | 113 MB | Vector BGE-M3 của chunk khóa |
| `course_chunk_lexical` | 20.931 | 18 MB | Vector thưa BM25 (`sparsevec`) của chunk, theo phiên bản |
| `lexical_terms` | 210.215 | 24 MB | Từ điển BM25 của phiên bản (term_id = chiều của sparsevec) |
| `fusion_weights` | 108 | – | Độ quan trọng của 54 ô × 2 họ (BM25, BGE-M3) trong XGBoost |
| `learner_profile_chunks` | 17.952 | 5 MB | Văn bản chunk hồ sơ (`field`, `career`, `interests`) |
| `learner_profile_chunk_embeddings` | 17.952 | 98 MB | Vector BGE-M3 của chunk hồ sơ |

### `interactions.status`

| Giá trị | Ý nghĩa | Thuộc lịch sử gợi ý / Knowledge & Skills? |
|---|---|---|
| `completed` | Đã học (trạng thái “đã học” duy nhất) | Có |
| `not_learned` | **Chưa học**: bản ghi được giữ để truy vết và có thể khôi phục | Không |

"Đã học" được định nghĩa bằng hằng số `LEARNED_STATUSES` trong `app/db/models.py`, và mọi truy vấn lịch sử đều lọc theo hằng số này.

Các cột khác của bảng:

- `source`: `dataset` (bộ dữ liệu) hoặc `web` (người dùng tạo trên web).
- `dataset_split`: `train` / `val` / `test` (97.719 lượt của tập đánh giá), `cf` (261.921 lượt ngoài giao thức đánh giá: 21.413 lượt của người cũ – `migrate_cf_history` – và 240.508 lượt của 57.968 người bổ sung – `migrate_cf_users`), hoặc NULL với lượt tạo trên web.
- `rating`: 0–5, trong đó 0 nghĩa là lượt của bộ dữ liệu không có đánh giá sao.

### Dữ liệu tính khi đọc (không lưu)

- **Knowledge & Skills:** hợp các `courses.skills_text` của khóa đã học. Chuỗi được tách theo `;`, chuẩn hóa nhãn, gộp các nhãn trùng (không phân biệt hoa thường), rồi đếm số khóa cung cấp mỗi kỹ năng.
- **Câu tóm tắt hồ sơ** (`profile_text` trong API): ghép từ ngành, sở thích và mục tiêu nghề (`recsys.components.profile_text`).
- **Trạng thái vector hồ sơ** (`has_vector`, `vector_model`, `vector_updated_at` trong API): đọc từ `learner_profile_chunk_embeddings`.

## 3. Ràng buộc toàn vẹn

| Loại | Ràng buộc |
|---|---|
| Khóa ngoại | Mọi quan hệ ở mục 1. Bảng con của `users`, `courses` (chunk, kỹ năng, lĩnh vực) và `rec_model_versions` dùng `ON DELETE CASCADE`. Riêng `interactions.course_id` không cascade: không xóa được khóa học đã có lịch sử |
| Duy nhất | `users.email`; `courses.course_key`, `slug`, `vector_index`; (user, course) của `interactions`; (course, chunk_key) của `course_chunks`; (phiên bản, term) của `lexical_terms`; một phiên bản `is_active` |
| CHECK – giá trị liệt kê | `interactions`: `status`, `source`, `dataset_split`, `rating` 0–5; `users.role` ∈ user, admin; `course_skills.kind`; `course_categories.kind`; `taxonomy_aliases.kind`; `course_chunks.chunk_key` (6 khóa); `learner_profile_chunks.chunk_key` ∈ field, career, interests; `fusion_weights` (họ, phía truy vấn, chunk, cách gộp) |
| CHECK – hồ sơ | Mã CIP đúng định dạng; tên ngành / nghề luôn đi kèm mã; nhóm SOC khớp mã nghề (5 ràng buộc `ck_profile_*`, [TAXONOMY.md](TAXONOMY.md)) |
| CHECK – nội dung | Chunk khóa / hồ sơ không rỗng |
| Trigger | `trg_cce_dim`, `trg_lpce_dim`: vector phải đúng số chiều của mô hình. `trg_ccl_dim`: sparsevec phải đúng kích thước từ điển của phiên bản (`app/db/ddl_extras.py`) |

## 4. Chỉ mục

PostgreSQL không tự tạo chỉ mục cho cột khóa ngoại, nên mọi cột khóa ngoại đều có chỉ mục khai báo trong `models.py` (`FK_INDEXES`).

| Chỉ mục | Phục vụ |
|---|---|
| `uq_interaction_user_course`, `ix_interactions_course` | Lịch sử của một người; đếm Markov / số người học theo khóa |
| `ix_courses_level`, `ix_courses_series` | Lọc theo cấp độ; tra khóa liền trước trong chuỗi |
| `ix_course_skills_skill`, `ix_course_categories_name` | Lọc theo kỹ năng / lĩnh vực |
| `uq_course_chunk`, khóa chính của `*_chunk_embeddings`, `course_chunk_lexical` | Nạp chunk và vector của mô hình lai |
| `ix_onet_alt_titles_key`, `uq_taxonomy_alias` | Tra nghề / ngành theo chữ |
| `ix_activity_user_time`, `ix_activity_type_time`, `ix_recruns_user_time` | Nhật ký theo thời gian |

**Không dùng chỉ mục ANN (HNSW / IVFFlat) cho vector chunk.** Lý do:

- Engine nạp toàn bộ vector vào bộ nhớ và tính cosine **chính xác** bằng NumPy, nên không có truy vấn láng giềng gần nào chạy trong PostgreSQL.
- Chỉ mục HNSW cũ (`ix_cce_hnsw_m2`, 152 MB) chưa từng được dùng (0 lượt quét) và đã được gỡ.
- Chỉ mục ANN chỉ đáng thêm khi có truy vấn `<=>` chạy trực tiếp trên bảng lớn.

## 5. Vector

| Cột | Kiểu | Dùng cho |
|---|---|---|
| `course_chunk_embeddings.vector` | `vector` (1.024 với bge-m3) | Thành phần ngữ nghĩa: 36 ô lịch sử |
| `learner_profile_chunk_embeddings.vector` | `vector` | Thành phần ngữ nghĩa: 18 ô hồ sơ |
| `course_chunk_lexical.weights` | `sparsevec(vocab)` | Thành phần từ vựng BM25 |
| `cip_programs.vector`, `onet_occupations.vector_doc` / `vector_title` | `vector(1024)` | Gợi ý gần nghĩa khi người học gõ ngành / nghề (`<=>`, quét chính xác vài nghìn dòng) |

- Cột vector của chunk không cố định số chiều, để nhiều mô hình có thể cùng tồn tại. Trigger bảo đảm số chiều đúng theo `embedding_models.dim`.
- Vector đã chuẩn hóa L2, nên `1 − (a <=> b)` bằng tích vô hướng.

## 6. Lịch sử thay đổi lược đồ / dữ liệu

Các script migration chạy một lần đã xóa khỏi `scripts/` sau khi chạy xong; mã còn trong git hoặc trong thư mục archive.

| Ngày | Thay đổi | Bản sao lưu |
|---|---|---|
| 19/11/2026 | Chuyển 15 bảng từ SQL Server sang PostgreSQL (giữ nguyên ID) | – |
| 07/12/2026 | Gỡ `ai_explanations`, `search_logs`; thêm chỉ mục cho 10 khóa ngoại; vector hồ sơ nguyên khối đặt NULL | `_archive\app_backups_20261212\` |
| 12/12/2026 | Nhập 21.413 lượt CF của `data_cf_4114` (`migrate_cf_history`, còn trong `scripts/`) | `_archive\app_backups_20261212\cf_history_20261212_195744\interactions_before.dump` |
| 20/12/2026 | Bỏ trạng thái `in_progress`: 35.868 lượt gộp vào `completed` (không đổi lịch sử gợi ý vì trước đó “đã học” đã gồm cả hai), CHECK `ck_interaction_status` = `completed` / `not_learned` (`scripts/migrate_drop_in_progress.py`) | – |
| 20/12/2026 | Xuất bản `hybrid-lambda-20261220-213451` (công thức λ có trần λmax = 0,4, `build_hybrid` → `extend_hybrid_catalog`), rồi `migrate_db_optimize prune --keep 0` xóa bản `125022` (CASCADE từ điển BM25, vector BM25 chunk, 54 ô). Tái tạo bản cũ: `extend_hybrid_catalog --from-build logs/hybrid_eval_20261213_124944.pkl` | – |
| 20/12/2026 | Nạp đủ `data_cf_4114`: +57.968 người học (hồ sơ trống) và +240.508 lượt `cf` (`scripts/migrate_cf_users.py`, một giao dịch, COPY); DB 371 → 430 MB. Gỡ: `python -m scripts.migrate_cf_users rollback` | – (không sao lưu theo yêu cầu) |
| 13/12/2026 | Xóa 10 phiên bản CombSUM, vector e5 và mô hình e5 | `_archive\app_backups_20261212\pre_cleanup_20261213\courserec_full.dump` |
| **17/12/2026** | **Tối ưu lược đồ** (`scripts/migrate_db_optimize.py`), chi tiết bên dưới | `_archive\app_backups_20261217\optimize_20261217_210236\courserec_before.dump` |

**Lần tối ưu ngày 17/12/2026: 28 → 25 bảng, 922 → 370 MB.**

| Thay đổi | Lý do | Dung lượng thu hồi |
|---|---|---:|
| Xóa 3 phiên bản mô hình không hoạt động (`…080320`, `…101243`, `…102246`); cascade từ điển BM25, sparsevec, `fusion_weights` | Chỉ phiên bản đang hoạt động được phục vụ; mỗi phiên bản cũ chiếm khoảng 60 MB | ~180 MB |
| Bỏ chỉ mục HNSW `ix_cce_hnsw_m2` | 0 lượt dùng (mục 4) | 152 MB |
| Bỏ bảng `course_embeddings` | Vector toàn văn cho "Similar courses"; giao diện không hiển thị, API trả về nhưng không ai dùng | 23 MB |
| Bỏ bảng `profile_skills`, `model_registry` | Rỗng / sổ artifact của engine cũ; mã nguồn không đọc | – |
| Bỏ 10 cột của `learner_profiles` (`education_level`, `current_knowledge`, `learning_goals`, `learning_history_note`, `profile_text`, `profile_vector`, `career_vector`, `vector_model`, `vector_dim`, `vector_updated_at`) | Ngừng dùng, toàn NULL, hoặc là dữ liệu suy ra được (tính khi đọc, mục 2) | – |
| Bỏ `courses.embedding_text`, `courses.selection_group` | Chỉ phục vụ bảng `course_embeddings` / không dùng | ~10 MB |
| Thêm / chuẩn hóa 9 ràng buộc CHECK (`ck_interaction_*`, `ck_user_role`, `ck_course_skill_kind`, `ck_course_category_kind`, `ck_taxonomy_alias_kind`, `ck_profile_chunk_key`) | Toàn vẹn dữ liệu (0 dòng vi phạm trước khi thêm) | – |
| `recommendation_runs.weights`, `recommendation_items.components`: VARCHAR → **JSONB** | Đúng kiểu, truy vấn được bằng toán tử JSON | – |
| VACUUM FULL ANALYZE | Thu hồi dung lượng phình (bloat) của TOAST / chỉ mục | phần còn lại |

Về mã nguồn, lần tối ưu này cũng gỡ:

- `app/db/vector_store.py`, `recsys/artifacts.py`, phần artifact trong `ai_runtime.py`, trường `similar` của API chi tiết khóa học;
- các script `build_artifacts` (bước mã hóa toàn văn khoảng 140 phút CPU không còn cần), `migrate_catalog`, `migrate_balanced`.

Bản sao các file này và các artifact không dùng nằm ở `D:\DATN\_archive\app_backups_20261217\`.

**Khôi phục về trước lần tối ưu:** chạy lệnh dưới, rồi khôi phục mã nguồn tương ứng.

```
pg_restore -h localhost -U postgres -d courserec --clean --if-exists D:\DATN\_archive\app_backups_20261217\optimize_20261217_210236\courserec_before.dump
```

## 7. Bảo trì

- **Sau mỗi lần xuất bản mô hình** (`extend_hybrid_catalog`, `publish_cf_kaggle`), phiên bản trước vẫn được giữ lại để có thể quay lại.
  - Chạy `python -m scripts.migrate_db_optimize prune --keep 1` để giữ 1 bản cũ và xóa các bản còn lại.
  - Thư mục `artifacts/hybrid/<phiên bản>` tương ứng có thể chuyển vào archive.
- **Kiểm tra hiện trạng:** `python -m scripts.migrate_db_optimize status` liệt kê:
  - phiên bản mô hình;
  - bảng / cột / chỉ mục thừa nếu có;
  - ràng buộc còn thiếu;
  - số dòng vi phạm.
- **Test lược đồ:** `test_schema_is_lean_and_constrained` (`tests/test_api.py`) kiểm tra:
  - bảng và cột trong DB trùng với `models.py`;
  - chỉ có một phiên bản mô hình, không có chỉ mục HNSW;
  - các ràng buộc CHECK và kiểu JSONB.

## 8. Thay đổi dữ liệu phục vụ manual test

[`scripts/manual_rec_test.py`](../backend/scripts/manual_rec_test.py) chỉ đổi `status` của **đúng 3 bản ghi** `interactions` sang `not_learned`.

- Trước khi đổi, script ghi backup ra `backend/backups/manual_rec_test_<timestamp>.json`.
- Khôi phục bằng lệnh `rollback`.
- Chi tiết: [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md).
