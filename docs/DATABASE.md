# Thiết kế cơ sở dữ liệu – `courserec` (PostgreSQL 17 + pgvector)

- DDL đầy đủ: [`../database/schema.sql`](../database/schema.sql). File này được sinh từ `backend/app/db/models.py` bằng lệnh `python -m scripts.init_db`.
- Hệ quản trị: PostgreSQL 17.10 (service `postgresql-x64-17`, port 5432), extension **pgvector 0.8.7** (`CREATE EXTENSION vector`, do `init_db` bật).
- Kết nối: SQLAlchemy 2 + driver **psycopg 3** (`postgresql+psycopg://`); kiểu `Vector` từ gói `pgvector`.
- Kiểu dữ liệu:
  - Văn bản ngắn dùng `VARCHAR(n)`, văn bản dài dùng `TEXT` (UTF-8, hỗ trợ tiếng Việt).
  - Thời gian dùng `TIMESTAMP` theo UTC (`timezone('UTC', now())`).
  - **Vector dùng `vector(1024)`** của pgvector.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}}}%%
erDiagram
  users ||--o| learner_profiles : ""
  users ||--o{ profile_skills : ""
  users ||--o{ interactions : ""
  users ||--o{ saved_courses : ""
  users ||--o{ activity_logs : ""
  users ||--o{ recommendation_runs : ""
  recommendation_runs ||--|{ recommendation_items : ""
  courses ||--o{ interactions : ""
  courses ||--o{ saved_courses : ""
  courses ||--o{ course_skills : ""
  skills ||--o{ course_skills : ""
  courses ||--o{ course_categories : ""
  courses ||--o{ course_embeddings : ""
  courses ||--o{ recommendation_items : ""

  users {
    int id PK
    varchar email UK
    varchar role
    bit is_active
    bit is_dataset_user
    bigint dataset_user_id
  }
  learner_profiles {
    int user_id PK,FK
    varchar field_of_study
    varchar interests
    varchar career_goal
    text learning_history_note
    text profile_text
    vector profile_vector
    vector career_vector
  }
  profile_skills {
    int id PK
    int user_id FK
    varchar kind
    varchar skill_name
  }
  courses {
    int id PK
    varchar course_key UK
    int vector_index UK
    varchar title
    text skills_text
    varchar level
    varchar series
    int series_order
    varchar prerequisite_source
    bit is_active
  }
  skills {
    int id PK
    varchar name UK
  }
  course_skills {
    int course_id PK,FK
    int skill_id PK,FK
    varchar kind PK
  }
  course_categories {
    int course_id PK,FK
    varchar kind PK
    varchar name PK
  }
  course_embeddings {
    int course_id PK,FK
    varchar model_name PK
    vector vector
    varchar artifact_sha256
  }
  interactions {
    int id PK
    int user_id FK
    int course_id FK
    varchar status
    int rating
    date interaction_date
    varchar source
    varchar dataset_split
  }
  saved_courses {
    int user_id PK,FK
    int course_id PK,FK
  }
  activity_logs {
    bigint id PK
    int user_id FK
    varchar event_type
    int course_id FK
  }
  recommendation_runs {
    bigint id PK
    int user_id FK
    varchar preset
    varchar weights
    float latency_ms
  }
  recommendation_items {
    bigint run_id PK,FK
    int rank PK
    int course_id FK
    float score
    varchar components
  }
  model_registry {
    int id PK
    varchar name
    varchar version
    varchar sha256
  }
```

## Các bảng chính

| Bảng | Vai trò | Ghi chú |
|---|---|---|
| `users` | Tài khoản | 14.237 người học của bộ dữ liệu (`is_dataset_user = 1`, `dataset_user_id` = userId gốc, dùng cho NCF), cộng người đăng ký trên web và admin |
| `learner_profiles` | User Profile và **biểu diễn ngữ nghĩa** | `field_of_study`, `interests`, `career_goal` là 3 trường dùng cho User Profile embedding. `profile_text` là văn bản đã mã hóa; `profile_vector` là `vector(1024)`; `career_vector` dùng cho phần giải thích. Vector được mã hóa lại khi 3 trường này đổi. `learning_history_note` là ghi chú tùy chọn |
| `profile_skills` | **Ngừng dùng** | Trước đây lưu kỹ năng tự khai báo (`current`) và Skills to Develop (`desired`). Giữ bảng, API/UI không còn đọc/ghi |
| `courses` | 4.014 khóa từ `khoa_hoc.csv` của `DATA_DIR` (178 khóa data_Final + 3.836 khóa mới, [CATALOG_4K.md](CATALOG_4K.md)) | `vector_index` là hàng trong ma trận embedding; `course_key` = `courseId` gốc; **`skills_text` = `ky_nang_dat_duoc`** (nguồn của Knowledge & Skills); `required_skills_text` = `yeu_cau_dau_vao` |
| `skills`, `course_skills` | Kỹ năng đạt được / yêu cầu | 1.001 kỹ năng, 3.325 liên kết (`kind ∈ {gained, required}`) |
| `course_categories` | Lĩnh vực / lĩnh vực con | Phục vụ lọc nhanh có index |
| `course_embeddings` | Embedding khóa học | `vector` là **`vector(1024)`** (pgvector), dùng cho truy hồi `<=>`. `artifact_sha256` liên kết với `manifest.json`; nội dung trùng tuyệt đối ma trận `E` của engine |
| `interactions` | **Lịch sử học**, đầu vào của gợi ý | 76.381 lượt từ bộ dữ liệu (`source = dataset`, giữ `dataset_split`) cộng các lượt tạo trên web. Unique (user, course). Ý nghĩa `status` xem bên dưới |
| `saved_courses` | Khóa đã lưu | Không ảnh hưởng điểm gợi ý (giống notebook) |
| `activity_logs` | Nhật ký tương tác | Có sự kiện `mark_not_learned` khi một lượt học bị chuyển sang Not Learned |
| `recommendation_runs/items` | Mỗi lần gợi ý | Lưu trọng số và **đóng góp từng model** của mỗi khóa. Giải thích Top-K là câu mẫu theo quy tắc, tính lại khi đọc nên không lưu |
| `model_registry` | Phiên bản artifacts | sha256 của từng file |

### `interactions.status`

| Giá trị | Ý nghĩa | Thuộc lịch sử gợi ý / Knowledge & Skills? |
|---|---|---|
| `completed` | Đã hoàn thành | Có |
| `in_progress` | Đang học | Có |
| `not_learned` | **Chưa học**. Bản ghi được giữ để truy vết, có thể khôi phục | Không |

- Định nghĩa "đã học" nằm ở hằng số `LEARNED_STATUSES` trong `app/db/models.py`.
- Mọi truy vấn lịch sử đều lọc theo hằng số này: `profile_service.history`, `profile_service.knowledge_skills`, `common.user_course_state`, dashboard, danh sách tài khoản demo.
- Cột `status` là `VARCHAR(12)` không có CHECK constraint, nên giá trị `not_learned` không cần migration.

### Knowledge & Skills (không lưu bảng riêng)

Knowledge & Skills được **tính khi đọc**, từ `courses.skills_text` (= `ky_nang_dat_duoc`) của các khóa có lượt học thuộc `LEARNED_STATUSES`:

1. Tách theo `;`.
2. Chuẩn hóa từng nhãn.
3. Gộp trùng không phân biệt hoa thường.
4. Đếm số khóa cung cấp mỗi kỹ năng.

Vì tính khi đọc, khi danh sách khóa đã học thay đổi, kết quả phản ánh ngay ở request tiếp theo mà không cần đồng bộ dữ liệu.

### Các cột ngừng sử dụng (giữ lại, không xóa)

| Cột | Lý do ngừng | Dữ liệu hiện có |
|---|---|---|
| `learner_profiles.education_level` | Đã bỏ "Current Education Level" khỏi User Profile | 0 dòng có giá trị (kiểm tra ngày 15/11/2026) |
| `learner_profiles.learning_goals` | Đã bỏ "Learning Goals" khỏi User Profile | 0 dòng |
| `learner_profiles.current_knowledge` | Knowledge & Skills nay tổng hợp từ khóa đã học | 0 dòng |
| Bảng `profile_skills` (cả `current` và `desired`) | Kỹ năng tự khai báo thay bằng Knowledge & Skills; Skills to Develop đã bỏ khỏi User Profile và phần giải thích gợi ý | 0 dòng (kiểm tra ngày 16/11/2026) |

API không còn đọc hay ghi các cột này. Cột được giữ để không phải chạy migration phá hủy trên database đang dùng.

### Ngành / mục tiêu nghề theo danh mục chuẩn (07/12/2026)

`learner_profiles.field_isced_code` → `isced_fields` (ISCED-F 2013, không cho `9999`); `career_onet_code` → `onet_occupations`
(O*NET-SOC 2019); `career_soc_major` → `soc_major_groups`; kèm `field_input` / `career_input` (chữ người học gõ) và
`field_match` / `career_match` (cách ra mã). Bảng danh mục: `isced_fields`, `soc_major_groups`, `onet_occupations`,
`onet_alt_titles`, `taxonomy_aliases`. Chi tiết, migration và rollback: [TAXONOMY.md](TAXONOMY.md).

## Index

| Index | Phục vụ truy vấn |
|---|---|
| `ix_users_dataset_user_id`, `ix_users_role` | Đăng nhập demo, quản trị |
| `uq_interaction_user_course`, `ix_interactions_course` | Lấy lịch sử của một người, thống kê theo khóa |
| `ix_courses_level`, `ix_courses_series` | Lọc khóa học, tra cứu khóa liền trước trong chuỗi |
| `ix_course_skills_skill`, `ix_course_categories_name` | Lọc theo kỹ năng / lĩnh vực |
| `ix_activity_user_time`, `ix_activity_type_time`, `ix_search_user_time`, `ix_recruns_user_time` | Nhật ký theo thời gian |

## Import

- `scripts/import_data.py` đọc `data_Final/*.csv` và artifacts, rồi bulk insert (executemany của psycopg 3 / SQLAlchemy "insertmanyvalues").
- Script kiểm tra thứ tự `khoa_hoc.csv` trùng với `course_ids.json` trước khi ghi.
- Lượt học của bộ dữ liệu được import với `status = completed` nếu `hoan_thanh = 1`, ngược lại `in_progress`.
- Tài khoản dataset dùng chung một hash bcrypt của `DEMO_PASSWORD`.

## Migration tầng giải thích (02/12/2026)

Tầng giải thích rule-based + AI (RAG, Gemini) **đã gỡ ngày 07/12/2026**:
[`scripts/migrate_remove_ai_explanations.py`](../backend/scripts/migrate_remove_ai_explanations.py) (`status | apply | rollback`)
backup 43 dòng cache vào `backend/backups/ai_explanations_20261207_*.json` rồi `DROP TABLE ai_explanations`; `rollback` tạo lại
bảng và nạp lại dữ liệu. Mã nguồn đã gỡ được nén ở `backend/backups/removed_explanations_*.zip`.

Chức năng **Semantic Search** đã gỡ ngày 07/12/2026:
[`scripts/migrate_remove_search.py`](../backend/scripts/migrate_remove_search.py) (`status | apply | rollback`) backup
143 dòng vào `backend/backups/search_logs_20261207_*.json` rồi `DROP TABLE search_logs`. Sự kiện `search` cũ trong
`activity_logs` được giữ. Mã nguồn đã gỡ: `backend/backups/removed_semantic_search_*.zip`.

### Kiểm tra DB 07/12/2026 ([`scripts/migrate_db_audit.py`](../backend/scripts/migrate_db_audit.py))

- Thêm chỉ mục cho 10 cột khóa ngoại chưa có chỉ mục (`models.FK_INDEXES`); chỉ mục / trigger trước đây chỉ tạo trong
  script migration nay khai báo trong model / `app/db/ddl_extras.py` → `init_db` dựng đủ, `schema.sql` đủ.
- `learner_profiles.profile_vector`, `career_vector`, `vector_*`: vector bge-m3 nguyên khối của hồ sơ – **ngừng dùng** (mô hình
  lai dùng `learner_profile_chunks` + vector e5); dữ liệu 61 hồ sơ đã backup (`backups/profile_bge_vectors_*.json`) rồi đặt NULL.

## Thay đổi dữ liệu phục vụ manual test

[`scripts/manual_rec_test.py`](../backend/scripts/manual_rec_test.py) chỉ đổi `status` của **đúng 3 bản ghi** `interactions` sang `not_learned`.

- Trước khi đổi, script ghi backup (trạng thái gốc + `updated_at`) ra `backend/backups/manual_rec_test_<timestamp>.json`.
- Khôi phục bằng lệnh `rollback`.
- Chi tiết và kết quả: [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md).

## Vector & pgvector

| Cột | Kiểu | Dùng cho |
|---|---|---|
| `course_embeddings.vector` | `vector(1024)` | Similar Courses, nearest courses của User Profile (`app/db/vector_store.py`) |
| `learner_profiles.profile_vector` | `vector(1024)` | Thành phần User Profile (BGE) trong gợi ý; nearest courses |
| `learner_profiles.career_vector` | `vector(1024)` | Career Goal match trong phần giải thích |

Truy vấn mẫu, tương đương `vector_store.nearest_courses`:

```sql
SELECT c.id, c.title, 1 - (e.vector <=> :q) AS similarity
FROM course_embeddings e JOIN courses c ON c.id = e.course_id
WHERE e.model_name = 'BAAI/bge-m3' AND c.is_active
ORDER BY e.vector <=> :q, c.vector_index
LIMIT 10;
```

- Tìm kiếm exact, không dùng chỉ mục ANN (xem lý do trong [ARCHITECTURE.md](ARCHITECTURE.md) mục 7).
- Vector đã chuẩn hóa L2 nên `1 − <=>` đúng bằng tích vô hướng `E·q`.

## Chuyển dữ liệu từ SQL Server (đã thực hiện ngày 19/11/2026)

Phiên bản trước của hệ thống dùng SQL Server 2022 (`CourseRecDB`). [`scripts/migrate_from_mssql.py`](../backend/scripts/migrate_from_mssql.py) chuyển **toàn bộ** 15 bảng sang PostgreSQL:

- Giữ nguyên khóa chính: users.id, courses.id, interactions.id… Nhờ vậy `TEST_USER_n_*`, trạng thái `not_learned` của manual test, nhật ký và lịch sử gợi ý vẫn đúng.
- Đổi `VARBINARY` (float32 little-endian) sang `vector(1024)`.
- Đồng bộ sequence của các khóa tự tăng.
- So khớp số dòng từng bảng hai phía.

```powershell
.venv\Scripts\python -m scripts.init_db
.venv\Scripts\python -m scripts.migrate_from_mssql --source "mssql+pyodbc://<user>:<pass>@localhost/CourseRecDB?driver=ODBC+Driver+17+for+SQL+Server&TrustServerCertificate=yes"
```

URL nguồn chỉ truyền qua tham số, không lưu vào file. Cài mới từ đầu thì không cần bước này: chạy `init_db` rồi `import_data`.

**Kết quả lần chuyển ngày 19/11/2026** (PostgreSQL 17.10, pgvector 0.8.7):

| Bảng | Số dòng | Bảng | Số dòng |
|---|---|---|---|
| users | 14.238 | learner_profiles | 14.238 |
| interactions | 76.382 | course_embeddings | 178 |
| courses | 178 | course_skills | 3.325 |
| skills | 1.001 | course_categories | 588 |
| activity_logs | 136 | search_logs | 33 |
| recommendation_runs | 55 | recommendation_items | 490 |
| model_registry | 5 | profile_skills, saved_courses | 0 |

Kiểm chứng sau khi chuyển:

- Tổng 110.847 dòng; số dòng của từng bảng khớp 100% với SQL Server.
- Vector khóa học trong pgvector trùng ma trận artifact (max |Δ| = 0). Vector User Profile trùng nguồn (6/6, |Δ| = 0).
- 3 bản ghi `not_learned` của manual test giữ nguyên `interactions.id` 63211, 72389, 72489. Chạy lại manual test vẫn cho hạng 4, 1, 1.
- Sequence của các khóa tự tăng tiếp nối giá trị lớn nhất, nên bản ghi mới không trùng ID.
- 42/42 test pass trên PostgreSQL.
- SQL Server cũ không bị sửa hay xóa. Có thể tắt service `MSSQLSERVER` khi không còn cần làm nguồn đối chiếu.
