# Thiết kế lưu trữ vector cho chuẩn mới: mỗi key một chunk

> **Nguồn yêu cầu:** `D:\DATN\noi_dung_db_can_thay_doi.md` (slide 13–15).
> **Phương pháp:** `D:\DATN\BaoCao54_Final_can_bang.ipynb`, mục 3b: **công thức λ · Markov + BGE-M3 + BM25** (xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md)).
> **Mã nguồn:**
> - Model: `backend/app/db/models.py` (cuối file).
> - Migration: `backend/scripts/migrate_hybrid.py`.
> - Nạp dữ liệu: `encode_bge_m3_chunks.py` → `build_hybrid.py` → `extend_hybrid_catalog.py` → `backfill_profile_chunks.py`.
> - Đọc dữ liệu: `backend/app/services/hybrid_service.py`.

---

## 1. Thay đổi so với cách cũ

| | Cách cũ | Cách mới |
|---|---|---|
| Đơn vị lưu | 1 vector cho cả khóa. Văn bản ghép là *"Tên. Level: … Skills: … Description: …"* | **6 chunk cho mỗi khóa**: Tên, Skills, Learn, Prereq, Description, Syllabus. Chỉ lưu **giá trị**, không ghép tên key |
| Độ dài đọc được | Mô hình chỉ đọc 512 token đầu (khoảng 16–40% văn bản) | Mỗi chunk đủ ngắn để mô hình đọc hết |
| Hồ sơ người học | 1 vector BGE-M3 cho cả câu *"Field of study: … Interests: … Career goal: …"* | **3 chunk**: ngành, sở thích, mục tiêu nghề (mô tả nghề O\*NET) |
| So khớp | 1 điểm cosine (khóa × khóa) | **36 ô** lịch sử (6 chunk × 6 chunk), cộng **18 ô** hồ sơ (3 chunk × 6 chunk) = 54 ô |
| Gộp điểm | Cộng thẳng | **XGBoost LambdaMART** (`rank:ndcg`) học trên 5.000 người val; mô hình lưu ở `artifacts/hybrid/<phiên bản>/xgb_{lexical,semantic}.json` |
| Từ vựng | Ma trận BM25 tính sẵn, nằm trong file `.npy` | **sparsevec** BM25 của từng chunk lưu trong PostgreSQL, kèm từ điển |
| Mô hình | Chỉ có `vector(1024)` của bge-m3 | Bảng **`embedding_models`**: nhiều mô hình và nhiều số chiều có thể cùng tồn tại. Hiện chỉ có `BAAI/bge-m3` (1.024 chiều); e5-base-v2 (768) của phương pháp cũ đã xóa ngày 13/12/2026 |

Bảng `course_embeddings` (bge-m3, toàn văn – mục *khóa tương tự*, giao diện không hiển thị) **đã gỡ ngày 17/12/2026** ([DATABASE.md](DATABASE.md), mục 6). Phần gợi ý chưa từng dùng bảng này.

## 2. Sơ đồ quan hệ

```mermaid
erDiagram
  courses ||--o{ course_chunks : "6 chunk / khóa"
  course_chunks ||--o{ course_chunk_embeddings : "vector dense / mô hình"
  embedding_models ||--o{ course_chunk_embeddings : ""
  course_chunks ||--o{ course_chunk_lexical : "sparsevec BM25 / phiên bản"
  rec_model_versions ||--o{ course_chunk_lexical : ""
  rec_model_versions ||--o{ lexical_terms : "từ điển"
  rec_model_versions ||--o{ fusion_weights : "độ quan trọng 54 ô"
  embedding_models ||--o{ rec_model_versions : ""
  users ||--o{ learner_profile_chunks : "3 chunk / người"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector / mô hình"
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
```

## 3. Các bảng

### 3.1 `embedding_models`: danh mục mô hình mã hóa

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `id` | smallint PK | |
| `name` | varchar UNIQUE | `BAAI/bge-m3` |
| `dim` | int | 1024. Mọi vector của mô hình này phải đúng số chiều (trigger) |
| `text_prefix` | varchar | rỗng: bge-m3 không dùng tiền tố (notebook chỉ thêm tiền tố cho e5) |
| `max_tokens` | int | 2048 |
| `normalized` | bool | true: vector chuẩn hóa L2 nên cosine = tích vô hướng |

### 3.2 `rec_model_versions`: một lần huấn luyện mô hình lai

Mỗi lần chạy `extend_hybrid_catalog.py` hoặc `publish_cf_kaggle.py` tạo một dòng mới (`hybrid-lambda-<thời điểm>`).

- **Định danh:** `version`, `method`, `embedding_model_id`.
- **Cấu hình chọn trên val:** `bm25_k1`, `bm25_b`, `vocab_size`, `tokenizer` (jsonb).
- **`config` (jsonb):** `method = "lambda"`, `formula` (μ, β, cấu hình cố định), `content` (số vòng XGBoost, danh sách 54 ô), `pair_fill`, `mmr`, `catalog`, `cf.ncf` (mô hình NCF đang phục vụ).
- **`metrics` (jsonb):** kết quả val/test của mọi phương pháp, kết quả theo nhóm người học, và khoảng tin cậy 95% bootstrap.
- **Artifact:** `artifact_dir` và `artifact_sha256`. Engine kiểm tra mã băm của `xgb_*.json`, `ncf.pt`, `cf_users.json` trước khi nạp.
- **`is_active`:** có **chỉ mục duy nhất có điều kiện** (`WHERE is_active`), nên tại một thời điểm chỉ một phiên bản phục vụ. Đổi phiên bản là một UPDATE trong cùng giao dịch ghi dữ liệu.

### 3.3 `course_chunks`: văn bản chunk của khóa học

| Cột | Ghi chú |
|---|---|
| `course_id` FK → `courses` (CASCADE), `chunk_key` | UNIQUE(`course_id`, `chunk_key`). CHECK `chunk_key` ∈ {title, skills, learn, prereq, description, syllabus} |
| `content` | Chỉ giá trị. Skills và Prereq đổi `a; b` thành `a, b` (hàm `lst` của notebook). CHECK độ dài > 0 |
| `content_sha1` | Dùng để phát hiện vector cũ khi văn bản đổi |

Chunk rỗng **không được lưu**. Thiếu dòng nghĩa là khóa không có trường đó, và ô tương ứng nhận trung bình của hàng (`trung_tinh` của notebook).

### 3.4 `course_chunk_embeddings`: vector dense của chunk

- PK (`chunk_id`, `model_id`).
- Cột `vector` có kiểu **`vector` không cố định số chiều**, để nhiều mô hình dùng chung một bảng.
- **Trigger `check_embedding_dim`:** `vector_dims(vector)` phải bằng `embedding_models.dim`. Đây là ràng buộc liên bảng, nên CHECK thường không làm được.
- **Không có chỉ mục ANN.** Engine xếp hạng vét cạn mọi khóa trong bộ nhớ (giống notebook). Với 4.114 khóa, engine không tính sẵn ma trận chunk × chunk, mà chỉ tính các hàng của khóa trong lịch sử ở mỗi request; giá trị fill lưu ở `rec_model_versions.config["pair_fill"]` ([CATALOG_4K.md](CATALOG_4K.md)).
  - Chỉ mục HNSW `ix_cce_hnsw_m2` (152 MB) chưa từng được dùng, đã gỡ ngày 17/12/2026.
  - Khi danh mục lên hàng trăm nghìn khóa và cần truy hồi ANN trong PostgreSQL, có thể tạo lại chỉ mục biểu thức có điều kiện theo từng mô hình:
    ```sql
    CREATE INDEX ix_cce_hnsw_m2 ON course_chunk_embeddings
      USING hnsw ((vector::vector(1024)) vector_cosine_ops) WHERE model_id = 2;
    ```
    Truy vấn phải ép đúng kiểu để dùng được chỉ mục: `ORDER BY vector::vector(1024) <=> $q LIMIT 10`.

### 3.5 `lexical_terms` + `course_chunk_lexical`: từ vựng BM25

- **`lexical_terms`:** (`model_version_id`, `term_id`, `term`) là từ điển gồm unigram và bigram.
  - Tách từ: `CountVectorizer(stop_words='english', min_df=2, max_df=0.5, ngram_range=(1,2))`, chép từ notebook.
  - Từ điển fit trên mọi chunk khóa và văn bản hồ sơ.
- **`course_chunk_lexical.weights`:** kiểu **`sparsevec(vocab_size)`**. Giá trị của chiều t là trọng số BM25:
  `idf(t) · tf · (k1+1) / (tf + k1·(1 − b + b·dl/avgdl))`, với idf tính **riêng từng loại chunk**, đúng `bm25_D` của notebook.
  - Trigger `check_lexical_dim` bắt số chiều sparsevec bằng đúng `vocab_size` của phiên bản.
- **Điểm một cặp (chunk a → chunk b của khóa i)** = tích vô hướng giữa vector **nhị phân** của chunk a và `weights` của chunk b. Đây chính là `binq(C_a) · BM25(C_b)ᵀ` của notebook. Trong SQL là toán tử `<#>`, trả về giá trị âm của tích vô hướng.

### 3.6 `learner_profile_chunks` + `learner_profile_chunk_embeddings`: hồ sơ người học

| `chunk_key` | Nguồn |
|---|---|
| `field` | `cip_programs.definition` – định nghĩa CIP 2020 của `field_cip_code` (như notebook "mô tả thay tên", xem TAXONOMY.md) |
| `career` | `onet_occupations.description` theo `career_onet_code` (**mô tả nghề O\*NET**, không phải tên nghề) |
| `interests` | `learner_profiles.interests` |

Ngành / nghề chưa có mã trong danh mục (chữ cũ `legacy_text`) không tạo chunk.

- Mỗi khi lưu hồ sơ, `hybrid_service.sync_profile_chunks` dựng lại chunk.
- Vector BGE-M3 **chỉ được mã hóa lại khi `content_sha1` đổi**. Nạp hàng loạt cho người dataset: `backfill_profile_chunks`.
- FK tổng hợp (`user_id`, `chunk_key`) có ON DELETE CASCADE: xóa chunk thì vector của chunk đó cũng bị xóa.

### 3.7 `fusion_weights`: 54 ô của mỗi họ

- **PK:** (`model_version_id`, `family`, `query_side`, `query_chunk`, `doc_chunk`).
- **`family`:** `lexical` hoặc `semantic`.
- **`query_side`:**
  - `course`: chunk của khóa đã học.
  - `profile`: chunk hồ sơ.
- **`aggregation`:** cách gộp lịch sử, chọn trên val **cho từng ô**:
  - `tong`: Σⱼ wⱼ·G[j,i];
  - `max`: maxⱼ wⱼ·G[j,i];
  - với wⱼ = 0,5^k.

  CHECK: ô lịch sử phải có `aggregation`, ô hồ sơ thì không.
- **`position`:** vị trí của ô trong vector đặc trưng của XGBoost (`f0` … `f53`).
- **`coef`:** **độ quan trọng** của ô trong mô hình XGBoost (total gain), chuẩn hóa để tổng của một họ = 1. Không phải hệ số tuyến tính.
- **`fill_value`:** để trống (NULL); ô thiếu dữ liệu dùng trung bình của hàng.

Độ quan trọng lưu trong DB (cấu hình mô hình). Đóng góp của ô p cho **một khóa cụ thể** là giá trị SHAP của cây (`pred_contribs`), tính lúc phục vụ.

## 4. Luồng dữ liệu

```
course_chunks ──encode_bge_m3_chunks──► artifacts/cache/bge_m3_chunks.npz (bộ đệm theo sha1 văn bản)
data_Final_can_bang (278 khóa) ──build_hybrid──► chọn k1/b, gộp tổng/max, XGBoost 54 ô × 2 họ, μ/β trên val
                                                 đo test → logs/hybrid_eval_<ts>.{pkl,json}
                               ──extend_hybrid_catalog──► MỘT giao dịch trên 4.114 khóa: course_chunks,
                                                 course_chunk_embeddings (bge-m3), lexical_terms, course_chunk_lexical,
                                                 fusion_weights, rec_model_versions(is_active)
                                                 + artifacts/hybrid/<version>/{xgb_lexical,xgb_semantic}.json, ncf.pt
API /recommendations ─► hybrid_service.load_bundle (một lần / phiên bản): vector + sparsevec + XGBoost + NCF
                     ─► Markov + độ phổ biến: đếm từ interactions, tính lại khi có lượt học mới
                     ─► mỗi request: chunk hồ sơ (cache DB) + lịch sử → 54 ô → XGBoost → công thức λ → giải thích
```

## 5. Vận hành

```powershell
cd app\backend
.venv\Scripts\python -m scripts.migrate_hybrid apply     # tạo bảng + trigger + chỉ mục (idempotent)
.venv\Scripts\python -m scripts.encode_bge_m3_chunks     # vector BGE-M3 cho mọi chunk (bộ đệm; chạy tiếp được)
.venv\Scripts\python -m scripts.build_hybrid             # học + đánh giá (~8 phút CPU khi đã có bộ đệm)
.venv\Scripts\python -m scripts.extend_hybrid_catalog --from-build logs\hybrid_eval_<ts>.pkl   # xuất bản + kích hoạt
.venv\Scripts\python -m scripts.backfill_profile_chunks  # chunk hồ sơ + vector của người dataset
.venv\Scripts\python -m scripts.migrate_hybrid status
```

- **Kiểm tra toàn vẹn khi nạp:**
  - mọi chunk phải có vector của mô hình đang dùng, và `content_sha1` của vector phải khớp văn bản;
  - số thuật ngữ trong từ điển phải bằng `vocab_size`;
  - sha256 của artifact XGBoost / NCF phải khớp.

  Sai một điều kiện thì API trả 503 kèm lý do, không phục vụ kết quả sai.
- **Truy vấn mẫu:**
  ```sql
  -- 5 chunk 'learn' gần nhất với chunk nghề của một người (quét chính xác)
  SELECT c.course_id, 1 - (e.vector::vector(1024) <=> p.vector::vector(1024)) AS cosine
  FROM course_chunk_embeddings e JOIN course_chunks c ON c.id = e.chunk_id,
       learner_profile_chunk_embeddings p
  WHERE e.model_id = 2 AND p.model_id = 2 AND c.chunk_key = 'learn' AND p.user_id = 42 AND p.chunk_key = 'career'
  ORDER BY e.vector::vector(1024) <=> p.vector::vector(1024) LIMIT 5;
  ```
