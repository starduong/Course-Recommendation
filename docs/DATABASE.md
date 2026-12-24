# Cơ sở dữ liệu

| Mục | Giá trị |
|---|---|
| Hệ quản trị | PostgreSQL 17.10 (dịch vụ `postgresql-x64-17`, cổng 5432), database `courserec` |
| Extension | pgvector 0.8.7: kiểu `vector`, `sparsevec`, `halfvec` |
| Kết nối | SQLAlchemy 2 + psycopg 3 (`postgresql+psycopg://`) |
| Nguồn lược đồ | `backend/app/db/models.py`. DDL đầy đủ được sinh ra ở [`database/schema.sql`](../database/schema.sql) bởi `python -m scripts.init_db` hoặc `migrate_db_optimize apply` |
| Quy mô (24/12/2026, nhánh `catalog-278`) | **26 bảng**, **184 MB**, một phiên bản mô hình đang hoạt động (`hybrid-lambda-20261224-234649`). Nhánh `main` (4.114 khóa): 439 MB, `hybrid-lambda-20261220-213451` |

> **Nhánh `catalog-278`:** CSDL chỉ chứa 278 khóa, 20.544 người học và 97.719 lượt của notebook ([CATALOG_278.md](CATALOG_278.md)).
> Lược đồ giống hệt nhánh `main`. Bảng số dòng ở mục 2 đã đo lại trên bản 278 khóa; các ví dụ tính tay chi tiết ở
> mục 5 và số đo kích thước ở mục 8 được đo trên bản 4.114 khóa (khóa 48, người học 1068), cách lưu và cách tính không đổi,
> chỉ các con số phụ thuộc danh mục (idf BM25, số chiều từ điển 210.215 → 17.041, kích thước ma trận) khác.

**Quy ước kiểu dữ liệu:**

- `VARCHAR(n)` cho văn bản ngắn, `TEXT` cho văn bản dài (UTF-8).
- `TIMESTAMP` theo UTC (`timezone('UTC', now())`).
- `JSONB` cho cấu hình, số liệu đánh giá, đóng góp điểm.
- Vector dense dùng `vector`, vector thưa dùng `sparsevec`.

## 1. Sơ đồ quan hệ (ERD)

Có 26 bảng, chia 4 nhóm:

- **người học và hoạt động**;
- **khóa học**;
- **danh mục chuẩn**;
- **mô hình lai**.

Hình 1.1 cho cái nhìn tổng quan. Hình 1.2–1.5 vẽ chi tiết từng nhóm, đủ mọi cột. Các sơ đồ được vẽ theo lược đồ thật của DB (đọc từ `information_schema` và `pg_constraint` ngày 23/12/2026). Danh sách cột kèm ý nghĩa và ví dụ ở mục 2.

**Cách đọc sơ đồ**

| Ký hiệu | Ý nghĩa |
|---|---|
| `PK` | Khóa chính. Nhiều cột cùng ghi `PK` là khóa chính ghép |
| `FK` | Khóa ngoại, trỏ tới bảng ở đầu kia của đường nối |
| `UK` | Duy nhất (UNIQUE). Ghi chú "UK cùng …" là ràng buộc duy nhất trên nhiều cột |
| `\|\|` ở một đầu | Đúng một dòng |
| `o\|` ở một đầu | Không hoặc một dòng (khóa ngoại cho phép NULL) |
| `o{` ở một đầu | Không, một hoặc nhiều dòng |
| `\|{` ở một đầu | Một hoặc nhiều dòng |
| Bảng chỉ có 1–2 cột, ghi "chi tiết ở Hình …" | Bảng thuộc nhóm khác, chỉ vẽ cột khóa để thấy liên kết |

Kiểu dữ liệu ghi theo PostgreSQL:

- `varchar(n)`: chuỗi tối đa n ký tự;
- `float8`: số thực 8 byte;
- `vector(1024)`: vector 1.024 chiều của pgvector. Riêng `vector` không ghi số chiều là cột chấp nhận nhiều mô hình, số chiều do trigger kiểm;
- `sparsevec`: vector thưa;
- `halfvec`: vector số thực nửa độ chính xác.

### 1.1 Tổng quan

![Hình 1.1. Tổng quan quan hệ giữa 26 bảng](images/erd_0_tong_quan.png)

*Hình 1.1. Tổng quan quan hệ giữa 26 bảng (không vẽ cột).*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  users ||--o{ interactions : "lịch sử học"
  users ||--o{ saved_courses : ""
  users ||--o{ activity_logs : ""
  users ||--o{ recommendation_runs : ""
  recommendation_runs ||--o{ recommendation_items : ""
  users ||--o{ learner_profile_chunks : "≤ 11 chunk"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector / mô hình"
  courses ||--o{ interactions : ""
  courses ||--o{ saved_courses : ""
  courses ||--o{ recommendation_items : ""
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
  rec_model_versions ||--o{ fusion_weights : "54 ô × 2 họ"
  learner_profiles }o--o| cip_programs : "field_cip_code"
  learner_profiles }o--o| onet_occupations : "career_onet_code"
  learner_profiles ||--o{ learner_profile_extras : "ngành / nghề 2…5"
  learner_profile_extras }o--o| cip_programs : "cip_code"
  learner_profile_extras }o--o| onet_occupations : "onet_code"
  onet_occupations }o--|| soc_major_groups : ""
  onet_occupations ||--o{ onet_alt_titles : ""
```

</details>

### 1.2 Người học và hoạt động

Bảng trung tâm là `users`. Mỗi người có tối đa 1 hồ sơ, nhiều lượt học, khóa đã lưu, nhật ký và lần gợi ý. Hồ sơ trỏ tới ba danh mục chuẩn: ngành CIP, nghề O\*NET và nhóm nghề SOC.

Từ 23/12/2026 người học chọn được **tối đa 5 ngành và 5 mục tiêu nghề**. Lựa chọn thứ nhất (ngành / nghề chính) vẫn nằm ở `learner_profiles`; lựa chọn thứ 2…5 nằm ở `learner_profile_extras`. Nhờ vậy hồ sơ của bộ dữ liệu (20.544; nhánh `main` 78.512) (mỗi người một ngành, một nghề) không phải chuyển dữ liệu.

![Hình 1.2. ERD nhóm người học và hoạt động](images/erd_1_nguoi_hoc.png)

*Hình 1.2. ERD nhóm người học và hoạt động: 8 bảng, đủ cột.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  users ||--o{ interactions : "lịch sử học"
  users ||--o{ saved_courses : "đã lưu"
  users |o--o{ activity_logs : ""
  users ||--o{ recommendation_runs : "lần gợi ý"
  recommendation_runs ||--|{ recommendation_items : "Top-K"
  courses ||--o{ interactions : ""
  courses ||--o{ saved_courses : ""
  courses ||--o{ recommendation_items : ""
  courses |o--o{ activity_logs : ""
  cip_programs |o--o{ learner_profiles : "ngành"
  onet_occupations |o--o{ learner_profiles : "nghề"
  soc_major_groups |o--o{ learner_profiles : "nhóm nghề"
  learner_profiles ||--o{ learner_profile_extras : "ngành / nghề 2…5"
  cip_programs |o--o{ learner_profile_extras : ""
  onet_occupations |o--o{ learner_profile_extras : ""
  users {
    int id PK "tự tăng"
    varchar(255) email UK "email đăng nhập"
    varchar(100) password_hash "băm bcrypt"
    varchar(150) full_name
    varchar(10) role "user | admin"
    bool is_active "false = khóa tài khoản"
    bool is_dataset_user "true = người học của bộ dữ liệu"
    bigint dataset_user_id "userId gốc"
    timestamp created_at
    timestamp last_login_at
  }
  learner_profiles {
    int user_id PK, FK "users.id"
    varchar(7) field_cip_code FK "mã CIP 2020"
    varchar(255) field_of_study "tên ngành của mã"
    varchar(255) field_input "chữ đã gõ"
    varchar(20) field_match "cách ra mã"
    varchar(10) career_onet_code FK "mã O*NET-SOC"
    varchar(255) career_goal "tên nghề của mã"
    varchar(7) career_soc_major FK "nhóm SOC, suy từ mã nghề"
    varchar(255) career_input "chữ đã gõ"
    varchar(20) career_match "cách ra mã"
    varchar(1000) interests "a; b; c"
    bool onboarding_completed
    timestamp updated_at
  }
  learner_profile_extras {
    int user_id PK, FK "learner_profiles.user_id"
    varchar(6) kind PK "field | career"
    smallint position PK "2..5"
    varchar(7) cip_code FK "UK cùng user_id"
    varchar(10) onet_code FK "UK cùng user_id"
    varchar(255) input_text "chữ đã gõ"
    varchar(20) match_method "cách ra mã"
    timestamp created_at
  }
  interactions {
    int id PK "phá hòa thứ tự cùng ngày"
    int user_id FK "UK cùng course_id"
    int course_id FK "không cascade"
    varchar(12) status "completed | not_learned"
    int rating "0-5, NULL"
    date interaction_date "ngày học"
    varchar(10) source "dataset | web"
    varchar(5) dataset_split "train | val | test | cf | NULL"
    timestamp created_at
    timestamp updated_at
  }
  saved_courses {
    int user_id PK, FK
    int course_id PK, FK
    timestamp created_at
  }
  activity_logs {
    bigint id PK
    int user_id FK "NULL được"
    varchar(30) event_type "login, recommend, complete..."
    int course_id FK "NULL được"
    varchar(1000) detail
    timestamp created_at
  }
  recommendation_runs {
    bigint id PK
    int user_id FK
    varchar(30) preset "chế độ: hybrid, markov..."
    jsonb weights "trọng số thành phần"
    int n_history "số khóa đã học"
    int n_candidates "số ứng viên"
    bool has_profile_vector
    bool ncf_available
    float8 latency_ms
    varchar(60) artifact_version "phiên bản mô hình"
    timestamp created_at
  }
  recommendation_items {
    bigint run_id PK, FK
    int rank PK "1..K"
    int course_id FK
    float8 score "điểm hybrid"
    jsonb components "trọng số x z"
  }
  courses {
    int id PK "chi tiết ở Hình 1.3"
  }
  cip_programs {
    varchar(7) code PK "chi tiết ở Hình 1.4"
  }
  onet_occupations {
    varchar(10) code PK "chi tiết ở Hình 1.4"
  }
  soc_major_groups {
    varchar(7) code PK "chi tiết ở Hình 1.4"
  }
```

</details>

### 1.3 Khóa học

`courses` có 33 cột, chia theo vai trò:

| Vai trò | Cột |
|---|---|
| Định danh | `id`, `course_key`, `vector_index`, `slug` |
| Văn bản dựng 6 chunk | `title`, `skills_text`, `learning_objectives`, `required_skills_text`, `description`, `content` |
| Luật chuỗi và tiên quyết | `series`, `series_order`, `prerequisite_*` |
| Thông tin hiển thị | các cột còn lại |

Kỹ năng và lĩnh vực được tách ra bảng riêng để lọc nhanh.

![Hình 1.3. ERD nhóm khóa học](images/erd_2_khoa_hoc.png)

*Hình 1.3. ERD nhóm khóa học: 4 bảng, đủ cột.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  courses ||--o{ course_skills : "kỹ năng"
  skills ||--o{ course_skills : ""
  courses ||--o{ course_categories : "lĩnh vực"
  courses ||--o{ course_chunks : "tối đa 6 chunk"
  courses ||--o{ interactions : "lượt học"
  courses {
    int id PK "tự tăng"
    varchar(40) course_key UK "courseId gốc"
    int vector_index UK "hàng trong ma trận mô hình"
    varchar(200) slug UK "đường dẫn web"
    varchar(300) title
    text description "mô tả"
    text content "giáo trình"
    int n_modules
    int n_lessons
    text learning_objectives "mục tiêu học"
    text skills_text "kỹ năng đạt được, a; b"
    text required_skills_text "yêu cầu đầu vào, a; b"
    text recommended_background
    text prerequisite_raw "câu tiên quyết gốc"
    varchar(30) prerequisite_source "nguồn của yêu cầu"
    varchar(20) level "BEGINNER...ADVANCED, MIXED"
    varchar(10) language "en"
    varchar(300) domain "lĩnh vực, a; b"
    varchar(300) subdomain
    varchar(300) specialization
    varchar(300) series "tên chuỗi"
    int series_order "thứ tự trong chuỗi"
    varchar(300) partner "trường / đối tác"
    varchar(1000) instructors
    float8 duration_hours
    float8 rating "điểm sao trên nền tảng"
    int rating_count
    int review_count
    int enrollment_count "số đăng ký trên nền tảng"
    int learners_in_data "số cũ từ CSV, không hiển thị"
    bool in_specialization
    bool is_active "false = ẩn khóa"
    timestamp created_at
  }
  skills {
    int id PK
    varchar(200) name UK "tên kỹ năng"
  }
  course_skills {
    int course_id PK, FK
    int skill_id PK, FK
    varchar(10) kind PK "gained | required"
  }
  course_categories {
    int course_id PK, FK
    varchar(10) kind PK "domain | subdomain"
    varchar(150) name PK "tên lĩnh vực"
  }
  course_chunks {
    int id PK "chi tiết ở Hình 1.5"
    int course_id FK
  }
  interactions {
    int id PK "chi tiết ở Hình 1.2"
    int course_id FK
  }
```

</details>

### 1.4 Danh mục chuẩn

Đây là các danh mục quốc tế, chỉ đọc:

- CIP 2020 (ngành);
- SOC 2018 (nhóm nghề lớn);
- O\*NET-SOC 2019 (nghề và chức danh thay thế).

Ngoài ra có một bảng tra `taxonomy_aliases` để đổi chữ người học đã gõ thành mã.

![Hình 1.4. ERD nhóm danh mục chuẩn](images/erd_3_danh_muc.png)

*Hình 1.4. ERD nhóm danh mục chuẩn: 5 bảng, đủ cột.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  soc_major_groups ||--o{ onet_occupations : "23 nhóm nghề lớn"
  onet_occupations ||--o{ onet_alt_titles : "chức danh khác"
  cip_programs |o--o{ learner_profiles : "field_cip_code"
  onet_occupations |o--o{ learner_profiles : "career_onet_code"
  soc_major_groups |o--o{ learner_profiles : "career_soc_major"
  cip_programs |o--o{ taxonomy_aliases : "cip_code"
  onet_occupations |o--o{ taxonomy_aliases : "onet_code"
  soc_major_groups |o--o{ taxonomy_aliases : "soc_major"
  cip_programs {
    varchar(7) code PK "11.0701"
    varchar(255) title "Computer Science"
    text definition "văn bản chunk field"
    varchar(5) series_code "11.07"
    varchar(255) series_title
    varchar(2) family_code "11"
    varchar(255) family_title
    varchar(30) action "New, Moved from..."
    text cross_references
    text examples
    bool selectable "false = không chọn được"
    vector(1024) vector "BGE-M3, tìm ngành gần nghĩa"
  }
  soc_major_groups {
    varchar(7) code PK "15-0000"
    varchar(255) name "Computer and Mathematical..."
  }
  onet_occupations {
    varchar(10) code PK "15-2051.00"
    varchar(255) title "Data Scientists"
    text description "văn bản chunk career"
    varchar(7) soc_detailed "15-2051"
    varchar(7) soc_major FK "15-0000"
    vector(1024) vector_doc "BGE-M3 tên + mô tả"
    vector(1024) vector_title "BGE-M3 tên"
  }
  onet_alt_titles {
    int id PK
    varchar(10) onet_code FK "UK cùng title"
    varchar(255) title "Analytics Consultant"
    varchar(255) title_key "chữ đã chuẩn hóa để tra"
    halfvec(1024) vector "tùy chọn, hiện NULL"
  }
  taxonomy_aliases {
    int id PK
    varchar(10) kind "field | career, UK cùng key"
    varchar(255) key "chữ đã chuẩn hóa"
    varchar(255) raw_example "chữ gốc ví dụ"
    varchar(7) cip_code FK
    varchar(10) onet_code FK
    varchar(7) soc_major FK
    varchar(20) method "quy_tac | notebook"
    bool needs_review
    int n_learners "số người dùng chữ này"
  }
  learner_profiles {
    int user_id PK, FK "chi tiết ở Hình 1.2"
    varchar(7) field_cip_code FK
    varchar(10) career_onet_code FK
    varchar(7) career_soc_major FK
  }
```

</details>

### 1.5 Mô hình lai

Có hai trục:

- **văn bản → vector**: `course_chunks` → `course_chunk_embeddings` / `course_chunk_lexical`, và `learner_profile_chunks` → `learner_profile_chunk_embeddings`;
- **phiên bản mô hình**: `rec_model_versions` sở hữu từ điển BM25, trọng số BM25 của chunk và 108 dòng `fusion_weights`.

`embedding_models` cho biết vector được tạo bằng mô hình nào.

![Hình 1.5. ERD nhóm mô hình lai](images/erd_4_mo_hinh_lai.png)

*Hình 1.5. ERD nhóm mô hình lai: 9 bảng, đủ cột. Giải thích sâu ở mục 5–6.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  courses ||--o{ course_chunks : "tối đa 6 chunk"
  course_chunks ||--o{ course_chunk_embeddings : "1 vector / mô hình"
  embedding_models ||--o{ course_chunk_embeddings : ""
  course_chunks ||--o{ course_chunk_lexical : "1 sparsevec / phiên bản"
  rec_model_versions ||--o{ course_chunk_lexical : ""
  rec_model_versions ||--o{ lexical_terms : "từ điển BM25"
  rec_model_versions ||--o{ fusion_weights : "54 ô x 2 họ"
  embedding_models ||--o{ rec_model_versions : ""
  users ||--o{ learner_profile_chunks : "tối đa 11 chunk"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "1 vector / mô hình"
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
  embedding_models {
    smallint id PK
    varchar(100) name UK "BAAI/bge-m3"
    int dim "1024"
    varchar(40) text_prefix "rỗng"
    int max_tokens "2048"
    bool normalized "true: cosine = tích vô hướng"
    timestamp created_at
  }
  rec_model_versions {
    int id PK
    varchar(60) version UK "hybrid-lambda-..."
    varchar(120) method "Công thức λ"
    smallint embedding_model_id FK
    float8 bm25_k1 "0,9"
    float8 bm25_b "0,75"
    int vocab_size "210.215"
    jsonb tokenizer "tham số tách từ"
    jsonb config "μ, β, λmax, XGBoost, 54 ô..."
    jsonb metrics "kết quả val / test"
    varchar(300) artifact_dir "thư mục file mô hình"
    jsonb artifact_sha256 "kiểm toàn vẹn file"
    bool is_active "chỉ 1 bản true"
    timestamp created_at
  }
  course_chunks {
    int id PK
    int course_id FK "UK cùng chunk_key"
    varchar(12) chunk_key "title, skills, learn, prereq, description, syllabus"
    text content "không rỗng"
    int n_chars
    varchar(40) content_sha1 "phát hiện văn bản đổi"
  }
  course_chunk_embeddings {
    int chunk_id PK, FK
    smallint model_id PK, FK
    vector vector "1024 chiều, trigger kiểm"
    varchar(40) content_sha1 "sha1 văn bản lúc mã hóa"
    timestamp created_at
  }
  course_chunk_lexical {
    int chunk_id PK, FK
    int model_version_id PK, FK
    sparsevec weights "trọng số BM25 từng thuật ngữ"
    int n_terms "số thuật ngữ khác 0"
    float8 doc_len "độ dài chunk (số token)"
  }
  lexical_terms {
    int model_version_id PK, FK
    int term_id PK "= chiều trong sparsevec"
    varchar(200) term "UK trong phiên bản"
  }
  fusion_weights {
    int model_version_id PK, FK
    varchar(10) family PK "lexical | semantic"
    varchar(8) query_side PK "course | profile"
    varchar(12) query_chunk PK "chunk phía truy vấn"
    varchar(12) doc_chunk PK "chunk khóa ứng viên"
    smallint position "cột f0..f53 của XGBoost"
    varchar(6) aggregation "tong | max; NULL với ô hồ sơ"
    float8 coef "độ quan trọng (gain)"
    float8 fill_value "dự phòng, hiện NULL"
  }
  learner_profile_chunks {
    int user_id PK, FK
    varchar(12) chunk_key PK "field, career, interests, field_2..5, career_2..5"
    text content "định nghĩa CIP, mô tả O*NET, sở thích"
    varchar(40) content_sha1
    varchar(60) source "bảng.cột nguồn"
    timestamp updated_at
  }
  learner_profile_chunk_embeddings {
    int user_id PK, FK
    varchar(12) chunk_key PK, FK
    smallint model_id PK, FK
    vector vector "1024 chiều"
    varchar(40) content_sha1
    timestamp created_at
  }
  courses {
    int id PK "chi tiết ở Hình 1.3"
  }
  users {
    int id PK "chi tiết ở Hình 1.2"
  }
```

</details>

## 2. Các bảng

Số dòng và dung lượng đo ngày 24/12/2026 trên nhánh `catalog-278`. Dung lượng gồm chỉ mục và TOAST; "–" là dưới 0,5 MB.

### 2.1 Người học và hoạt động

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `users` | 20.546 | 6 MB | Tài khoản. 20.544 người học của bộ dữ liệu (`is_dataset_user = true`, `dataset_user_id` = userId gốc), tài khoản đăng ký trên web và admin. `role` ∈ `user`, `admin`; `is_active` để khóa tài khoản |
| `learner_profiles` | 20.546 | 2,9 MB | Hồ sơ 1–1 với `users`: `field_cip_code` (→ CIP 2020), `career_onet_code` (→ O\*NET-SOC), `career_soc_major`, `interests` (chuỗi `a; b`). `*_input` / `*_match` lưu chữ đã gõ và cách ra mã. (Nhánh `main`: thêm 57.968 người học từ `data_cf_4114` với hồ sơ trống) |
| `learner_profile_extras` | 1 | – | Ngành / mục tiêu nghề **thứ 2…5** của một hồ sơ (từ 23/12/2026). Lựa chọn thứ nhất vẫn ở `learner_profiles` |
| `interactions` | 97.722 | 14 MB | **Lịch sử học**: đầu vào của gợi ý, ma trận Markov và Knowledge & Skills. Duy nhất theo (user, course) |
| `saved_courses` | 0 | – | Khóa đã lưu. Không ảnh hưởng điểm gợi ý |
| `activity_logs` | 1.239 | – | Nhật ký sự kiện (danh sách sự kiện: [FUNCTIONAL_FLOWS.md](FUNCTIONAL_FLOWS.md) §9) |
| `recommendation_runs` | 279 | – | Mỗi lần gợi ý: chế độ (`preset`), trọng số (JSONB), số khóa lịch sử, số ứng viên, độ trễ, phiên bản mô hình |
| `recommendation_items` | 2.295 | – | Từng khóa của một lần gợi ý: hạng, điểm, đóng góp từng thành phần (JSONB) |

#### Chi tiết cột – nhóm người học và hoạt động

Quy ước cho mọi bảng chi tiết cột ở mục 2:

- Cột **NULL** để trống nghĩa là `NOT NULL`, "có" nghĩa là cho phép NULL.
- `now()` là `timezone('UTC', now())`.
- Số đếm đo ngày 23/12/2026.

**`users`**: tài khoản (78.514 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Mã tài khoản trong hệ thống |
| `email` | varchar(255) | | UNIQUE | Email đăng nhập. Người học của bộ dữ liệu có email giả `…@dataset.local` |
| `password_hash` | varchar(100) | có | | Mật khẩu đã băm bằng bcrypt; không lưu mật khẩu gốc |
| `full_name` | varchar(150) | | | Tên hiển thị |
| `role` | varchar(10) | | CHECK `user`, `admin`; mặc định `user`; chỉ mục `ix_users_role` | Quyền: 78.513 `user`, 1 `admin` |
| `is_active` | boolean | | mặc định true | false = tài khoản bị khóa, không đăng nhập được |
| `is_dataset_user` | boolean | | mặc định false | true với 20.544 người học của bộ dữ liệu (nhánh `main`: 78.512); false với tài khoản đăng ký trên web |
| `dataset_user_id` | bigint | có | chỉ mục `ix_users_dataset_user_id` | `userId` gốc trong bộ dữ liệu, ví dụ 2064. NULL với tài khoản web |
| `created_at` | timestamp | | mặc định `now()` | Thời điểm tạo tài khoản (UTC) |
| `last_login_at` | timestamp | có | | Lần đăng nhập gần nhất |

**`learner_profiles`**: hồ sơ, quan hệ 1–1 với `users` (78.514 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `users.id` (CASCADE) | Hồ sơ của ai |
| `field_cip_code` | varchar(7) | có | FK → `cip_programs.code`; CHECK định dạng `^[0-9]{2}\.[0-9]{4}$` | Mã ngành CIP 2020, ví dụ `11.0701` |
| `field_of_study` | varchar(255) | có | CHECK: có tên thì phải có mã | Tên ngành của mã, ví dụ *Computer Science* |
| `field_input` | varchar(255) | có | | Chữ người học đã gõ trước khi chọn mã |
| `field_match` | varchar(20) | có | | Cách ra mã ngành: `rule` (2.129), `dataset_map` (164), `lexical` (1). Giá trị khác có thể có: `code`, `exact_name`, `semantic`, `browse`, `user_pick` |
| `career_onet_code` | varchar(10) | có | FK → `onet_occupations.code` | Mã nghề O\*NET-SOC 2019, ví dụ `15-1252.00` |
| `career_goal` | varchar(255) | có | CHECK: có tên thì phải có mã | Tên nghề của mã, ví dụ *Software Developers* |
| `career_soc_major` | varchar(7) | có | FK → `soc_major_groups.code`; CHECK = 2 số đầu của mã nghề + `-0000` | Nhóm nghề lớn, **suy từ mã nghề**, ví dụ `15-0000` |
| `career_input` | varchar(255) | có | | Chữ người học đã gõ |
| `career_match` | varchar(20) | có | | Cách ra mã nghề: `exact_title` (2.185), `dataset_map` (27), `lexical` (1). Có thể có: `alt_title`, `semantic`, `soc_major`, `user_pick` |
| `interests` | varchar(1000) | có | | Sở thích, cách nhau bằng `; `, ví dụ `Cloud Computing; Networking` |
| `onboarding_completed` | boolean | | mặc định false | Đã qua bước khai báo ban đầu chưa (20.544 true) |
| `updated_at` | timestamp | | mặc định `now()`, tự cập nhật | Lần sửa hồ sơ gần nhất |

**`learner_profile_extras`**: ngành / mục tiêu nghề bổ sung (thêm ngày 23/12/2026, `scripts/migrate_profile_multi.py`)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `learner_profiles.user_id` (CASCADE) | Hồ sơ của ai |
| `kind` | varchar(6) | | PK; CHECK `field`, `career` | Loại lựa chọn: ngành hay mục tiêu nghề |
| `position` | smallint | | PK; CHECK 2–5 | Thứ tự người học chọn. Vị trí 1 là ngành / nghề chính ở `learner_profiles` |
| `cip_code` | varchar(7) | có | FK → `cip_programs.code`; UNIQUE (`user_id`, `cip_code`) | Mã ngành CIP 2020 khi `kind = field`, ví dụ `11.0701` |
| `onet_code` | varchar(10) | có | FK → `onet_occupations.code`; UNIQUE (`user_id`, `onet_code`) | Mã nghề O\*NET-SOC 2019 khi `kind = career`, ví dụ `15-1252.00` |
| `input_text` | varchar(255) | có | | Chữ người học đã gõ trước khi chọn (như `field_input` / `career_input`) |
| `match_method` | varchar(20) | có | | Cách ra mã (như `field_match` / `career_match`), ví dụ `browse`, `lexical` |
| `created_at` | timestamp | | mặc định `now()` | Lúc thêm lựa chọn |

Ràng buộc `ck_profile_extra_code`: `kind = field` thì chỉ có `cip_code`, `kind = career` thì chỉ có `onet_code`. Trùng mã với lựa chọn chính được chặn ở `taxonomy_service.resolve_choices` (bỏ mã trùng). Bảng chỉ được ghi qua `taxonomy_service.write_choices`: mỗi lần lưu hồ sơ, danh sách gửi lên thay cả danh sách cũ, phần tử đầu vào `learner_profiles`, phần còn lại vào bảng này.

**`interactions`**: lịch sử học (97.722 dòng; nhánh `main` 359.643)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Cùng với `interaction_date` quyết định thứ tự lịch sử (phá hòa khi cùng ngày) |
| `user_id` | integer | | FK → `users.id` (CASCADE); UNIQUE (`user_id`, `course_id`) | Người học. Mỗi cặp (người, khóa) chỉ một dòng |
| `course_id` | integer | | FK → `courses.id` (**không** cascade); chỉ mục `ix_interactions_course` | Khóa đã học. Không xóa được khóa đã có lịch sử |
| `status` | varchar(12) | | CHECK `completed`, `not_learned` | `completed` = đã học (97.719 dòng), dùng cho gợi ý. `not_learned` = giữ bản ghi nhưng loại khỏi mọi tính toán (3 dòng) |
| `rating` | integer | có | CHECK 0–5 | Số sao: 5 (286.786), 4 (48.512), 3 (12.712), 2 (5.469), 1 (6.147). 0 = lượt của bộ dữ liệu không có sao (14) |
| `interaction_date` | date | | | Ngày học (từ 15/12/2013 đến 20/12/2026). Với bộ dữ liệu là ngày viết review |
| `source` | varchar(10) | | CHECK `dataset`, `web`; mặc định `web` | Nguồn: bộ dữ liệu (97.719) hay tạo trên web |
| `dataset_split` | varchar(5) | có | CHECK `train`, `val`, `test`, `cf` | Vai trò trong giao thức đánh giá: `train` 56.631 · `val` 20.544 · `test` 20.544 · `cf` 261.921 (lượt bổ sung từ `data_cf_4114`). NULL với lượt tạo trên web |
| `created_at` | timestamp | | mặc định `now()` | Lúc ghi dòng vào DB |
| `updated_at` | timestamp | | mặc định `now()`, tự cập nhật | Lúc sửa gần nhất, ví dụ khi chuyển sang `not_learned` |

**`saved_courses`**: khóa đã lưu (0 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `users.id` (CASCADE) | Người lưu |
| `course_id` | integer | | PK, FK → `courses.id`; chỉ mục `ix_saved_courses_course` | Khóa được lưu. Không ảnh hưởng điểm gợi ý |
| `created_at` | timestamp | | mặc định `now()` | Lúc lưu |

**`activity_logs`**: nhật ký sự kiện (1.182 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | bigint | | PK, tự tăng | |
| `user_id` | integer | có | FK → `users.id` (CASCADE); chỉ mục (`user_id`, `created_at`) | Ai làm. Cột cho phép NULL (hiện không dòng nào NULL) |
| `event_type` | varchar(30) | | chỉ mục (`event_type`, `created_at`) | Loại sự kiện: `recommend` 537, `login` 421, `view_course` 107, `logout` 30, `profile_update` 22, `complete` 21, `search` 18, `unenroll` 16… ([FUNCTIONAL_FLOWS.md](FUNCTIONAL_FLOWS.md) §9) |
| `course_id` | integer | có | FK → `courses.id`; chỉ mục `ix_activity_logs_course` | Khóa liên quan, nếu có |
| `detail` | varchar(1000) | có | | Chi tiết, ví dụ `mode=hybrid; k=10; top=[39, 676, 24, 2612, 428]` |
| `created_at` | timestamp | | mặc định `now()` | Thời điểm |

**`recommendation_runs`**: mỗi lần gợi ý (537 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | bigint | | PK, tự tăng | |
| `user_id` | integer | | FK → `users.id` (CASCADE); chỉ mục (`user_id`, `created_at`) | Gợi ý cho ai |
| `preset` | varchar(30) | | | Chế độ: `hybrid` 324, `lai_tat_ca` 116 (tên cũ của hybrid), `cf` 36 (đã gỡ), `markov` 21, `lexical` 20, `semantic` 19 |
| `weights` | jsonb | | | Trọng số từng thành phần của lần đó, ví dụ `{"markov": 0.3917, "lexical": 0.3041, "semantic": 0.3041}` (λ = 0,39) |
| `n_history` | integer | | | Số khóa đã học, ví dụ 9 |
| `n_candidates` | integer | | | Số khóa ứng viên được chấm, ví dụ 4.105 |
| `has_profile_vector` | boolean | | | Người học có vector hồ sơ không |
| `ncf_available` | boolean | | | Engine có nạp NCF không: true ở 267 lần trước 18/12/2026, false từ khi gỡ NCF |
| `latency_ms` | double precision | | | Thời gian tính, ví dụ 593,8 ms |
| `artifact_version` | varchar(60) | | | Phiên bản mô hình đã dùng, ví dụ `hybrid-lambda-20261220-213451` |
| `created_at` | timestamp | | mặc định `now()` | Thời điểm |

**`recommendation_items`**: từng khóa trong một lần gợi ý (4.690 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `run_id` | bigint | | PK, FK → `recommendation_runs.id` (CASCADE) | Thuộc lần gợi ý nào |
| `rank` | integer | | PK | Hạng hiển thị 1…K |
| `course_id` | integer | | FK → `courses.id`; chỉ mục `ix_recitems_course` | Khóa được gợi ý |
| `score` | double precision | | | Điểm hybrid, ví dụ 21,2175 |
| `components` | jsonb | | | Đóng góp (trọng số × z) của từng thành phần, ví dụ `{"markov": 19.5695, "lexical": 0.9479, "semantic": 0.7002}`. Tổng các phần = `score` |

### 2.2 Khóa học

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `courses` | 278 | 1,2 MB | Danh mục khóa học. `vector_index` = hàng của khóa trong mọi ma trận của mô hình (0–277 là khóa của tập đánh giá). `skills_text` = kỹ năng đạt được; `required_skills_text` = yêu cầu đầu vào; `series`, `series_order`, `prerequisite_source` cho luật chuỗi; `is_active` để ẩn khóa |
| `skills` | 1.119 | – | Kỹ năng đã chuẩn hóa |
| `course_skills` | 4.086 | – | Khóa – kỹ năng, `kind` ∈ `gained`, `required`. Phục vụ bộ lọc |
| `course_categories` | 788 | – | Lĩnh vực / lĩnh vực con của khóa (`kind` ∈ `domain`, `subdomain`). Phục vụ bộ lọc |

#### Chi tiết cột – nhóm khóa học

**`courses`**: danh mục khóa học (278 dòng; nhánh `main` 4.114). Ví dụ trong bảng là khóa `id` 49 *The Data Scientist's Toolbox*.

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Mã khóa trong hệ thống, ví dụ 49 |
| `course_key` | varchar(40) | | UNIQUE | `courseId` gốc của nền tảng, ví dụ `iSxVEG07EeW3YxLB1q9I2w` |
| `vector_index` | integer | | UNIQUE | Hàng của khóa trong mọi ma trận mô hình, ví dụ 48. 0–177 là Coursera của tập đánh giá, 178–277 là Udemy, 278–4.113 là phần mở rộng |
| `slug` | varchar(200) | | UNIQUE | Đường dẫn trên web, ví dụ `data-scientists-tools` |
| `title` | varchar(300) | | | Tên khóa. Là chunk `title` |
| `description` | text | có | | Mô tả. Là chunk `description` (mọi khóa đều có) |
| `content` | text | có | | Giáo trình theo module. Là chunk `syllabus` |
| `n_modules`, `n_lessons` | integer | có | | Số module và số bài, ví dụ 4 và 18 |
| `learning_objectives` | text | có | | Mục tiêu học. Là chunk `learn`. NULL ở 1.831 khóa |
| `skills_text` | text | có | | Kỹ năng đạt được, cách nhau bằng `; `. Là chunk `skills`. Cũng là nguồn của *Knowledge & Skills* |
| `required_skills_text` | text | có | | Kỹ năng yêu cầu đầu vào, cách nhau bằng `; `. Là chunk `prereq`, đồng thời dùng cho luật kỹ năng (có ở 2.207 khóa) |
| `recommended_background` | text | có | | Nền tảng khuyến nghị (văn bản gốc) |
| `prerequisite_raw` | text | có | | Câu tiên quyết gốc của khóa |
| `prerequisite_source` | varchar(30) | có | | `required_skills_text` được xác định từ đâu (xem bảng giá trị bên dưới) |
| `level` | varchar(20) | có | chỉ mục `ix_courses_level` | `BEGINNER` 2.205, `INTERMEDIATE` 1.013, `MIXED` 774, `ADVANCED` 107, NULL 15 |
| `language` | varchar(10) | có | | Ngôn ngữ: `en` cho cả 278 khóa |
| `domain`, `subdomain` | varchar(300) | có | | Lĩnh vực / lĩnh vực con dạng chuỗi `a; b`, ví dụ `Data Science; Math and Logic`. Bản tách dòng ở `course_categories` |
| `specialization` | varchar(300) | có | | Tên chương trình (specialization / certificate) chứa khóa |
| `series` | varchar(300) | có | chỉ mục (`series`, `series_order`) | Tên chuỗi khóa dùng cho luật chuỗi, ví dụ *Data Science: Foundations using R*. Có ở 1.184 khóa, thuộc 280 chuỗi |
| `series_order` | integer | có | | Thứ tự trong chuỗi, ví dụ 1 |
| `partner` | varchar(300) | có | | Trường / đối tác, ví dụ *Johns Hopkins University* |
| `instructors` | varchar(1000) | có | | Giảng viên |
| `duration_hours` | double precision | có | | Thời lượng (giờ), ví dụ 18,0 |
| `rating` | double precision | có | | Điểm sao trung bình **trên nền tảng**, ví dụ 4,59 |
| `rating_count`, `review_count` | integer | có | | Số lượt chấm sao, số review trên nền tảng, ví dụ 34.111 và 7.188 |
| `enrollment_count` | integer | có | | Số đăng ký trên nền tảng, ví dụ 778.572 |
| `learners_in_data` | integer | | mặc định 0 | Số người học chụp từ CSV lúc nhập, ví dụ 7.178. **Đã lỗi thời, không hiển thị**: web đếm trực tiếp từ `interactions` |
| `in_specialization` | boolean | | mặc định false | Khóa thuộc một chương trình (2.469 khóa) |
| `is_active` | boolean | | mặc định true | false = ẩn khóa khỏi web và gợi ý (hiện cả 278 khóa đều true) |
| `created_at` | timestamp | | mặc định `now()` | Lúc nhập |

Giá trị của `prerequisite_source` (định nghĩa theo `data_Final/README.md`):

| Giá trị | Số khóa | Ý nghĩa |
|---|---:|---|
| `beginner_none` | 1.167 | Khóa cơ bản, không nêu tiên quyết, nên xem như không yêu cầu |
| `text` | 1.117 | Yêu cầu trích từ văn bản tiên quyết / nền tảng khuyến nghị của khóa |
| `spec_prev` | 1.038 | Tiên quyết là khóa liền trước trong chuỗi; yêu cầu lấy từ kỹ năng của khóa đó |
| `explicit_none` | 432 | Khóa ghi rõ không cần kiến thức trước |
| `unknown` | 285 | Không xác định được |
| `spec_ref` | 75 | Văn bản tiên quyết nhắc tới một khóa cụ thể |

**`skills`**: kỹ năng đã chuẩn hóa (2.464 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | |
| `name` | varchar(200) | | UNIQUE | Tên kỹ năng, ví dụ *A/B Testing* |

**`course_skills`**: khóa – kỹ năng (71.863 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `course_id` | integer | | PK, FK → `courses.id` (CASCADE) | |
| `skill_id` | integer | | PK, FK → `skills.id` (CASCADE); chỉ mục (`skill_id`, `kind`) | |
| `kind` | varchar(10) | | PK; CHECK `gained`, `required` | `gained` = khóa dạy kỹ năng này (53.915 dòng); `required` = khóa yêu cầu kỹ năng này (17.948 dòng). Dùng cho bộ lọc theo kỹ năng |

**`course_categories`**: khóa – lĩnh vực (12.970 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `course_id` | integer | | PK, FK → `courses.id` (CASCADE) | |
| `kind` | varchar(10) | | PK; CHECK `domain`, `subdomain`; chỉ mục (`kind`, `name`) | Lĩnh vực (5.985 dòng) hay lĩnh vực con (6.985 dòng) |
| `name` | varchar(150) | | PK | Tên, ví dụ *Arts and Humanities* |

### 2.3 Danh mục chuẩn

Chi tiết nguồn và cách tra cứu: [TAXONOMY.md](TAXONOMY.md).

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `cip_programs` | 2.325 | 13 MB | CIP 2020. `definition` là văn bản chunk `field`; `vector` (BGE-M3) để gợi ý ngành gần nghĩa |
| `soc_major_groups` | 23 | – | 23 nhóm nghề lớn SOC 2018 |
| `onet_occupations` | 1.016 | 11 MB | Nghề O\*NET-SOC 2019. `description` là văn bản chunk `career`; `vector_doc`, `vector_title` để gợi ý nghề gần nghĩa |
| `onet_alt_titles` | 58.575 | 12 MB | Chức danh thay thế để tra nghề. Cột `vector` (halfvec) chỉ có khi chạy `migrate_taxonomy --alt-vectors` |
| `taxonomy_aliases` | 162 | – | Bảng tra tất định "chữ đã chuẩn hóa → mã" |

#### Chi tiết cột – nhóm danh mục chuẩn

**`cip_programs`**: ngành CIP 2020 (2.325 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `code` | varchar(7) | | PK | Mã 6 chữ số, ví dụ `11.0701` |
| `title` | varchar(255) | | | Tên ngành, ví dụ *Computer Science* |
| `definition` | text | | | Định nghĩa CIP, ví dụ *"A program that focuses on computer theory, computing problems and solutions…"*. **Đây là văn bản chunk `field`** của hồ sơ |
| `series_code`, `series_title` | varchar(5), varchar(255) | | | Cấp 4 chữ số, ví dụ `11.07` *Computer Science* |
| `family_code`, `family_title` | varchar(2), varchar(255) | | | Cấp 2 chữ số, ví dụ `11` *Computer and Information Sciences and Support Services* |
| `action` | varchar(30) | có | | Thay đổi so với CIP 2010: *No substantive changes* 1.568, *New* 460, *Moved from* 145, *Moved to* 145, *Deleted* 7 |
| `cross_references` | text | có | | Mã liên quan, ví dụ `14.0901 - Computer Engineering, General.` |
| `examples` | text | có | | Ví dụ chương trình đào tạo |
| `selectable` | boolean | | mặc định true | true ở 2.143 mã chọn được; false ở 182 mã *Reserved* / đã dời / đã xóa |
| `vector` | vector(1024) | có | | Vector BGE-M3 của "tên. Field of study: …" để gợi ý ngành gần nghĩa khi gõ (có ở 2.143 mã) |

**`soc_major_groups`**: nhóm nghề lớn SOC 2018 (23 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `code` | varchar(7) | | PK | Ví dụ `15-0000` |
| `name` | varchar(255) | | | Ví dụ *Computer and Mathematical Occupations* |

**`onet_occupations`**: nghề O\*NET-SOC 2019 (1.016 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `code` | varchar(10) | | PK | Ví dụ `15-2051.00` |
| `title` | varchar(255) | | | Ví dụ *Data Scientists* |
| `description` | text | có | | Mô tả nghề, ví dụ *"Develop and implement a set of techniques or analytics applications…"*. **Đây là văn bản chunk `career`** của hồ sơ |
| `soc_detailed` | varchar(7) | | | Nghề chi tiết SOC = 7 ký tự đầu của mã, ví dụ `15-2051` |
| `soc_major` | varchar(7) | | FK → `soc_major_groups.code`; chỉ mục | Nhóm nghề lớn, ví dụ `15-0000` |
| `vector_doc` | vector(1024) | có | | BGE-M3 của "tên. mô tả", để gợi ý nghề gần nghĩa |
| `vector_title` | vector(1024) | có | | BGE-M3 của riêng tên nghề |

**`onet_alt_titles`**: chức danh thay thế (58.575 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | |
| `onet_code` | varchar(10) | | FK → `onet_occupations.code` (CASCADE); UNIQUE (`onet_code`, `title`) | Thuộc nghề nào, ví dụ `15-2051.00` |
| `title` | varchar(255) | | | Chức danh khác của nghề, ví dụ *Analytics Consultant* |
| `title_key` | varchar(255) | | chỉ mục `ix_onet_alt_titles_key` | Chữ đã chuẩn hóa để tra, ví dụ `analytics consultant` |
| `vector` | halfvec(1024) | có | | Tùy chọn (`migrate_taxonomy --alt-vectors`). Hiện NULL ở mọi dòng |

**`taxonomy_aliases`**: bảng tra "chữ → mã" (162 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | |
| `kind` | varchar(10) | | CHECK `field`, `career`; UNIQUE (`kind`, `key`) | Tra ngành (95 dòng) hay nghề (67 dòng) |
| `key` | varchar(255) | | | Chữ đã chuẩn hóa, ví dụ `computer science` |
| `raw_example` | varchar(255) | có | | Một chữ gốc ví dụ, ví dụ *Computer Science* |
| `cip_code` | varchar(7) | có | FK → `cip_programs.code` | Mã ngành ra được, ví dụ `11.0701` |
| `onet_code` | varchar(10) | có | FK → `onet_occupations.code` | Mã nghề ra được |
| `soc_major` | varchar(7) | có | FK → `soc_major_groups.code` | Nhóm nghề ra được |
| `method` | varchar(20) | | | Nguồn của dòng tra: `notebook` (90), `quy_tac` (72) |
| `needs_review` | boolean | | mặc định false | Cần người xem lại (hiện 0 dòng) |
| `n_learners` | integer | | mặc định 0 | Số người học của bộ dữ liệu dùng chữ này, ví dụ 304 |

### 2.4 Mô hình lai

Khái niệm vector, cách lưu và ví dụ: mục 5. Đặc tả cột ở cuối mục này; giải thích sâu từng bảng: mục 6.

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `embedding_models` | 1 | – | Mô hình mã hóa: `BAAI/bge-m3`, 1.024 chiều, 2.048 token |
| `rec_model_versions` | 1 | – | Phiên bản mô hình: tham số, artifact, kết quả đánh giá. Chỉ một bản `is_active` |
| `course_chunks` | 1.504 | 1,3 MB | Văn bản 6 chunk của khóa (chỉ chunk khác rỗng) |
| `course_chunk_embeddings` | 1.504 | 8,2 MB | Vector BGE-M3 của chunk khóa |
| `course_chunk_lexical` | 1.504 | 1,1 MB | Trọng số BM25 (`sparsevec`) của chunk khóa, theo phiên bản |
| `lexical_terms` | 17.041 | 1,9 MB | Từ điển BM25 của phiên bản (`term_id` = chiều của sparsevec) |
| `fusion_weights` | 108 | – | 54 ô × 2 họ: vị trí trong vector đặc trưng XGBoost, cách gộp, độ quan trọng |
| `learner_profile_chunks` | 17.953 | 5 MB | Văn bản chunk hồ sơ của 14.216 người có hồ sơ (`field` 2.294, `career` 2.213, `interests` 13.444) |
| `learner_profile_chunk_embeddings` | 17.953 | 98 MB | Vector BGE-M3 của chunk hồ sơ |

#### Chi tiết cột – nhóm mô hình lai

Giải thích cách dùng từng bảng và ví dụ đầy đủ ở mục 5–6. Bảng dưới là đặc tả cột.

**`embedding_models`** (1 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | smallint | | PK, tự tăng | Hiện là 2 |
| `name` | varchar(100) | | UNIQUE | `BAAI/bge-m3` |
| `dim` | integer | | | 1024. Trigger buộc mọi vector của mô hình đúng số chiều này |
| `text_prefix` | varchar(40) | | mặc định `''` | Tiền tố thêm trước văn bản khi mã hóa; BGE-M3 không dùng |
| `max_tokens` | integer | | | 2048 |
| `normalized` | boolean | | mặc định true | Vector chuẩn hóa L2, nên cosine = tích vô hướng |
| `created_at` | timestamp | | mặc định `now()` | |

**`rec_model_versions`** (1 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Hiện là 16 |
| `version` | varchar(60) | | UNIQUE | `hybrid-lambda-20261220-213451` |
| `method` | varchar(120) | | | `Công thức λ (mục 3b)` |
| `embedding_model_id` | smallint | | FK → `embedding_models.id` | Mô hình mã hóa của phiên bản |
| `bm25_k1`, `bm25_b` | double precision | | | 0,9 và 0,75 |
| `vocab_size` | integer | | | 210.215 thuật ngữ = số chiều của `sparsevec` |
| `tokenizer` | jsonb | | | Tham số tách từ: `{"stop_words": "english", "ngram_range": [1, 2], "min_df": 2, "max_df": 0.5}` |
| `config` | jsonb | | | 17 khóa, trong đó có `formula` (μ, β, λmax), `content` (2 XGBoost, 54 ô), `pair_fill`, `markov`, `catalog`, `course_chunks`, `profile_chunks`… |
| `metrics` | jsonb | | | 9 khóa, gồm `methods` (val / test từng phương pháp), `paired` (so cặp, KTC 95%), `groups`, `protocol`, `cf_4114`… |
| `artifact_dir` | varchar(300) | | | Thư mục file mô hình, ví dụ `hybrid\hybrid-lambda-20261220-213451` |
| `artifact_sha256` | jsonb | | | sha256 của từng file artifact. Engine kiểm trước khi nạp |
| `is_active` | boolean | | mặc định false; chỉ mục duy nhất `WHERE is_active` | Chỉ một phiên bản phục vụ tại một thời điểm |
| `created_at` | timestamp | | mặc định `now()` | |

**`course_chunks`** (1.504 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | |
| `course_id` | integer | | FK → `courses.id` (CASCADE); UNIQUE (`course_id`, `chunk_key`) | |
| `chunk_key` | varchar(12) | | CHECK 6 giá trị; chỉ mục | `title` 278, `description` 278, `syllabus` 278, `skills` 278, `learn` 217, `prereq` 175 |
| `content` | text | | CHECK độ dài > 0 | Văn bản chunk. Chỉ lưu chunk khác rỗng |
| `n_chars` | integer | | | Số ký tự (trung bình 924, lớn nhất 36.888) |
| `content_sha1` | varchar(40) | | | sha1 của văn bản, để phát hiện vector cũ khi văn bản đổi |

**`course_chunk_embeddings`** (1.504 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `chunk_id` | integer | | PK, FK → `course_chunks.id` (CASCADE) | |
| `model_id` | smallint | | PK, FK → `embedding_models.id`; chỉ mục | |
| `vector` | vector | | trigger `trg_cce_dim` kiểm số chiều | 1.024 số thực, ví dụ `[-0.0166, -0.0143, -0.0189, …]` |
| `content_sha1` | varchar(40) | | | sha1 của văn bản lúc mã hóa. Khác `course_chunks.content_sha1` nghĩa là vector đã cũ |
| `created_at` | timestamp | | mặc định `now()` | |

**`course_chunk_lexical`** (1.504 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `chunk_id` | integer | | PK, FK → `course_chunks.id` (CASCADE) | |
| `model_version_id` | integer | | PK, FK → `rec_model_versions.id` (CASCADE); chỉ mục | Trọng số thuộc từ điển của phiên bản nào |
| `weights` | sparsevec | | trigger `trg_ccl_dim` kiểm kích thước = `vocab_size` | Trọng số BM25 của từng thuật ngữ có trong chunk (chiều = `term_id`) |
| `n_terms` | integer | | | Số thuật ngữ khác 0, ví dụ 7 |
| `doc_len` | double precision | | | Độ dài chunk tính theo số thuật ngữ (dl trong công thức BM25), ví dụ 7 |

**`lexical_terms`** (17.041 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `model_version_id` | integer | | PK, FK → `rec_model_versions.id` (CASCADE) | |
| `term_id` | integer | | PK | Chỉ số chiều trong `sparsevec`, ví dụ 0, 1 |
| `term` | varchar(200) | | UNIQUE (`model_version_id`, `term`) | Từ đơn hoặc cụm 2 từ, ví dụ `00`, `00 addition` |

**`fusion_weights`** (108 dòng = 54 ô × 2 họ)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `model_version_id` | integer | | PK, FK → `rec_model_versions.id` (CASCADE) | |
| `family` | varchar(10) | | PK; CHECK `lexical`, `semantic` | BM25 hay BGE-M3 |
| `query_side` | varchar(8) | | PK; CHECK `course`, `profile` | Ô lịch sử (36 ô / họ) hay ô hồ sơ (18 ô / họ) |
| `query_chunk` | varchar(12) | | PK | Chunk phía truy vấn: chunk khóa đã học hoặc `field` / `career` / `interests` |
| `doc_chunk` | varchar(12) | | PK; CHECK 6 giá trị | Chunk của khóa ứng viên |
| `position` | smallint | | | Cột của ô trong vector đặc trưng XGBoost (`f0` … `f53`) |
| `aggregation` | varchar(6) | có | CHECK: có giá trị khi và chỉ khi `query_side = 'course'` | Cách gộp nhiều khóa đã học: `tong` (67 ô) hoặc `max` (5 ô). NULL ở 36 ô hồ sơ |
| `coef` | double precision | | | Độ quan trọng (total gain) của ô trong XGBoost, tổng một họ = 1, ví dụ 0,0203 |
| `fill_value` | double precision | có | | Dự phòng; hiện NULL ở mọi dòng. Giá trị thay cho ô thiếu chunk nằm trong `rec_model_versions.config.pair_fill` |

**`learner_profile_chunks`** (17.951 dòng của 14.216 người)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `users.id` (CASCADE) | |
| `chunk_key` | varchar(12) | | PK; CHECK `field`, `career`, `interests`, `field_2`…`field_5`, `career_2`…`career_5` | `interests` 13.444, `field` 2.294, `career` 2.213. `field_k` / `career_k` là ngành / nghề thứ k (`learner_profile_extras`) |
| `content` | text | | CHECK độ dài > 0 | Văn bản chunk, ví dụ `Algorithms, Machine Learning` |
| `content_sha1` | varchar(40) | | | Lưu hồ sơ chỉ mã hóa lại chunk có sha1 đổi |
| `source` | varchar(60) | | | Văn bản lấy từ đâu: `learner_profiles.interests`, `cip_programs.definition`, `onet_occupations.description` |
| `updated_at` | timestamp | | mặc định `now()`, tự cập nhật | |

**`learner_profile_chunk_embeddings`** (17.951 dòng)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id`, `chunk_key` | integer, varchar(12) | | PK; FK ghép → `learner_profile_chunks` (CASCADE) | Vector của chunk nào |
| `model_id` | smallint | | PK, FK → `embedding_models.id`; chỉ mục | |
| `vector` | vector | | trigger `trg_lpce_dim` kiểm số chiều | 1.024 số thực |
| `content_sha1` | varchar(40) | | | sha1 văn bản lúc mã hóa |
| `created_at` | timestamp | | mặc định `now()` | |

### 2.5 Dữ liệu tính khi đọc (không lưu)

| Dữ liệu | Cách tính |
|---|---|
| Knowledge & Skills | Hợp `skills_text` của các khóa `completed`: tách theo `;`, chuẩn hóa nhãn, gộp nhãn trùng (không phân biệt hoa thường), đếm số khóa cung cấp mỗi kỹ năng |
| Câu tóm tắt hồ sơ (`profile_text`) | Ghép ngành, sở thích, mục tiêu nghề (`recsys.components.profile_text`) |
| Trạng thái vector hồ sơ (`has_vector`, `vector_updated_at`) | Đọc từ `learner_profile_chunk_embeddings` |
| Ma trận Markov, độ phổ biến | Đếm từ `interactions` khi backend nạp engine và mỗi khi bảng này thay đổi |

## 3. Ràng buộc toàn vẹn

| Loại | Ràng buộc |
|---|---|
| Khóa ngoại | Mọi quan hệ ở mục 1. Bảng con của `users`, `courses` (chunk, kỹ năng, lĩnh vực) và `rec_model_versions` dùng `ON DELETE CASCADE`. Riêng `interactions.course_id` không cascade: không xóa được khóa đã có lịch sử |
| Duy nhất | `users.email`; `courses.course_key`, `slug`, `vector_index`; (user, course) của `interactions`; (course, chunk_key) của `course_chunks`; (phiên bản, term) của `lexical_terms`; một phiên bản `is_active` (chỉ mục duy nhất có điều kiện `WHERE is_active`) |
| CHECK – giá trị liệt kê | `interactions`: `status`, `source`, `dataset_split`, `rating` 0–5; `users.role`; `course_skills.kind`; `course_categories.kind`; `taxonomy_aliases.kind`; `course_chunks.chunk_key` (6 giá trị); `learner_profile_chunks.chunk_key` ∈ `field`, `career`, `interests`, `field_2…5`, `career_2…5`; `learner_profile_extras.kind`, `.position` 2–5; `fusion_weights` (họ, phía truy vấn, chunk, cách gộp) |
| CHECK – hồ sơ | Mã CIP đúng định dạng; tên ngành / nghề luôn đi kèm mã; nhóm SOC khớp mã nghề (5 ràng buộc `ck_profile_*`) |
| CHECK – nội dung | Chunk khóa / hồ sơ không rỗng |
| Trigger | `trg_cce_dim`, `trg_lpce_dim`: vector phải đúng số chiều của mô hình (`embedding_models.dim`). `trg_ccl_dim`: sparsevec phải đúng kích thước từ điển của phiên bản. Định nghĩa ở `app/db/ddl_extras.py` |

## 4. Chỉ mục

PostgreSQL không tự tạo chỉ mục cho khóa ngoại, nên mọi cột khóa ngoại đều có chỉ mục khai báo trong `models.py` (`FK_INDEXES`).

| Chỉ mục | Phục vụ |
|---|---|
| `uq_interaction_user_course`, `ix_interactions_course` | Lịch sử của một người; đếm lượt học theo khóa |
| `ix_courses_level`, `ix_courses_series` | Lọc theo cấp độ; tra khóa cùng chuỗi |
| `ix_course_skills_skill`, `ix_course_categories_name` | Lọc theo kỹ năng / lĩnh vực |
| `uq_course_chunk`, khóa chính của `*_chunk_embeddings`, `course_chunk_lexical` | Nạp chunk và vector của mô hình |
| `ix_onet_alt_titles_key`, `uq_taxonomy_alias` | Tra ngành / nghề theo chữ |
| `ix_activity_user_time`, `ix_activity_type_time`, `ix_recruns_user_time` | Nhật ký theo thời gian |

**Không dùng chỉ mục ANN (HNSW / IVFFlat) cho vector chunk:**

- Engine nạp toàn bộ vector vào bộ nhớ một lần và tính cosine **chính xác** bằng NumPy; không có truy vấn láng giềng gần nào chạy trong PostgreSQL.
- Tra ngành / nghề gần nghĩa dùng `<=>` trên vài nghìn dòng, quét tuần tự đủ nhanh.
- Chỉ mục HNSW cũ (152 MB) chưa từng được dùng và đã gỡ ngày 17/12/2026. Test `test_schema_is_lean_and_constrained` kiểm tra không còn chỉ mục HNSW.

## 5. Vector: khái niệm, cách lưu và cách dùng

Mục này trả lời ba câu hỏi theo thứ tự:

1. **Vector là gì, vì sao hệ thống cần nó?** (5.1–5.4)
2. **Vector được lưu ở bảng nào, dạng gì?** (5.5–5.7)
3. **Từ các vector đã lưu, hệ thống tính ra điểm gợi ý thế nào?** (5.8)

Xuyên suốt mục là một ví dụ có thật trong DB: **người học 1068** và **khóa 48** "Excel Skills for Business: Advanced". Đây cũng là khóa xếp #1 trong ví dụ phản hồi của [API.md](API.md). Số liệu đo ngày 21/12/2026 trên phiên bản `hybrid-lambda-20261220-213451` (`model_version_id = 16`). Mô tả từng cột của các bảng ở [mục 6](#6-lưu-trữ-mô-hình-lai-chi-tiết-từng-bảng).

### 5.1 Vì sao cần vector

Để gợi ý, hệ thống phải trả lời liên tục các câu hỏi dạng: *"Khóa X giống khóa người này vừa học đến mức nào?"*, *"Khóa X hợp với nghề Data Scientist đến mức nào?"*. Máy tính không so được hai đoạn văn bản trực tiếp. Nó cần đổi mỗi đoạn văn bản thành **một dãy số** (vector), rồi dùng một công thức để so hai dãy số và ra **một con số** đo độ giống.

Hệ thống có ba loại dữ liệu, mỗi loại cần một cách biểu diễn khác nhau:

| Dữ liệu | Câu hỏi cần trả lời | Cách biểu diễn | Lưu vector trong DB? |
|---|---|---|---|
| **Khóa học** (tên, kỹ năng, mô tả…) | Khóa này nói về gì, giống khóa khác đến đâu? | Vector từ vựng BM25 **và** vector ngữ nghĩa BGE-M3 | Có, cả hai loại |
| **Hồ sơ** (ngành, nghề, sở thích) | Người này muốn học về gì? | Vector ngữ nghĩa BGE-M3 | Có, chỉ BGE-M3 (vector từ vựng tính lúc chạy, xem 5.9) |
| **Lịch sử học** | Người này đã học gì, theo thứ tự nào? Người khác học gì tiếp sau đó? | Dòng dữ liệu bình thường, đếm lúc chạy | **Không** (xem 5.7) |

Hai cách đổi văn bản thành vector được giải thích ở 5.2 (BM25) và 5.3 (BGE-M3).

### 5.2 Cách 1 – Vector từ vựng (BM25): so bằng từ chung

**Ý tưởng:** hai văn bản càng có nhiều **từ chung**, và từ chung càng **hiếm**, thì càng giống nhau.

**Bước 1. Tách thành thuật ngữ.** Viết thường, bỏ từ dừng (the, for, of…), lấy từng từ đơn và từng cặp từ đứng liền nhau.

```
"Excel Skills for Business: Advanced"
  → bỏ "for" → excel, skills, business, advanced
  → cặp từ   → excel skills, skills business, business advanced
  → 7 thuật ngữ
```

**Bước 2. Tra từ điển.** Từ điển của phiên bản có 210.215 thuật ngữ, mỗi thuật ngữ có một số thứ tự (`lexical_terms.term_id`). Vector của một đoạn văn bản có 210.215 ô, mỗi ô ứng với một thuật ngữ. Ô của thuật ngữ có trong văn bản mang một trọng số; mọi ô còn lại bằng 0.

**Bước 3. Tính trọng số BM25** cho từng thuật ngữ có mặt. Trọng số lớn khi:

| Yếu tố | Ý nghĩa | Ví dụ trong tên khóa 48 |
|---|---|---|
| Thuật ngữ **hiếm** (idf) | Từ ít khóa dùng thì mang nhiều thông tin hơn | "business" có trong 191 / 4.114 tên khóa → 3,04. "business advanced" chỉ có trong 2 tên khóa → 7,34 |
| Xuất hiện **nhiều lần** (tf) | Lặp lại thì tăng, nhưng có trần (tham số k1 = 0,9) | Tên khóa ngắn, mỗi thuật ngữ xuất hiện 1 lần |
| Đoạn văn **ngắn** (b) | Cùng một từ, đoạn ngắn hơn thì từ đó chiếm tỷ trọng lớn hơn (b = 0,75) | "business" nặng 3,04 trong tên "Advanced" (7 thuật ngữ) nhưng chỉ 2,76 trong tên "Intermediate II" (9 thuật ngữ) |

Công thức chính xác ở mục 6.4.

**Bước 4. So hai văn bản.** Văn bản đóng vai **câu hỏi** (khóa đã học, hoặc hồ sơ) chỉ cần biết *có* thuật ngữ nào, nên dùng vector **nhị phân** (có = 1, không = 0). Văn bản đóng vai **tài liệu** (khóa ứng viên) dùng vector **trọng số**. Điểm = tổng trọng số của tài liệu tại các thuật ngữ mà câu hỏi cũng có.

Ví dụ: người học đã học "Excel Skills for Business: **Intermediate II**", hệ thống so với tên khóa 48 "Excel Skills for Business: **Advanced**":

| Thuật ngữ | Câu hỏi: tên "Intermediate II" (nhị phân) | Tài liệu: tên "Advanced" (trọng số) | Được cộng |
|---|:---:|---:|---:|
| excel | 1 | 4,324 | 4,324 |
| skills | 1 | 4,251 | 4,251 |
| business | 1 | 3,041 | 3,041 |
| excel skills | 1 | 6,760 | 6,760 |
| skills business | 1 | 6,760 | 6,760 |
| advanced | 0 | 4,018 | – |
| business advanced | 0 | 7,343 | – |
| intermediate, ii, intermediate ii, business intermediate | 1 | 0 | – |
| **Điểm BM25** | | | **25,136** |

Còn "The Science of Success" không có thuật ngữ nào chung với tên khóa 48, nên điểm BM25 = **0**.

**Điểm mạnh:** chính xác khi hai văn bản dùng cùng từ, và giải thích được ngay ("chung các từ excel, skills…").
**Điểm yếu:** không hiểu nghĩa. "Microsoft SQL for Beginners" cũng là công cụ xử lý dữ liệu như Excel, nhưng không chung từ nào với tên khóa 48, nên điểm BM25 = 0.

### 5.3 Cách 2 – Vector ngữ nghĩa (BGE-M3): so bằng nghĩa

**Ý tưởng:** một mô hình ngôn ngữ đã học từ rất nhiều văn bản (BGE-M3) đọc cả đoạn văn và trả về **1.024 số**. Có thể hình dung 1.024 số này là **tọa độ của đoạn văn trên một "bản đồ nghĩa"**: các đoạn văn cùng nói về một chủ đề nằm gần nhau, dù dùng từ khác nhau. Từng số riêng lẻ không mang tên hay ý nghĩa có thể đọc được; chỉ vị trí tương đối giữa các vector là có ý nghĩa.

```
"Excel Skills for Business: Advanced"  →  BGE-M3  →  [-0.0295, 0.0106, -0.0390, 0.0004, … ]  (1.024 số)
```

**So hai vector bằng cosine:** đo góc giữa hai vector, từ −1 đến 1. Càng gần 1 thì càng cùng hướng, tức càng giống nghĩa. Mọi vector đã được chuẩn hóa độ dài = 1, nên cosine chỉ là tổng của 1.024 phép nhân từng cặp số (tích vô hướng), tính rất nhanh.

So tên khóa 48 với tên một số khóa khác:

| Khóa | Cosine (BGE-M3) | Điểm BM25 | Nhận xét |
|---|---:|---:|---|
| Excel Skills for Business: Intermediate II | 0,879 | 25,136 | Cùng chuỗi, cùng chủ đề: cả hai cách đều thấy giống |
| Microsoft SQL for Beginners | 0,659 | 0 | Không chung từ nhưng cùng mảng công cụ dữ liệu: **chỉ BGE-M3 thấy** |
| Data Science Math Skills | 0,607 | 4,251 | Chỉ chung từ "skills", nghĩa liên quan vừa phải |
| The Science of Success | 0,394 | 0 | Khác chủ đề: cả hai cách đều thấy xa |

**Hai cách bổ sung cho nhau,** vì vậy hệ thống dùng cả hai:

| | Vector từ vựng (BM25) | Vector ngữ nghĩa (BGE-M3) |
|---|---|---|
| Mỗi ô của vector là | Một thuật ngữ cụ thể, đọc được tên | Một đặc trưng nghĩa, không đọc được tên |
| Số ô | 210.215, hầu hết bằng 0 (**vector thưa**) | 1.024, đều khác 0 (**vector dày**) |
| Lưu trong DB | Chỉ các cặp (vị trí, giá trị) khác 0: kiểu `sparsevec` | Đủ 1.024 số: kiểu `vector` |
| So hai đoạn bằng | Tổng trọng số của thuật ngữ chung | Cosine |
| Mạnh khi | Hai đoạn dùng đúng cùng từ | Hai đoạn cùng nghĩa nhưng khác từ |
| Yếu khi | Đồng nghĩa, diễn đạt khác | Cần phân biệt chi tiết chính xác (tên công cụ, phiên bản) |

### 5.4 Vì sao chia văn bản thành chunk

Một khóa học gồm nhiều trường rất khác nhau: tên khóa dài 35 ký tự, còn nội dung chương trình dài 4.724 ký tự. Nếu gộp tất cả thành một vector, phần dài sẽ lấn át phần ngắn, và không còn biết sự giống nhau đến từ đâu. Vì vậy mỗi trường được tách thành một **chunk** và có vector riêng:

| Chunk của khóa (`course_chunks.chunk_key`) | Nội dung | Chunk của hồ sơ (`learner_profile_chunks.chunk_key`) | Nội dung |
|---|---|---|---|
| `title` | Tên khóa | `field` | Định nghĩa ngành CIP |
| `skills` | Kỹ năng đạt được | `career` | Mô tả nghề O\*NET |
| `learn` | Mục tiêu học tập | `interests` | Sở thích |
| `prereq` | Yêu cầu đầu vào | | |
| `description` | Mô tả | | |
| `syllabus` | Nội dung chương trình | | |

Khi so, hệ thống so **từng cặp chunk**, mỗi cặp gọi là một **ô**:

- **36 ô lịch sử** = 6 chunk của khóa đã học × 6 chunk của khóa ứng viên. Ví dụ ô `title → title`: tên khóa đã học so với tên khóa ứng viên.
- **18 ô hồ sơ** = 3 chunk hồ sơ × 6 chunk của khóa ứng viên. Ví dụ ô `career → skills`: mô tả nghề so với kỹ năng khóa dạy.

Mỗi họ (BM25, BGE-M3) có đủ 54 ô. Mô hình XGBoost tự học ô nào quan trọng; ví dụ ô `career → skills` thường có ích hơn ô `interests → syllabus`.

### 5.5 Lưu vector khóa học

Mỗi khóa có tối đa 6 chunk. Mỗi chunk được lưu ở **ba bảng**: văn bản, vector ngữ nghĩa, vector từ vựng.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG1[" "]
    direction LR
    C["courses<br/>id 48, vector_index 47<br/>Excel Skills for Business: Advanced"] --> CC["course_chunks<br/>6 dòng: title, skills, learn,<br/>prereq, description, syllabus"]
    CC -->|"mỗi chunk 1 dòng"| CE["course_chunk_embeddings<br/>vector 1.024 số (BGE-M3)"]
    CC -->|"mỗi chunk 1 dòng / phiên bản"| CL["course_chunk_lexical<br/>sparsevec BM25"]
    CL -.->|"tra tên thuật ngữ"| LT["lexical_terms<br/>210.215 thuật ngữ"]
  end
  style BG1 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

**Bảng 1. `course_chunks`: văn bản của chunk**

| `id` | `chunk_key` | `n_chars` | `content_sha1` | `content` (đầu đoạn) |
|---:|---|---:|---|---|
| 265 | `title` | 35 | `4dc55377b5…` | Excel Skills for Business: Advanced |
| 266 | `skills` | 343 | `f52b750090…` | Data Processing, Financial Analysis, Data Visualization Software, … |
| 267 | `learn` | 325 | `7edbeee138…` | Master advanced Excel formulas … |
| 268 | `prereq` | 262 | `8cd4c1d356…` | Automation, Data Security, … |
| 269 | `description` | 1.012 | `90245a4cde…` | (mô tả khóa) |
| 270 | `syllabus` | 4.724 | `8158c814cc…` | (nội dung chương trình) |

`content_sha1` là **dấu vân tay** của văn bản: sửa dù một ký tự thì sha1 cũng đổi. Nhờ đó hệ thống biết vector nào đã cũ (xem 5.9).

**Bảng 2. `course_chunk_embeddings`: vector ngữ nghĩa**

```
 chunk_id | model_id | vector                                                 | content_sha1
----------+----------+--------------------------------------------------------+-------------
      265 |        2 | [-0.02945, 0.01056, -0.03898, 0.00037, …] (1.024 số)   | 4dc55377b5…
      266 |        2 | [ … ]                                                  | f52b750090…
      …   (6 dòng cho khóa 48)
```

- `model_id = 2` là `BAAI/bge-m3` (bảng `embedding_models`). Khóa chính (`chunk_id`, `model_id`) cho phép sau này thêm vector của mô hình khác mà không xóa vector cũ.
- Mỗi vector khoảng 4,1 KB (1.024 số float32).
- `content_sha1` ghi lại văn bản **lúc mã hóa**; phải trùng `course_chunks.content_sha1`.

**Bảng 3. `course_chunk_lexical`: vector từ vựng BM25**

Dòng của chunk `title` (id 265):

```
weights = {4908:4.0179,22930:3.0412,22945:7.3425,67996:4.3241,68121:6.7598,171896:4.2514,171953:6.7598}/210215
n_terms = 7        doc_len = 7
```

Đọc chuỗi `weights` như sau: `{vị trí:trọng số, …}/tổng số ô`. Chỉ 7 ô khác 0 được ghi; 210.208 ô còn lại bằng 0 và không tốn chỗ. Muốn biết vị trí nào là thuật ngữ gì thì tra `lexical_terms`, nhưng **trừ đi 1**: chuỗi văn bản của pgvector đánh số từ 1, còn `term_id` đánh số từ 0.

| Vị trí trong chuỗi | `term_id` | Thuật ngữ | Trọng số BM25 |
|---:|---:|---|---:|
| 4.908 | 4.907 | advanced | 4,018 |
| 22.930 | 22.929 | business | 3,041 |
| 22.945 | 22.944 | business advanced | 7,343 |
| 67.996 | 67.995 | excel | 4,324 |
| 68.121 | 68.120 | excel skills | 6,760 |
| 171.896 | 171.895 | skills | 4,251 |
| 171.953 | 171.952 | skills business | 6,760 |

`n_terms` = số thuật ngữ khác nhau; `doc_len` = tổng số lần xuất hiện (độ dài dùng trong BM25). Trong Python, `pgvector.SparseVector` đã trả vị trí đếm từ 0 nên code dùng thẳng làm `term_id`.

Kích thước 6 dòng BM25 của khóa 48: lưu dạng thưa chỉ tốn vài trăm byte, trong khi lưu đủ 210.215 ô sẽ cần khoảng 841 KB mỗi dòng.

| Chunk | `n_terms` | `doc_len` | Dung lượng `sparsevec` |
|---|---:|---:|---:|
| `title` | 7 | 7 | 69 B |
| `skills` | 58 | 72 | 480 B |
| `learn` | 61 | 67 | 504 B |
| `prereq` | 48 | 57 | 400 B |
| `description` | 144 | 171 | 1.168 B |
| `syllabus` | 444 | 771 | 3.564 B |

**Tổng cộng:** khóa 48 có 6 + 6 + 6 = 18 dòng. Toàn danh mục mỗi bảng có 20.931 dòng; khóa thiếu trường nào (ví dụ không có mục tiêu học tập) thì không có chunk đó.

Chi tiết từng cột, ràng buộc, trigger, cách ghi / đọc và thống kê của các bảng này: [6.3](#63-embedding-khóa-học-course_chunks-và-course_chunk_embeddings) và [6.4](#64-lexical_terms-và-course_chunk_lexical-bm25).

### 5.6 Lưu vector hồ sơ người học

Hồ sơ người học 1068 trong `learner_profiles` chỉ chứa **mã**:

| Cột | Giá trị |
|---|---|
| `field_cip_code` | 30.7001 (Data Science, General) |
| `career_onet_code` | 15-2051.00 (Data Scientists) |
| `interests` | Data Analysis; Business Essentials; Math and Logic |

**Bước 1. Đổi mã thành đoạn mô tả** (`learner_profile_chunks`). Mã "15-2051.00" không mang nghĩa gì với mô hình ngôn ngữ, còn tên "Data Scientists" quá ngắn. Hệ thống lấy **đoạn mô tả chuẩn** của danh mục làm văn bản:

| `chunk_key` | Lấy từ | Độ dài | `content_sha1` | `content` (đầu đoạn) |
|---|---|---:|---|---|
| `career` | `onet_occupations.description` của 15-2051.00 | 436 | `1876cffc1e…` | Develop and implement a set of techniques or analytics applications to transform raw data into meaningful information … |
| `field` | `cip_programs.definition` của 30.7001 | 462 | `02df0700bd…` | A program that focuses on the analysis of large scale data sources … |
| `interests` | `learner_profiles.interests` | 50 | `f11fbab179…` | Data Analysis, Business Essentials, Math and Logic |

**Bước 2. Mã hóa bằng BGE-M3** (`learner_profile_chunk_embeddings`), khóa chính (`user_id`, `chunk_key`, `model_id`):

```
 user_id | chunk_key | model_id | vector                                       | content_sha1
---------+-----------+----------+----------------------------------------------+-------------
    1068 | career    |        2 | [-0.03185, -0.00078, -0.01320, 0.05834, …]   | 1876cffc1e…
    1068 | field     |        2 | [ … ]                                        | 02df0700bd…
    1068 | interests |        2 | [ … ]                                        | f11fbab179…
```

Cùng mô hình, cùng 1.024 số như vector khóa học, nên so thẳng được với mọi chunk khóa. Ví dụ cosine giữa `career` của người 1068 và `skills` của khóa 48 = **0,7046**:

```sql
SELECT 1 - (p.vector::vector(1024) <=> e.vector::vector(1024)) AS cosine      -- 0.7046
FROM learner_profile_chunk_embeddings p
JOIN course_chunks c ON c.course_id = 48 AND c.chunk_key = 'skills'
JOIN course_chunk_embeddings e ON e.chunk_id = c.id AND e.model_id = p.model_id
WHERE p.user_id = 1068 AND p.chunk_key = 'career';
```

**Khi nào vector hồ sơ được tạo lại** (`hybrid_service.sync_profile_chunks`, chạy khi lưu hồ sơ và trước mỗi lần gợi ý): hệ thống dựng lại văn bản, so sha1 với bản đã lưu, và chỉ gọi BGE-M3 cho chunk đã đổi.

| Người học làm gì | Chunk | Vector |
|---|---|---|
| Không sửa hồ sơ | Giữ nguyên | Giữ nguyên, không gọi BGE-M3 |
| Đổi nghề sang mã khác | `career` nhận mô tả nghề mới, sha1 đổi | Chỉ mã hóa lại `career`; `field`, `interests` giữ nguyên |
| Bỏ trống ngành | Xóa chunk `field` | Vector `field` tự bị xóa theo (`ON DELETE CASCADE`) |

Chi tiết từng cột, ràng buộc, các bước của `sync_profile_chunks` và thống kê: [6.5](#65-embedding-người-học-learner_profile_chunks-và-learner_profile_chunk_embeddings).
| Tài khoản mới chưa điền | Không có dòng | Không có dòng |

### 5.7 Lịch sử học: lưu dạng dòng, không lưu vector

Lịch sử học không phải văn bản cần hiểu nghĩa. Thông tin cần là **thứ tự** (học gì trước, gì sau) và **số đếm** (bao nhiêu người học B ngay sau A). Vì vậy mỗi lượt học chỉ là một dòng của `interactions`; học thêm một khóa chỉ là thêm một dòng, không phải mã hóa lại gì.

Các dòng của người 1068 (cả 5 dòng có `rating` = 5, `source` = `dataset`):

| `id` | `course_id` | `vector_index` | Khóa | `interaction_date` | `status` |
|---:|---:|---:|---|---|---|
| 2689 | 131 | 130 | Data Science Math Skills | 2020-07-18 | `completed` |
| 2690 | 46 | 45 | Excel Skills for Business: Intermediate I | 2020-09-27 | `completed` |
| 48974 | 47 | 46 | Excel Skills for Business: Intermediate II | 2020-10-08 | `completed` |
| 109599 | 396 | 494 | The Science of Success | 2020-10-11 | `completed` |
| 63211 | 16 | 15 | Foundations: Data, Data, Everywhere | 2024-06-08 | `not_learned` (bỏ qua) |

Mỗi lần gợi ý, engine dựng **hai cấu trúc** từ các dòng này, chỉ trong bộ nhớ:

**(a) Trọng số gần đây *w* của người này.** Sắp các khóa `completed` theo ngày; khóa gần nhất nặng nhất, mỗi khóa lùi về trước nhẹ đi một nửa:

| Thứ tự từ gần nhất (k) | Khóa | w = 0,5^k |
|---:|---|---:|
| 0 | The Science of Success | 1 |
| 1 | Excel Intermediate II | 0,5 |
| 2 | Excel Intermediate I | 0,25 |
| 3 | Data Science Math Skills | 0,125 |

*w* dùng để gộp 36 ô lịch sử: mỗi khóa đã học góp phần theo trọng số của nó (ví dụ ở 5.8).

**(b) Ma trận Markov *M* của toàn hệ thống.** Với mọi người học, hai khóa `completed` **liền nhau** trong lịch sử tạo một **lượt chuyển** A → B. M[A, B] = số lượt chuyển từ A sang B. Người 1068 góp 3 lượt: Data Science Math Skills → Intermediate I → Intermediate II → The Science of Success.

| Số liệu (21/12/2026) | Giá trị |
|---|---:|
| Dòng `completed` dùng để đếm | 359.640 |
| Kích thước M | 4.114 × 4.114 |
| Ô khác 0 | 125.444 |
| Tổng lượt chuyển | 281.127 |

Ví dụ hàng "Excel Intermediate II": có 932 lượt học tiếp sau khóa này, trong đó **424 lượt** học tiếp khóa 48. Vậy xác suất học khóa 48 ngay sau Intermediate II là P = 424 / 932 = **45,5%**.

*M* không được lưu: engine đếm lại từ `interactions` khi khởi động và mỗi khi bảng này thay đổi (số dòng, `updated_at` lớn nhất hoặc `id` lớn nhất khác lúc đếm trước).

### 5.8 Ví dụ trọn vẹn: từ DB đến điểm 23,89 của khóa 48

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG2[" "]
    direction TB
    S1["Bước 1. Nạp vào RAM, một lần<br/>vector BGE-M3 và BM25<br/>của mọi chunk khóa"]
    S2["Bước 2. Mỗi request<br/>đọc vector hồ sơ, dựng w và M từ interactions"]
    S3["Bước 3. Tính 54 ô × 2 họ<br/>cho mọi khóa chưa học"]
    S4["Bước 4. XGBoost<br/>54 ô → 1 điểm BM25, 1 điểm BGE-M3"]
    S5["Bước 5. Markov<br/>từ w và M"]
    S6["Bước 6. Chuẩn hóa z<br/>trên 4.110 khóa chưa học"]
    S7["Bước 7. Công thức λ<br/>→ điểm cuối, xếp hạng"]
    S1 --> S2 --> S3 --> S4 --> S6
    S2 --> S5 --> S6
    S6 --> S7
  end
  style BG2 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

**Bước 1. Nạp vào bộ nhớ** (`hybrid_service.load_bundle`, một lần khi khởi động hoặc khi đổi phiên bản). Vector của mọi chunk được xếp thành ma trận, mỗi khóa ở hàng `vector_index` của nó (khóa 48 ở hàng 47):

| Cấu trúc | Kích thước | Lấy từ |
|---|---|---|
| `E[title]` … `E[syllabus]` | 6 ma trận 4.114 × 1.024 | `course_chunk_embeddings` |
| `D[title]` … `D[syllabus]` | 6 ma trận thưa 4.114 × 210.215 (trọng số) | `course_chunk_lexical` |
| `Q[title]` … `Q[syllabus]` | Như `D`, mọi giá trị khác 0 đổi thành 1 (nhị phân) | Tính từ `D` |
| `HAS[k]` | Khóa có chunk k hay không | `course_chunks` |

**Bước 2. Đọc dữ liệu của người học:** 3 vector hồ sơ (5.6), trọng số *w* và ma trận *M* (5.7).

**Bước 3. Tính các ô.** Hai ô tiêu biểu của khóa 48:

*Ô lịch sử `title → title`:* so tên từng khóa đã học với tên khóa 48, rồi cộng theo trọng số *w*:

| Khóa đã học | w | BM25 | w × BM25 | Cosine | w × Cosine |
|---|---:|---:|---:|---:|---:|
| The Science of Success | 1 | 0 | 0 | 0,394 | 0,394 |
| Excel Intermediate II | 0,5 | 25,136 | 12,568 | 0,879 | 0,440 |
| Excel Intermediate I | 0,25 | 25,136 | 6,284 | 0,879 | 0,220 |
| Data Science Math Skills | 0,125 | 4,251 | 0,531 | 0,607 | 0,076 |
| **Giá trị ô** | | | **19,384** | | **1,129** |

*Ô hồ sơ `career → skills`:* so mô tả nghề Data Scientists với kỹ năng của khóa 48:

| Họ | Cách tính | Giá trị ô |
|---|---|---:|
| BM25 | Mô tả nghề (nhị phân, 75 thuật ngữ) × trọng số `skills` của khóa 48; chung analytics 3,234 + data 1,925 + processing 2,469 + software 2,093 + visualization 2,409 + visualization software 3,027 | 15,159 |
| BGE-M3 | Cosine của hai vector | 0,7046 |

Mỗi ô sau đó được chuẩn hóa z trên các khóa chưa học để XGBoost so được các ô có thang đo khác nhau:

| Ô | Giá trị khóa 48 | Trung bình các khóa | Độ lệch chuẩn | z của khóa 48 |
|---|---:|---:|---:|---:|
| BM25 `title → title` | 19,384 | 0,420 | 1,254 | 10,0 (chặn ở 10) |
| BGE-M3 `title → title` | 1,129 | 0,792 | 0,090 | 3,76 |
| BM25 `career → skills` | 15,159 | 4,284 | 5,928 | 1,83 |
| BGE-M3 `career → skills` | 0,705 | 0,592 | 0,064 | 1,76 |

**Bước 4–6. Ba thành phần và chuẩn hóa z.** XGBoost của mỗi họ đọc 54 ô và cho một điểm; Markov tính từ *w* và *M*. Ba điểm có thang đo khác nhau, nên mỗi điểm được chuẩn hóa z trên 4.110 khóa người này chưa học: z = (điểm − trung bình) / độ lệch chuẩn.

| Thành phần | Điểm thô khóa 48 | Trung bình | Độ lệch chuẩn | z khóa 48 | Hạng theo thành phần |
|---|---:|---:|---:|---:|---:|
| Markov: 0,5 × 424/932 + 0,25 × 133/1.366 | 0,2518 | 0,0004 | 0,0044 | **56,97** | 1 |
| BM25 (XGBoost) | 1,0452 | −3,3624 | 0,9995 | **4,41** | 3 |
| BGE-M3 (XGBoost) | −0,6215 | −3,4521 | 1,1800 | **2,40** | 24 |

z của Markov rất lớn vì gần như mọi khóa khác có điểm Markov ≈ 0, trong khi khóa 48 là khóa được nhiều người học tiếp nhất sau Excel Intermediate II.

**Bước 7. Công thức λ.**

```
n_u = 1·217 + 0,5·932 + 0,25·1.366 + 0,125·530 = 1.090,75      (lượt học tiếp từ các khóa đã học, có trọng số w)
λ   = 0,4 · 1.090,75 / (1.090,75 + 50)        = 0,3825

điểm = λ · z_Markov + (1 − λ) · [0,5 · z_BGE-M3 + 0,5 · z_BM25]
     = 0,3825 · 56,97 + 0,6175 · [0,5 · 2,40 + 0,5 · 4,41]
     = 21,79 + 2,10
     = 23,89                                                   → #1
```

Khóa 48 đứng #1 nhờ tín hiệu Markov rất mạnh, đồng thời nội dung cũng khớp (hạng 3 về BM25, hạng 24 về BGE-M3 trong 4.110 khóa).

### 5.9 Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Vì sao lịch sử học không lưu vector? | Thông tin cần là thứ tự và số đếm, không phải nghĩa văn bản. Ma trận Markov được đếm lại từ `interactions` mỗi khi bảng này đổi, nên luôn khớp dữ liệu hiện tại; lưu sẵn thì phải cập nhật lại mỗi khi có lượt học mới |
| Vì sao khóa học lưu BM25 còn hồ sơ thì không? | Trọng số BM25 của khóa cần thống kê trên **toàn danh mục** (thuật ngữ hiếm hay phổ biến, độ dài trung bình), nên tính một lần khi xuất bản rồi lưu. Phía hồ sơ chỉ cần vector nhị phân "có / không có thuật ngữ", tách từ trong tích tắc lúc gợi ý |
| Vì sao vector BGE-M3 gắn với **mô hình**, còn BM25 gắn với **phiên bản**? | Vector BGE-M3 chỉ phụ thuộc văn bản và mô hình mã hóa. Trọng số BM25 phụ thuộc từ điển và thống kê của từng lần xuất bản, nên mỗi phiên bản có bộ riêng |
| Sửa mô tả một khóa học thì sao? | `content_sha1` của chunk đổi, không còn khớp với vector. Engine từ chối nạp và báo vector đã cũ, cho tới khi chạy lại bước xuất bản để mã hóa lại |
| Vì sao không dùng chỉ mục tìm gần đúng (HNSW)? | Engine nạp toàn bộ vector vào RAM và tính chính xác bằng NumPy; PostgreSQL không chạy truy vấn láng giềng gần nào cho gợi ý (mục 4) |
| Vector chiếm bao nhiêu dung lượng? | Vector BGE-M3: 113 MB cho khóa học, 98 MB cho hồ sơ. Vector BM25: 18 MB. Chi tiết ở mục 2.4 |

## 6. Lưu trữ mô hình lai: chi tiết từng bảng

Mô hình lai chia khóa học và hồ sơ thành **chunk** (mỗi trường một đoạn văn bản) thay vì một vector cho cả khóa. Lý do: mỗi chunk đủ ngắn để BGE-M3 đọc hết, và XGBoost học được trường nào của hồ sơ / khóa đã học nên so với trường nào của khóa ứng viên (54 ô). Thuật toán: [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md).

Sơ đồ dưới chỉ vẽ quan hệ; bản đủ cột là Hình 1.5 ở [mục 1.5](#15-mô-hình-lai), đặc tả cột ở cuối mục 2.4.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  courses ||--o{ course_chunks : "6 chunk / khóa"
  course_chunks ||--o{ course_chunk_embeddings : "vector dense / mô hình"
  embedding_models ||--o{ course_chunk_embeddings : ""
  course_chunks ||--o{ course_chunk_lexical : "sparsevec BM25 / phiên bản"
  rec_model_versions ||--o{ course_chunk_lexical : ""
  rec_model_versions ||--o{ lexical_terms : "từ điển"
  rec_model_versions ||--o{ fusion_weights : "54 ô"
  embedding_models ||--o{ rec_model_versions : ""
  users ||--o{ learner_profile_chunks : "3 chunk / người"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector / mô hình"
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
```

### 6.1 `embedding_models`

| Cột | Giá trị |
|---|---|
| `name` | `BAAI/bge-m3` |
| `dim` | 1024. Trigger bắt mọi vector của mô hình này đúng số chiều |
| `text_prefix` | Rỗng (BGE-M3 không dùng tiền tố) |
| `max_tokens` | 2048 |
| `normalized` | true: vector chuẩn hóa L2, nên cosine = tích vô hướng = `1 − (a <=> b)` |

Cột vector của các bảng chunk không cố định số chiều, để nhiều mô hình mã hóa có thể cùng tồn tại.

### 6.2 `rec_model_versions`

Mỗi lần `extend_hybrid_catalog` (hoặc `publish_cf_kaggle`) chạy tạo một dòng `hybrid-lambda-<thời điểm>`.

| Nhóm cột | Nội dung |
|---|---|
| Định danh | `version`, `method` (`Công thức λ (mục 3b)`), `embedding_model_id`, `created_at` |
| BM25 | `bm25_k1` = 0,9, `bm25_b` = 0,75 (chọn trên val), `vocab_size` = 17.041 (nhánh `main` 210.215), `tokenizer` (JSONB) |
| `config` (JSONB) | `formula` (μ = 50, β = 0,5, λmax = 1 ở nhánh `catalog-278` / 0,4 ở nhánh `main`, công thức dạng chữ), `content` (XGBoost, danh sách 54 ô), `pair_fill` (giá trị thay cho ô thiếu chunk), `course_chunks`, `profile_chunks`, `markov`, `catalog` (số khóa phục vụ, 278 khóa huấn luyện), `components`, nguồn dữ liệu / notebook, `cf` (thông tin NCF tham chiếu; `null` ở nhánh `catalog-278`) |
| `metrics` (JSONB) | Kết quả val / test của mọi phương pháp, theo nhóm người học, so cặp với khoảng tin cậy 95% bootstrap, giao thức đánh giá |
| Artifact | `artifact_dir` (`hybrid\<version>`), `artifact_sha256`. Engine kiểm sha256 của `xgb_lexical.json`, `xgb_semantic.json` trước khi nạp |
| `is_active` | Chỉ mục duy nhất có điều kiện: tại một thời điểm chỉ một phiên bản phục vụ. Đổi phiên bản là một UPDATE trong cùng giao dịch ghi dữ liệu |

### 6.3 Embedding khóa học: `course_chunks` và `course_chunk_embeddings`

Hai bảng này lưu **văn bản** và **vector ngữ nghĩa BGE-M3** của mọi chunk khóa học. Vector từ vựng BM25 của cùng các chunk nằm ở `course_chunk_lexical` (6.4).

- Mỗi khóa có tối đa 6 dòng `course_chunks`, mỗi dòng là một loại chunk.
- Mỗi dòng `course_chunks` có một vector trong `course_chunk_embeddings` cho **mỗi mô hình mã hóa** (hiện chỉ có `BAAI/bge-m3`, `model_id = 2`).

Số đo ngày 22/12/2026. TOAST là vùng PostgreSQL lưu riêng các giá trị lớn (xem "Cách PostgreSQL lưu cột `vector`" ở 6.3.2):

| Bảng | Dòng | Dữ liệu chính | TOAST | Chỉ mục | Tổng |
|---|---:|---:|---:|---:|---:|
| `course_chunks` | 20.931 | 12,0 MB | 3,9 MB | 1,3 MB | 17,2 MB |
| `course_chunk_embeddings` | 20.931 | 2,2 MB | 109,0 MB | 0,6 MB | 113,2 MB |

#### 6.3.1 `course_chunks`: văn bản của từng chunk

| Cột | Kiểu | Null | Ý nghĩa | Ví dụ (khóa 48, chunk tên) |
|---|---|:---:|---|---|
| `id` | `integer`, tự tăng | không | Khóa chính, được `course_chunk_embeddings` và `course_chunk_lexical` tham chiếu | 265 |
| `course_id` | `integer` | không | Khóa ngoại → `courses.id`, `ON DELETE CASCADE` | 48 |
| `chunk_key` | `varchar(12)` | không | Loại chunk: `title`, `skills`, `learn`, `prereq`, `description`, `syllabus` | `title` |
| `content` | `text` | không | Chỉ **giá trị** của trường, không ghép tên trường. Danh sách `a; b` được đổi thành `a, b` (`skills`, `prereq`) | Excel Skills for Business: Advanced |
| `n_chars` | `integer` | không | Số ký tự của `content` | 35 |
| `content_sha1` | `varchar(40)` | không | Mã sha1 (hex) của `content` dạng UTF-8: "dấu vân tay" của văn bản | `4dc55377b5…` |

| Ràng buộc / chỉ mục | Định nghĩa | Tác dụng |
|---|---|---|
| `course_chunks_pkey` | `PRIMARY KEY (id)` | |
| `uq_course_chunk` | `UNIQUE (course_id, chunk_key)` | Mỗi khóa có tối đa **một** chunk mỗi loại. Chỉ mục này cũng phục vụ tra theo khóa |
| `ck_course_chunk_key` | `CHECK (chunk_key IN (6 giá trị))` | Không ghi được loại chunk lạ |
| `ck_course_chunk_nonempty` | `CHECK (length(content) > 0)` | Chunk rỗng **không được lưu**: khóa thiếu trường nào thì không có dòng đó |
| `course_chunks_course_id_fkey` | `FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE` | Xóa khóa thì xóa chunk, và xóa tiếp vector theo dây chuyền |
| `ix_course_chunks_key` | B-tree trên `chunk_key` | Lọc theo loại chunk |

**Thống kê theo loại chunk** (độ dài tính theo ký tự):

| `chunk_key` | Trường nguồn | Số khóa có | Ngắn nhất | Trung vị | Trung bình | Dài nhất |
|---|---|---:|---:|---:|---:|---:|
| `title` | Tên khóa | 4.114 | 4 | 39 | 40 | 125 |
| `skills` | Kỹ năng đạt được | 4.100 | 4 | 256 | 255 | 522 |
| `learn` | Mục tiêu học tập | 2.283 | 24 | 268 | 292 | 3.061 |
| `prereq` | Yêu cầu đầu vào | 2.207 | 3 | 101 | 155 | 494 |
| `description` | Mô tả | 4.114 | 50 | 1.082 | 1.188 | 9.636 |
| `syllabus` | Nội dung chương trình | 4.113 | 8 | 2.577 | 2.976 | 36.888 |

| Số chunk của một khóa | 6 | 5 | 4 | 3 | 2 | Tổng |
|---|---:|---:|---:|---:|---:|---:|
| Số khóa | 1.446 | 1.588 | 1.076 | 3 | 1 | 4.114 khóa = 20.931 chunk |

Hai trường hay thiếu nhất là `learn` và `prereq` (chỉ khoảng 55% khóa có). Khi thiếu chunk, ô tương ứng nhận giá trị trung bình (`pair_fill`, `trung_tinh`), nên khóa không bị phạt vì thiếu dữ liệu. Khi mã hóa, BGE-M3 cắt ở 2.048 token, nên phần cuối của các giáo trình rất dài không vào vector ngữ nghĩa. BM25 (6.4) vẫn dùng toàn văn.

#### 6.3.2 `course_chunk_embeddings`: vector BGE-M3 của chunk

| Cột | Kiểu | Null | Ý nghĩa | Ví dụ (chunk 265) |
|---|---|:---:|---|---|
| `chunk_id` | `integer` | không | Khóa chính (1/2). Khóa ngoại → `course_chunks.id`, `ON DELETE CASCADE` | 265 |
| `model_id` | `smallint` | không | Khóa chính (2/2). Khóa ngoại → `embedding_models.id`, không cascade: không xóa được mô hình khi còn vector của nó | 2 (`BAAI/bge-m3`) |
| `vector` | `vector`, không cố định số chiều | không | 1.024 số `float32`, đã chuẩn hóa L2 (độ dài = 1) | `[-0.02945, 0.01056, -0.03898, 0.00037, …]` |
| `content_sha1` | `varchar(40)` | không | sha1 của văn bản **tại thời điểm mã hóa** | `4dc55377b5…` |
| `created_at` | `timestamp` (UTC) | không | Thời điểm ghi vector | 2026-12-20 14:34:52 |

| Ràng buộc / chỉ mục | Định nghĩa | Tác dụng |
|---|---|---|
| `course_chunk_embeddings_pkey` | `PRIMARY KEY (chunk_id, model_id)` | Mỗi chunk có tối đa một vector **mỗi mô hình**. Thêm mô hình mã hóa khác thì thêm dòng mới, không đụng vector cũ |
| Khóa ngoại `chunk_id`, `model_id` | Như bảng cột | Không có vector "mồ côi" (vector không còn văn bản) |
| `trg_cce_dim` | Trigger `BEFORE INSERT OR UPDATE`, gọi `check_embedding_dim()` | Vector phải đúng số chiều của mô hình (`embedding_models.dim` = 1.024). Sai thì giao dịch bị hủy |
| `ix_cce_model` | B-tree trên `model_id` | Lấy mọi vector của một mô hình |
| Không có chỉ mục HNSW / IVFFlat | | Engine tính chính xác trong RAM (mục 4) |

Hàm của trigger (`app/db/ddl_extras.py`):

```sql
CREATE FUNCTION check_embedding_dim() RETURNS trigger AS $$
DECLARE d integer;
BEGIN
    SELECT dim INTO d FROM embedding_models WHERE id = NEW.model_id;
    IF d IS NULL THEN RAISE EXCEPTION 'embedding model % không tồn tại', NEW.model_id; END IF;
    IF vector_dims(NEW.vector) <> d THEN
        RAISE EXCEPTION 'vector % chiều, mô hình % yêu cầu % chiều', vector_dims(NEW.vector), NEW.model_id, d;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
```

**Vì sao cột `vector` không khai báo `vector(1024)`?** Một bảng có thể chứa vector của nhiều mô hình với số chiều khác nhau (trước đây có e5-base-v2, 768 chiều). Kiểu cố định sẽ chặn điều đó. Trigger thay cho kiểm tra kiểu: số chiều vẫn được bảo đảm, nhưng theo **từng mô hình**. Cái giá là nếu muốn tạo chỉ mục HNSW thì phải dùng biểu thức `(vector::vector(1024))`.

**Cách PostgreSQL lưu cột `vector`.** Kiểu `vector` của pgvector có chế độ lưu `EXTERNAL`. Mỗi vector khoảng 4,1 KB (1.024 × 4 byte cộng vài byte đầu), lớn hơn ngưỡng khoảng 2 KB của một dòng, nên PostgreSQL chuyển nó sang **bảng TOAST** và để lại một con trỏ nhỏ trong bảng chính, không nén. Vì vậy:

- Bảng chính chỉ 2,2 MB; 109 MB nằm ở TOAST.
- Truy vấn chỉ đọc `chunk_id`, `content_sha1` (ví dụ kiểm tra vector cũ) không phải đọc vector.
- Không nén là hợp lý: số thực gần như ngẫu nhiên, nén không được bao nhiêu mà tốn CPU.

**Ai ghi bảng này.** Chỉ script xuất bản `extend_hybrid_catalog`:

1. Với mỗi chunk, tìm vector trong bộ đệm `artifacts/cache/bge_m3_chunks.npz` theo sha1 văn bản.
2. Chunk chưa có trong bộ đệm thì mã hóa bằng BGE-M3 (cắt 2.048 token, chuẩn hóa L2).
3. Ghi `course_chunks`, `course_chunk_embeddings`, `course_chunk_lexical`, `lexical_terms`, `fusion_weights` và bật `rec_model_versions.is_active` trong **một giao dịch**. Engine không bao giờ thấy trạng thái ghi dở. Cả 20.931 vector hiện có cùng `created_at` = 2026-12-20 14:34:52 UTC, tức được ghi trong một giao dịch của phiên bản `hybrid-lambda-20261220-213451`.

Web không ghi vào bảng này.

**Ai đọc bảng này.** `hybrid_service.load_bundle`, chạy một lần khi backend khởi động và khi đổi phiên bản mô hình:

1. Một truy vấn `course_chunks LEFT JOIN course_chunk_embeddings` (lọc `model_id` của phiên bản đang hoạt động).
2. Mỗi vector được chép vào hàng `vector_index` của ma trận `E[chunk_key]`. Có 6 ma trận 4.114 × 1.024 `float32`, tổng 96,4 MB trong RAM. Khóa thiếu chunk có hàng 0 và cờ `HAS[chunk_key] = false`.
3. Chunk **chưa có vector** hoặc có `content_sha1` của vector **khác** `content_sha1` của văn bản thì bị đếm là "cũ". Có dù một chunk cũ, engine **từ chối nạp** (`HybridUnavailable`) và báo phải chạy lại bước xuất bản. Hệ thống không bao giờ gợi ý bằng vector không khớp văn bản.

Sau bước nạp, mọi phép so (cosine của 54 ô) là phép nhân ma trận NumPy trong RAM; không có truy vấn vector nào tới PostgreSQL trong lúc gợi ý.

**Vòng đời:**

| Sự kiện | `course_chunks` | `course_chunk_embeddings` |
|---|---|---|
| Thêm khóa | Thêm ≤ 6 dòng | Thêm 1 vector / chunk (mã hóa khoảng 5–6 s / khóa trên CPU), qua `extend_hybrid_catalog` |
| Sửa nội dung một trường | `content`, `content_sha1` đổi | Vector cũ bị phát hiện (sha1 lệch). Lần nạp engine sau báo lỗi cho tới khi xuất bản lại |
| Xóa khóa | `CASCADE` xóa các chunk | `CASCADE` xóa các vector. Lưu ý: khóa đã có lượt học thì không xóa được (`interactions.course_id` không cascade) |
| Thêm mô hình mã hóa mới | Không đổi | Thêm dòng với `model_id` mới; vector BGE-M3 giữ nguyên |

**Kiểm tra toàn vẹn hiện tại (22/12/2026):** 20.931/20.931 vector có 1.024 chiều; độ dài nằm trong [0,9999998; 1,0000002]; 0 chunk thiếu vector; 0 vector cũ; sha1 tính lại từ `content` trùng 20.931/20.931.

```sql
-- 6 vector của khóa 48: số chiều, độ dài, còn khớp văn bản không
SELECT c.chunk_key, c.n_chars, vector_dims(e.vector) AS dim,
       round(vector_norm(e.vector)::numeric, 6) AS norm, e.content_sha1 = c.content_sha1 AS fresh
FROM course_chunks c
JOIN course_chunk_embeddings e ON e.chunk_id = c.id AND e.model_id = 2
WHERE c.course_id = 48 ORDER BY c.id;
```

```
 chunk_key   | n_chars | dim  |   norm   | fresh
-------------+---------+------+----------+-------
 title       |      35 | 1024 | 1.000000 | t
 skills      |     343 | 1024 | 1.000000 | t
 learn       |     325 | 1024 | 1.000000 | t
 prereq      |     262 | 1024 | 1.000000 | t
 description |    1012 | 1024 | 1.000000 | t
 syllabus    |    4724 | 1024 | 1.000000 | t
```

```sql
-- Toàn danh mục: chunk thiếu vector và vector đã cũ (đúng phép kiểm của load_bundle) → 0 | 0
SELECT count(*) FILTER (WHERE e.chunk_id IS NULL)            AS thieu,
       count(*) FILTER (WHERE e.content_sha1 <> c.content_sha1) AS cu
FROM course_chunks c
LEFT JOIN course_chunk_embeddings e ON e.chunk_id = c.id AND e.model_id = 2;
```

### 6.4 `lexical_terms` và `course_chunk_lexical` (BM25)

- **Từ điển** (`lexical_terms`): `CountVectorizer(stop_words='english', min_df=2, max_df=0.5, ngram_range=(1,2))`, fit trên mọi chunk khóa và văn bản hồ sơ. Mỗi phiên bản có từ điển riêng.
- **Trọng số** (`course_chunk_lexical.weights`, kiểu `sparsevec(vocab_size)`): giá trị ở chiều t là

  `idf(t) · tf · (k1 + 1) / (tf + k1 · (1 − b + b · dl / avgdl))`

  với idf và độ dài trung bình tính **riêng cho từng loại chunk**.
- **Định dạng văn bản** của sparsevec (`{chỉ số:giá trị,…}/210215`) đếm chỉ số từ 1, nên `term_id` = chỉ số − 1. Ví dụ giải mã: mục 5.5.
- **Điểm một ô** (chunk a của truy vấn → chunk b của khóa i) = tích vô hướng giữa vector **nhị phân** của chunk a và `weights` của chunk b. Trong SQL là toán tử `<#>` (trả về giá trị âm của tích vô hướng).

**Các cột của `course_chunk_lexical`** (20.931 dòng; 10,6 MB dữ liệu chính + 6,2 MB TOAST + 0,6 MB chỉ mục = 17,6 MB):

| Cột | Kiểu | Ý nghĩa | Ví dụ (chunk 265 – tên khóa 48) |
|---|---|---|---|
| `chunk_id` | `integer` | Khóa chính (1/2), khóa ngoại → `course_chunks.id`, `ON DELETE CASCADE` | 265 |
| `model_version_id` | `integer` | Khóa chính (2/2), khóa ngoại → `rec_model_versions.id`, `ON DELETE CASCADE`: xóa phiên bản thì xóa luôn trọng số BM25 của nó | 16 |
| `weights` | `sparsevec` (210.215 chiều) | Chỉ các cặp (vị trí, trọng số BM25) khác 0 | `{4908:4.0179, …}/210215` |
| `n_terms` | `integer` | Số thuật ngữ khác nhau (= số phần tử khác 0) | 7 |
| `doc_len` | `double precision` | Tổng số lần xuất hiện của các thuật ngữ: độ dài `dl` trong công thức BM25 | 7 |

Trigger `trg_ccl_dim` (hàm `check_lexical_dim()`) bắt `weights` phải đúng kích thước từ điển của phiên bản (`rec_model_versions.vocab_size`). Engine đọc bảng này cùng lúc với vector BGE-M3 trong `load_bundle` và dựng 6 ma trận thưa CSR 4.114 × 210.215 (14,4 MB trong RAM).

| `chunk_key` | `n_terms` trung bình | `n_terms` lớn nhất | `doc_len` trung bình | Dung lượng `weights` trung bình |
|---|---:|---:|---:|---:|
| `title` | 7 | 18 | 6,8 | 67 B |
| `skills` | 42 | 86 | 49,9 | 354 B |
| `learn` | 42 | 293 | 47,3 | 349 B |
| `prereq` | 27 | 83 | 31,1 | 227 B |
| `description` | 136 | 1.031 | 169,5 | 1.105 B |
| `syllabus` | 234 | 1.416 | 402,2 | 1.888 B |

So với vector BGE-M3 (luôn khoảng 4,1 KB), vector BM25 nhỏ hơn nhiều vì chỉ lưu phần khác 0. Chunk dài như `syllabus` vẫn chỉ dùng khoảng 1/1.000 trong 210.215 chiều.

### 6.5 Embedding người học: `learner_profile_chunks` và `learner_profile_chunk_embeddings`

Hai bảng này lưu **văn bản** và **vector BGE-M3** của tối đa 3 loại chunk hồ sơ mỗi người (ngành, mục tiêu nghề, sở thích). Người chọn nhiều ngành / nghề có thêm chunk `field_2…field_5`, `career_2…career_5`, tức tối đa 11 chunk. Khác với khóa học, chúng được **web ghi trực tiếp** mỗi khi người học lưu hồ sơ. Hồ sơ không có vector BM25 lưu sẵn: văn bản được tách từ ngay lúc gợi ý (5.9).

Lịch sử học không có vector (5.7).

| Bảng | Dòng | Dữ liệu chính | TOAST | Chỉ mục | Tổng |
|---|---:|---:|---:|---:|---:|
| `learner_profile_chunks` | 17.951 | 4,4 MB | 0 | 0,6 MB | 5,0 MB |
| `learner_profile_chunk_embeddings` | 17.951 | 2,0 MB | 95,3 MB | 0,7 MB | 99,3 MB |

#### 6.5.1 `learner_profile_chunks`: văn bản của từng chunk hồ sơ

| Cột | Kiểu | Null | Ý nghĩa | Ví dụ (người 1068) |
|---|---|:---:|---|---|
| `user_id` | `integer` | không | Khóa chính (1/2). Khóa ngoại → `users.id`, `ON DELETE CASCADE` | 1068 |
| `chunk_key` | `varchar(12)` | không | Khóa chính (2/2): `field`, `career`, `interests`; ngành / nghề thứ k là `field_k` / `career_k` (k = 2…5) | `career` |
| `content` | `text` | không | Văn bản đưa vào mô hình, **không phải** chữ người học gõ (xem bảng dưới) | Develop and implement a set of techniques or analytics applications… |
| `content_sha1` | `varchar(40)` | không | sha1 của `content` | `1876cffc1e…` |
| `source` | `varchar(60)` | không | Văn bản lấy từ đâu, để truy vết | `onet_occupations.description` |
| `updated_at` | `timestamp` (UTC) | không | Lần cuối văn bản đổi. Chỉ ghi lại khi sha1 đổi | 2026-12-13 05:44:39 |

Văn bản của từng loại chunk (`hybrid_service._chunks_of`, biến thể "mô tả thay tên" của notebook):

| `chunk_key` | `content` lấy từ | `source` | Khi không có |
|---|---|---|---|
| `field` | Định nghĩa CIP 2020 của `learner_profiles.field_cip_code` | `cip_programs.definition` (không có định nghĩa thì `cip_programs.title`) | Chưa chọn ngành, hoặc ngành chưa có mã → không có dòng |
| `career` | Mô tả nghề O\*NET của `learner_profiles.career_onet_code` | `onet_occupations.description` (không có mô tả thì `.title`) | Chưa chọn nghề → không có dòng |
| `interests` | `learner_profiles.interests`, `a; b` → `a, b` | `learner_profiles.interests` | Chưa có sở thích → không có dòng |
| `field_k`, `career_k` (k = 2…5) | Định nghĩa CIP / mô tả nghề O\*NET của lựa chọn thứ k trong `learner_profile_extras` | như `field` / `career` | Không chọn thêm ngành / nghề → không có dòng |

Mô hình (XGBoost 54 ô) học với một ngành và một nghề mỗi người. Khi có nhiều lựa chọn, mỗi ô hồ sơ của ngành (hoặc nghề) lấy **giá trị lớn nhất theo từng khóa** trên các lựa chọn, rồi mới điền trung tính và chuẩn hóa z như cũ. Chỉ một lựa chọn thì phép tính giữ nguyên ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §6).

| Ràng buộc | Định nghĩa | Tác dụng |
|---|---|---|
| `learner_profile_chunks_pkey` | `PRIMARY KEY (user_id, chunk_key)` | Mỗi người tối đa một chunk mỗi loại. Khóa tự nhiên, không cần cột `id` |
| `ck_profile_chunk_key` | `CHECK (chunk_key IN ('field','career','interests','field_2',…,'field_5','career_2',…,'career_5'))` | |
| `ck_profile_chunk_nonempty` | `CHECK (length(content) > 0)` | Trường bỏ trống thì **xóa** dòng, không lưu chuỗi rỗng |
| `learner_profile_chunks_user_id_fkey` | `FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE` | Xóa tài khoản thì xóa chunk, rồi xóa tiếp vector |

**Thống kê:**

| `chunk_key` | `source` | Dòng | Văn bản khác nhau | Độ dài ký tự (ngắn nhất / TB / dài nhất) |
|---|---|---:|---:|---|
| `field` | `cip_programs.definition` | 2.294 | 39 | 161 / 399 / 701 |
| `career` | `onet_occupations.description` | 2.213 | 41 | 69 / 329 / 689 |
| `interests` | `learner_profiles.interests` | 13.444 | 1.967 | 3 / 42 / 92 |

**Ai có chunk hồ sơ.** 14.216 người có ít nhất 1 chunk: 14.215 người của bộ dữ liệu và 1 tài khoản web. Trong đó 11.418 người có 1 chunk, 1.861 người có 2 chunk, 937 người có đủ 3 chunk. 64.298 hồ sơ còn lại không có chunk nào, gồm:

- 57.968 người học bổ sung từ `data_cf_4114`: dữ liệu gốc không có hồ sơ;
- 6.329 người của tập đánh giá không khai báo hồ sơ;
- 1 tài khoản web chưa điền.

Với những người này, 18 ô hồ sơ bằng 0 và gợi ý chỉ dựa vào lịch sử.

#### 6.5.2 `learner_profile_chunk_embeddings`: vector BGE-M3 của chunk hồ sơ

| Cột | Kiểu | Null | Ý nghĩa | Ví dụ |
|---|---|:---:|---|---|
| `user_id` | `integer` | không | Khóa chính (1/3) | 1068 |
| `chunk_key` | `varchar(12)` | không | Khóa chính (2/3). Cùng `user_id` tạo **khóa ngoại tổng hợp** → `learner_profile_chunks(user_id, chunk_key)`, `ON DELETE CASCADE` | `career` |
| `model_id` | `smallint` | không | Khóa chính (3/3). Khóa ngoại → `embedding_models.id` | 2 |
| `vector` | `vector`, không cố định số chiều | không | 1.024 số `float32`, chuẩn hóa L2. **Cùng mô hình, cùng không gian** với vector khóa học, nên so trực tiếp được | `[-0.03185, -0.00078, -0.01320, 0.05834, …]` |
| `content_sha1` | `varchar(40)` | không | sha1 của văn bản lúc mã hóa | `1876cffc1e…` |
| `created_at` | `timestamp` (UTC) | không | Thời điểm mã hóa. Giao diện hiện cột này là "vector cập nhật lúc" | 2026-12-13 05:44:39 |

| Ràng buộc / chỉ mục | Định nghĩa | Tác dụng |
|---|---|---|
| `learner_profile_chunk_embeddings_pkey` | `PRIMARY KEY (user_id, chunk_key, model_id)` | Một vector / chunk / mô hình. Đọc 3 vector của một người bằng chỉ mục này |
| Khóa ngoại tổng hợp `(user_id, chunk_key)` | → `learner_profile_chunks`, `ON DELETE CASCADE` | Không thể có vector khi không có văn bản. Bảng này **không** trỏ thẳng tới `users`: xóa tài khoản đi theo dây chuyền `users` → `learner_profile_chunks` → `learner_profile_chunk_embeddings` |
| `trg_lpce_dim` | Trigger gọi cùng hàm `check_embedding_dim()` như 6.3.2 | Đúng 1.024 chiều |
| `ix_lpce_model` | B-tree trên `model_id` | |

**Ai ghi bảng này** (hàm `hybrid_service.sync_profile_chunks`):

| Lúc nào | Gọi từ |
|---|---|
| Người học lưu hồ sơ (`PUT /api/me/profile`) | `profile_service.update`, ngay sau khi lưu mã CIP / O\*NET / sở thích |
| Trước mỗi lần gợi ý | `hybrid_service.build_context`; thường không làm gì vì sha1 không đổi |
| Nạp hàng loạt người học của bộ dữ liệu | `scripts.backfill_profile_chunks` (dùng bộ đệm sha1) |

Các bước của `sync_profile_chunks(user_id)`:

1. Dựng 3 văn bản bằng một truy vấn `learner_profiles` JOIN `cip_programs`, `onet_occupations`.
2. Chunk có trong DB nhưng không còn trong hồ sơ (ví dụ vừa bỏ trống ngành) → `DELETE`; vector bị xóa theo `CASCADE`.
3. Chunk mới hoặc có sha1 khác → `INSERT … ON CONFLICT (user_id, chunk_key) DO UPDATE` văn bản, sha1, `source`, `updated_at`.
4. Danh sách cần mã hóa = các chunk **chưa có vector** hoặc vector có `content_sha1` khác văn bản.
5. Mã hóa cả danh sách trong **một** lần gọi BGE-M3 (khoảng 0,4 s / chunk; 3 chunk khoảng 1,2 s), rồi `INSERT … ON CONFLICT (user_id, chunk_key, model_id) DO UPDATE` vector, sha1, `created_at`.
6. `COMMIT`. Trả về văn bản và vector cho engine.

Nếu BGE-M3 chưa sẵn sàng lúc lưu hồ sơ, văn bản vẫn được lưu. Vector còn thiếu sẽ được mã hóa ở lần gợi ý kế tiếp (bước 4 phát hiện thiếu). Bảng tình huống cụ thể (không sửa, đổi nghề, bỏ trống ngành): 5.6.

**Ai đọc bảng này.** Khác với vector khóa học, vector hồ sơ **không** được nạp hết vào RAM khi khởi động. Mỗi request gợi ý chỉ đọc 3 dòng của đúng người đó (theo khóa chính) trong `build_context`, rồi nhân với 6 ma trận khóa học trong RAM để ra 18 ô hồ sơ. Trang hồ sơ đọc `created_at` để hiện trạng thái vector (`has_vector`, `vector_updated_at`).

**Kiểm tra toàn vẹn hiện tại (22/12/2026):** 17.951 chunk ↔ 17.951 vector; 0 chunk thiếu vector; 0 vector cũ; độ dài vector trong [0,9999998; 1,0000002]. `created_at` từ 13/12/2026 (lần chạy `backfill_profile_chunks`) đến 19/12/2026 (lần lưu hồ sơ gần nhất trên web).

```sql
-- 3 chunk hồ sơ của người 1068 và vector của chúng
SELECT p.chunk_key, p.source, length(p.content) AS n_chars, e.created_at,
       e.content_sha1 = p.content_sha1 AS fresh
FROM learner_profile_chunks p
LEFT JOIN learner_profile_chunk_embeddings e
       ON e.user_id = p.user_id AND e.chunk_key = p.chunk_key AND e.model_id = 2
WHERE p.user_id = 1068 ORDER BY p.chunk_key;
```

```
 chunk_key | source                       | n_chars | created_at          | fresh
-----------+------------------------------+---------+---------------------+-------
 career    | onet_occupations.description |     436 | 2026-12-13 05:44:39 | t
 field     | cip_programs.definition      |     462 | 2026-12-13 05:44:39 | t
 interests | learner_profiles.interests   |      50 | 2026-12-13 05:44:39 | t
```

#### 6.5.3 Một đánh đổi cần biết: vector hồ sơ bị lặp

Văn bản `field` và `career` lấy từ danh mục chuẩn, nên nhiều người có **cùng** văn bản và do đó cùng vector. Ví dụ 93 người có chung chunk `career` = mô tả nghề *Data Scientists* với người 1068. Cả bảng chỉ có 39 + 41 + 1.967 = **2.047** văn bản khác nhau cho 17.951 vector.

| Cách lưu | Dung lượng vector | Ưu điểm | Nhược điểm |
|---|---:|---|---|
| **Hiện tại:** một vector / người / chunk | 99 MB | Đơn giản: đọc theo khóa chính; xóa tài khoản thì `CASCADE` dọn sạch; người này đổi hồ sơ không ảnh hưởng người khác | Lặp dữ liệu |
| Lưu theo văn bản: bảng `(content_sha1, model_id) → vector`, chunk hồ sơ chỉ trỏ tới sha1 | khoảng 10 MB | Mỗi văn bản chỉ mã hóa và lưu một lần | Thêm một bảng, cần dọn vector không còn ai dùng |

Với 99 MB thì cách hiện tại chấp nhận được. Khi số người học tăng mạnh, cách thứ hai là hướng tối ưu tự nhiên.

#### 6.5.4 So sánh hai nhóm bảng embedding

| | Khóa học (6.3) | Người học (6.5) |
|---|---|---|
| Bảng văn bản | `course_chunks`: 6 loại, khóa `id` + `UNIQUE (course_id, chunk_key)` | `learner_profile_chunks`: 3 loại, khóa `(user_id, chunk_key)` |
| Bảng vector BGE-M3 | `course_chunk_embeddings`, khóa `(chunk_id, model_id)` | `learner_profile_chunk_embeddings`, khóa `(user_id, chunk_key, model_id)` |
| Vector BM25 lưu sẵn | Có: `course_chunk_lexical`, theo phiên bản | Không: tách từ lúc gợi ý |
| Ai ghi | Script xuất bản, một giao dịch | Web khi lưu hồ sơ; script `backfill_profile_chunks` |
| Mã hóa lúc nào | Trước, offline | Lúc lưu hồ sơ, chỉ chunk đổi |
| Engine đọc | Toàn bộ, một lần khi nạp → 6 ma trận trong RAM | 3 dòng mỗi request |
| Vector cũ (sha1 lệch) | Từ chối nạp engine | Mã hóa lại ngay |
| Kiểm số chiều | Trigger `trg_cce_dim` | Trigger `trg_lpce_dim` |
| Dung lượng | 20.931 vector, 113 MB | 17.951 vector, 99 MB |

### 6.6 `fusion_weights`

| Cột | Ý nghĩa |
|---|---|
| Khóa chính | (`model_version_id`, `family`, `query_side`, `query_chunk`, `doc_chunk`) |
| `family` | `lexical` (BM25) hoặc `semantic` (BGE-M3) |
| `query_side` | `course` (chunk của khóa đã học, 36 ô) hoặc `profile` (chunk hồ sơ, 18 ô) |
| `aggregation` | Cách gộp lịch sử của ô `course`, chọn trên val cho từng ô: `tong` = Σⱼ wⱼ·G[j,i] hoặc `max` = maxⱼ wⱼ·G[j,i], với wⱼ = 0,5^k. Ô `profile` để trống |
| `position` | Vị trí của ô trong vector đặc trưng XGBoost (`f0` … `f53`) |
| `coef` | Độ quan trọng (total gain) của ô trong XGBoost, chuẩn hóa để tổng một họ = 1. Không phải hệ số tuyến tính |

Đóng góp của một ô cho **một khóa cụ thể** là giá trị SHAP (`pred_contribs`), tính lúc phục vụ, không lưu.

### 6.7 Các cột vector khác

| Cột | Kiểu | Dùng cho |
|---|---|---|
| `cip_programs.vector` | `vector(1024)` | Gợi ý ngành gần nghĩa khi người học gõ |
| `onet_occupations.vector_doc`, `vector_title` | `vector(1024)` | Gợi ý nghề gần nghĩa |
| `onet_alt_titles.vector` | `halfvec` (tùy chọn) | Gợi ý theo chức danh thay thế |

### 6.8 Truy vấn mẫu

```sql
-- 5 khóa có chunk 'learn' gần nhất với chunk nghề của người học 42 (quét chính xác)
SELECT c.course_id, 1 - (e.vector::vector(1024) <=> p.vector::vector(1024)) AS cosine
FROM course_chunk_embeddings e
JOIN course_chunks c ON c.id = e.chunk_id
JOIN embedding_models m ON m.id = e.model_id AND m.name = 'BAAI/bge-m3'
JOIN learner_profile_chunk_embeddings p ON p.model_id = e.model_id
WHERE c.chunk_key = 'learn' AND p.user_id = 42 AND p.chunk_key = 'career'
ORDER BY e.vector::vector(1024) <=> p.vector::vector(1024)
LIMIT 5;
```

## 7. Nguồn dữ liệu và luồng nạp

| Nguồn | Nội dung | Nạp vào |
|---|---|---|
| `data_Final_can_bang` | Tập đánh giá: 20.544 người học, 278 khóa (178 Coursera + 100 Udemy), 97.719 lượt (`train` / `val` / `test`) | `users`, `learner_profiles`, `interactions` |
| `data_app_can_bang` | Danh mục phục vụ 4.114 khóa = 278 khóa trên (`vector_index` 0–277) + 3.836 khóa Coursera tiếng Anh phổ biến | `courses`, `skills`, `course_skills`, `course_categories` |
| `data_cf_4114` | Lượt học trên cả 4.114 khóa: 21.413 lượt bổ sung của người học cũ, 57.968 người học mới với 240.508 lượt | `interactions` (`dataset_split = cf`), `users` |
| CIP 2020, O\*NET-SOC 2019, SOC 2018 | Danh mục ngành / nghề | Các bảng danh mục chuẩn |

Lượt học của tập đánh giá chỉ nằm trên 278 khóa; 3.836 khóa còn lại có lượt học từ `data_cf_4114`. XGBoost học trên 278 khóa; khi xuất bản, BM25 và vector được tính lại cho đủ 4.114 khóa với cùng tham số.

```
khoa_hoc.csv, train/val/test ──import_data──► courses, skills, course_skills, course_categories, users, interactions
course_chunks ──encode_bge_m3_chunks──► artifacts/cache/bge_m3_chunks.npz (bộ đệm theo sha1 văn bản)
data_Final_can_bang ──build_hybrid──► chọn k1/b, cách gộp, XGBoost 54 ô × 2 họ, μ / β / λmax trên val; đo test
                                       → logs/hybrid_eval_<ts>.{pkl,json}
                    ──extend_hybrid_catalog──► MỘT giao dịch trên 4.114 khóa: course_chunks, course_chunk_embeddings,
                                       lexical_terms, course_chunk_lexical, fusion_weights, rec_model_versions (is_active)
                                       + artifacts/hybrid/<version>/xgb_{lexical,semantic}.json
learner_profiles ──backfill_profile_chunks──► learner_profile_chunks + learner_profile_chunk_embeddings
```

Thứ tự lệnh đầy đủ: [README](../README.md#xây-dựng-dữ-liệu-và-mô-hình).

## 8. Bảo trì

**Kiểm tra hiện trạng**

```powershell
cd backend
.venv\Scripts\python -m scripts.migrate_db_optimize status   # phiên bản, bảng / cột / chỉ mục thừa, ràng buộc thiếu, dòng vi phạm
.venv\Scripts\python -m scripts.migrate_hybrid status        # bảng chunk, vector, trigger của mô hình lai
```

**Sau mỗi lần xuất bản mô hình**

Phiên bản trước vẫn nằm trong DB (khoảng 45 MB mỗi bản: từ điển và trọng số BM25). Test lược đồ yêu cầu chỉ còn một phiên bản, nên quy trình là:

1. `python -m scripts.migrate_db_optimize prune --keep 0`: xóa mọi phiên bản không hoạt động. CASCADE sang `lexical_terms`, `course_chunk_lexical`, `fusion_weights`.
2. `VACUUM FULL` các bảng vừa xóa hoặc ghi đè nhiều dòng (`lexical_terms`, `course_chunk_lexical`, `course_chunk_embeddings`, `course_chunks`) để trả dung lượng cho hệ điều hành. `prune` chỉ chạy `VACUUM` thường.
3. Chuyển thư mục `backend/artifacts/hybrid/<phiên bản cũ>` vào archive nếu không cần quay lại.

Muốn giữ một bản để quay lại thì dùng `--keep 1`; khi đó `test_schema_is_lean_and_constrained` báo lỗi cho đến khi xóa bản đó. Tạo lại một phiên bản đã xóa: `extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl`.

**Test lược đồ** (`tests/test_api.py::test_schema_is_lean_and_constrained`) kiểm tra: bảng và cột trong DB trùng `models.py`; một phiên bản mô hình; không có chỉ mục HNSW; đủ ràng buộc CHECK và kiểu JSONB.

**Sao lưu / khôi phục**

```powershell
pg_dump -h localhost -U postgres -Fc -f courserec.dump courserec
pg_restore -h localhost -U postgres -d courserec --clean --if-exists courserec.dump
```

## 9. Lịch sử thay đổi

Các script migration chạy một lần đã được xóa khỏi `scripts/` sau khi chạy; mã còn trong lịch sử git.

| Ngày | Thay đổi | Bản sao lưu |
|---|---|---|
| 19/11/2026 | Chuyển 15 bảng từ SQL Server sang PostgreSQL, giữ nguyên ID | – |
| 07/12/2026 | Gỡ `ai_explanations`, `search_logs`; thêm chỉ mục cho 10 khóa ngoại | `_archive\app_backups_20261212\` |
| 12/12/2026 | Nhập 21.413 lượt `cf` của người học cũ (`migrate_cf_history`) | `_archive\app_backups_20261212\cf_history_20261212_195744\` |
| 13/12/2026 | Xóa 10 phiên bản CombSUM, vector và mô hình e5-base-v2 | `_archive\app_backups_20261212\pre_cleanup_20261213\courserec_full.dump` |
| 17/12/2026 | **Tối ưu lược đồ** (`migrate_db_optimize apply`): 28 → 25 bảng, 922 → 370 MB. Xóa 3 phiên bản cũ (~180 MB), chỉ mục HNSW không dùng (152 MB), bảng `course_embeddings` (*Similar courses*), `profile_skills`, `model_registry`, 10 cột thừa của `learner_profiles`, 2 cột của `courses`; thêm 9 ràng buộc CHECK; `recommendation_runs.weights`, `recommendation_items.components` chuyển sang JSONB | `_archive\app_backups_20261217\optimize_20261217_210236\courserec_before.dump` |
| 20/12/2026 | Bỏ trạng thái `in_progress`: 35.868 lượt gộp vào `completed`; `ck_interaction_status` chỉ còn `completed`, `not_learned` (`migrate_drop_in_progress`) | – |
| 20/12/2026 | Nạp đủ `data_cf_4114`: +57.968 người học (hồ sơ trống), +240.508 lượt `cf` (`migrate_cf_users`, một giao dịch, COPY). Gỡ: `migrate_cf_users rollback` | – |
| 20/12/2026 | Xuất bản `hybrid-lambda-20261220-213451` (thêm trần λmax = 0,4); `prune --keep 0` xóa bản `20261213-125022`; `VACUUM FULL` (610 → 439 MB) | – |
| 23/12/2026 | **Chọn nhiều ngành / mục tiêu nghề** (`migrate_profile_multi apply`): thêm bảng `learner_profile_extras` (25 → 26 bảng), nới `ck_profile_chunk_key` cho chunk `field_2…5`, `career_2…5`. Không chuyển dữ liệu cũ. Gỡ: `migrate_profile_multi rollback` | – |
