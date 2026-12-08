# Thiết kế lưu trữ vector cho chuẩn mới: mỗi key một chunk

> **Nguồn yêu cầu:** `D:\DATN\noi_dung_db_can_thay_doi.md` (slide 13–15).
> **Phương pháp:** `D:\DATN\DaiDien_MoHinh.ipynb`, cấu hình **Lai CombSUM · CF + từ vựng + ngữ nghĩa** của tập `coursera`.
> **Mã nguồn:**
> - Model: `backend/app/db/models.py` (cuối file).
> - Migration: `backend/scripts/migrate_hybrid.py`.
> - Nạp dữ liệu: `backend/scripts/build_hybrid.py` → `publish_hybrid.py`.
> - Đọc dữ liệu: `backend/app/services/hybrid_service.py`.

---

## 1. Thay đổi so với cách cũ

| | Cách cũ | Cách mới |
|---|---|---|
| Đơn vị lưu | 1 vector cho cả khóa. Văn bản ghép là *"Tên. Level: … Skills: … Description: …"* | **6 chunk cho mỗi khóa**: Tên, Skills, Learn, Prereq, Description, Syllabus. Chỉ lưu **giá trị**, không ghép tên key |
| Độ dài đọc được | Mô hình chỉ đọc 512 token đầu (khoảng 16–40% văn bản) | Mỗi chunk đủ ngắn để mô hình đọc hết |
| Hồ sơ người học | 1 vector BGE-M3 cho cả câu *"Field of study: … Interests: … Career goal: …"* | **4 chunk**: ngành, mục tiêu nghề, sở thích, mô tả nghề O\*NET của mục tiêu |
| So khớp | 1 điểm cosine (khóa × khóa) | **36 điểm** (6 chunk × 6 chunk), cộng **24 điểm** hồ sơ (4 chunk × 6 chunk) |
| Gộp điểm | Cộng thẳng | **Hồi quy logistic** học trên val: `điểm(i) = Σₚ coefₚ · zₚ(i)` (slide 15, +0,096 so với toàn văn) |
| Từ vựng | Ma trận BM25 tính sẵn, nằm trong file `.npy` | **sparsevec** BM25 của từng chunk lưu trong PostgreSQL, kèm từ điển |
| Mô hình | Chỉ có `vector(1024)` của bge-m3 | Bảng **`embedding_models`**: nhiều mô hình và nhiều số chiều cùng tồn tại (e5-base-v2 768 chiều cho gợi ý, bge-m3 cho tìm kiếm) |

Bảng `course_embeddings` (bge-m3, toàn văn) **được giữ nguyên** cho trang Tìm kiếm ngữ nghĩa và cho bước truy hồi RAG của phần giải thích. Phần gợi ý không còn dùng bảng này.

## 2. Sơ đồ quan hệ

```mermaid
erDiagram
  courses ||--o{ course_chunks : "6 chunk / khóa"
  course_chunks ||--o{ course_chunk_embeddings : "vector dense / mô hình"
  embedding_models ||--o{ course_chunk_embeddings : ""
  course_chunks ||--o{ course_chunk_lexical : "sparsevec BM25 / phiên bản"
  rec_model_versions ||--o{ course_chunk_lexical : ""
  rec_model_versions ||--o{ lexical_terms : "từ điển"
  rec_model_versions ||--o{ fusion_weights : "hệ số 36 ô + ô hồ sơ"
  embedding_models ||--o{ rec_model_versions : ""
  users ||--o{ learner_profile_chunks : "4 chunk / người"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector / mô hình"
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
```

## 3. Các bảng

### 3.1 `embedding_models`: danh mục mô hình mã hóa

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `id` | smallint PK | |
| `name` | varchar UNIQUE | `intfloat/e5-base-v2` |
| `dim` | int | 768. Mọi vector của mô hình này phải đúng số chiều (trigger) |
| `text_prefix` | varchar | `query: `, tiền tố của e5, dùng cho mọi văn bản như notebook |
| `max_tokens` | int | 512 |
| `normalized` | bool | true: vector chuẩn hóa L2 nên cosine = tích vô hướng |

### 3.2 `rec_model_versions`: một lần huấn luyện mô hình lai

Mỗi lần chạy `build_hybrid.py` tạo một dòng mới.

- **Định danh:** `version`, `method`, `embedding_model_id`.
- **Cấu hình chọn trên val:** `bm25_k1`, `bm25_b`, `vocab_size`, `tokenizer` (jsonb).
- **`config` (jsonb):** cấu hình BPR/NCF đã chọn, lưới thử, nguồn dữ liệu.
- **`metrics` (jsonb):** kết quả val/test của mọi phương pháp, kết quả theo nhóm người học, và khoảng tin cậy 95% bootstrap.
- **Artifact:** `artifact_dir` và `artifact_sha256`. Engine kiểm tra mã băm của trọng số BPR/NCF trước khi nạp.
- **`is_active`:** có **chỉ mục duy nhất có điều kiện** (`WHERE is_active`), nên tại một thời điểm chỉ một phiên bản phục vụ. Đổi phiên bản là một UPDATE trong cùng giao dịch ghi dữ liệu.

### 3.3 `course_chunks`: văn bản chunk của khóa học

| Cột | Ghi chú |
|---|---|
| `course_id` FK → `courses` (CASCADE), `chunk_key` | UNIQUE(`course_id`, `chunk_key`). CHECK `chunk_key` ∈ {title, skills, learn, prereq, description, syllabus} |
| `content` | Chỉ giá trị. Skills và Prereq đổi `a; b` thành `a, b` (hàm `lst` của notebook). CHECK độ dài > 0 |
| `content_sha1` | Dùng để phát hiện vector cũ khi văn bản đổi |

Chunk rỗng **không được lưu**. Thiếu dòng nghĩa là khóa không có trường đó, và ô tương ứng được **fill** bằng trung bình các ô có dữ liệu, như hàm `fill` của notebook.

### 3.4 `course_chunk_embeddings`: vector dense của chunk

- PK (`chunk_id`, `model_id`).
- Cột `vector` có kiểu **`vector` không cố định số chiều**, để nhiều mô hình dùng chung một bảng.
- **Trigger `check_embedding_dim`:** `vector_dims(vector)` phải bằng `embedding_models.dim`. Đây là ràng buộc liên bảng, nên CHECK thường không làm được.
- **Chỉ mục ANN theo từng mô hình:** chỉ mục biểu thức có điều kiện:
  ```sql
  CREATE INDEX ix_cce_hnsw_m1 ON course_chunk_embeddings
    USING hnsw ((vector::vector(768)) vector_cosine_ops) WHERE model_id = 1;
  ```
  Truy vấn cần ép đúng kiểu để dùng được chỉ mục, ví dụ:
  `ORDER BY vector::vector(768) <=> $q LIMIT 10`.
  Engine vẫn xếp hạng vét cạn mọi khóa (giống notebook); với 4.014 khóa nó không tính sẵn ma trận chunk × chunk mà chỉ
  tính các hàng của khóa trong lịch sử mỗi request (giá trị fill lưu ở `rec_model_versions.config["pair_fill"]`) – xem
  [CATALOG_4K.md](CATALOG_4K.md). Chỉ mục này dành cho truy hồi ANN khi danh mục lên hàng trăm nghìn khóa.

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
| `field` | `learner_profiles.field_of_study` (tên ISCED đã chuẩn hóa, xem TAXONOMY.md) |
| `career` | `onet_occupations.description` theo `career_onet_code` (**mô tả nghề O\*NET**, không phải tên nghề); chỉ chọn nhóm nghề → `soc_major_groups.name` |
| `interests` | `learner_profiles.interests` |
| `career_desc` | (phiên bản mô hình trước 08/12/2026) mô tả nghề O\*NET riêng, cạnh chunk tên nghề – nay gộp vào `career`; CHECK vẫn cho phép khóa này để quay lại phiên bản cũ |

Ngành / nghề chưa có mã trong danh mục (chữ cũ `legacy_text`) không tạo chunk.

- Mỗi khi lưu hồ sơ, `hybrid_service.sync_profile_chunks` dựng lại chunk.
- Vector e5 **chỉ được mã hóa lại khi `content_sha1` đổi**.
- FK tổng hợp (`user_id`, `chunk_key`) có ON DELETE CASCADE: xóa chunk thì vector của chunk đó cũng bị xóa.

### 3.7 `fusion_weights`: hệ số ghép 36 ô + ô hồ sơ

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
- **`coef`:** hệ số hồi quy logistic. Huấn luyện trên người val, gồm khóa đáp án và 30 khóa âm cho mỗi người, `C = 1`.
- **`fill_value`:** ô hồ sơ thiếu dữ liệu nhận giá trị này lúc phục vụ, đúng như khi huấn luyện.

Hệ số lưu trong DB để **giải thích được**: đóng góp của ô p cho khóa i bằng `coefₚ · zₚ(i)`. Trang *Pipeline Insights* hiển thị trực tiếp các hệ số này.

## 4. Luồng dữ liệu

```
data_Final (Coursera)  ──build_hybrid.py──►  chọn k1/b, gộp tổng/max, hồi quy logistic, BPR/NCF trên val
                                             đo test → rec_model_versions.metrics
                       ──publish_hybrid.py─► MỘT giao dịch: course_chunks, course_chunk_embeddings (e5),
                                             lexical_terms, course_chunk_lexical (sparsevec), fusion_weights,
                                             rec_model_versions(is_active) + artifacts/hybrid/<version>/{bpr,ncf}.pt
API /recommendations ─► hybrid_service.load_bundle (một lần / phiên bản):
                          đọc vector + sparsevec + hệ số từ DB → G[a,b] = fill(chunk_a · chunk_bᵀ) cho 36 cặp
                        ─► mỗi request: chunk hồ sơ (cache DB) + lịch sử → engine lai → giải thích
```

## 5. Vận hành

```powershell
cd app\backend
.venv\Scripts\python -m scripts.migrate_hybrid apply     # tạo bảng + trigger + chỉ mục (idempotent)
.venv\Scripts\python -m scripts.build_hybrid             # huấn luyện + đánh giá + xuất bản (~20 phút CPU)
.venv\Scripts\python -m scripts.build_hybrid --publish-from logs\hybrid_eval_<ts>.pkl   # chỉ ghi lại DB
.venv\Scripts\python -m scripts.migrate_hybrid status
.venv\Scripts\python -m scripts.migrate_hybrid rollback  # gỡ các bảng mới (bảng cũ không bị đụng)
```

- **Kiểm tra toàn vẹn khi nạp:**
  - mọi chunk phải có vector của mô hình đang dùng, và `content_sha1` của vector phải khớp văn bản;
  - số thuật ngữ trong từ điển phải bằng `vocab_size`;
  - sha256 của artifact BPR/NCF phải khớp.

  Sai một điều kiện thì API trả 503 kèm lý do, không phục vụ kết quả sai.
- **Truy vấn mẫu:**
  ```sql
  -- 5 chunk 'learn' gần nhất với một chunk hồ sơ (dùng chỉ mục HNSW của e5)
  SELECT c.course_id, 1 - (e.vector::vector(768) <=> p.vector::vector(768)) AS cosine
  FROM course_chunk_embeddings e JOIN course_chunks c ON c.id = e.chunk_id,
       learner_profile_chunk_embeddings p
  WHERE e.model_id = 1 AND c.chunk_key = 'learn' AND p.user_id = 42 AND p.chunk_key = 'career'
  ORDER BY e.vector::vector(768) <=> p.vector::vector(768) LIMIT 5;
  ```
