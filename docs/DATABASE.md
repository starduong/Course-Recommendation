# Cơ sở dữ liệu

| Mục | Giá trị |
|---|---|
| Hệ quản trị | PostgreSQL 17.10 (dịch vụ `postgresql-x64-17`, cổng 5432), database `courserec` |
| Extension | pgvector 0.8.7: kiểu `vector`, `sparsevec`, `halfvec` |
| Kết nối | SQLAlchemy 2 + psycopg 3 (`postgresql+psycopg://`) |
| Nguồn lược đồ | `backend/app/db/models.py` (bảng, cột, ràng buộc, chỉ mục) và `backend/app/db/ddl_extras.py` (hàm, trigger). DDL đầy đủ: [`database/schema.sql`](../database/schema.sql), sinh bởi `python -m scripts.init_db` |
| Quy mô (25/12/2026, nhánh `catalog-278`) | **19 bảng**, **182 MB**. Một phiên bản mô hình đang hoạt động: `hybrid-lambda-20261225-141451` |

> **Phạm vi.** Tài liệu mô tả nhánh `catalog-278`: 278 khóa, 20.544 người học của bộ dữ liệu, 97.722 lượt học
> ([CATALOG_278.md](CATALOG_278.md)). Mọi số liệu và ví dụ trong tài liệu đo trên CSDL này ngày 25/12/2026, sau khi rút gọn
> lược đồ còn 19 bảng (mục 1.3). Nhánh `main` (4.114 khóa, 439 MB) vẫn dùng lược đồ cũ 27 bảng.

**Quy ước kiểu dữ liệu:**

- `VARCHAR(n)` cho văn bản ngắn, `TEXT` cho văn bản dài (UTF-8).
- `TIMESTAMP` theo UTC (`timezone('UTC', now())`).
- `JSONB` cho cấu hình, số liệu đánh giá, đóng góp điểm.
- `vector(1024)` cho vector dày BGE-M3, `sparsevec` cho vector thưa BM25, `TEXT[]` cho từ điển BM25.

**Mục lục**

1. [Thiết kế tổng thể và sơ đồ quan hệ](#1-thiết-kế-tổng-thể-và-sơ-đồ-quan-hệ)
2. [Các bảng](#2-các-bảng)
3. [Ràng buộc toàn vẹn](#3-ràng-buộc-toàn-vẹn)
4. [Chỉ mục](#4-chỉ-mục)
5. [Vector: khái niệm, cách lưu và cách dùng](#5-vector-khái-niệm-cách-lưu-và-cách-dùng)
6. [Lưu trữ mô hình lai: đọc, ghi, vòng đời](#6-lưu-trữ-mô-hình-lai-đọc-ghi-vòng-đời)
7. [Nguồn dữ liệu và luồng nạp](#7-nguồn-dữ-liệu-và-luồng-nạp)
8. [Bảo trì](#8-bảo-trì)
9. [Lịch sử thay đổi](#9-lịch-sử-thay-đổi)

## 1. Thiết kế tổng thể và sơ đồ quan hệ

### 1.1 Bốn nhóm bảng

| Nhóm | Bảng | Số bảng | Vai trò |
|---|---|---:|---|
| **Người học và hoạt động** | `users`, `learner_profiles`, `learner_profile_extras`, `interactions`, `saved_courses`, `activity_logs`, `recommendation_runs`, `recommendation_items` | 8 | Tài khoản, hồ sơ, lịch sử học, nhật ký, kết quả mỗi lần gợi ý |
| **Khóa học** | `courses`, `course_tags` | 2 | Danh mục khóa học và nhãn (kỹ năng, lĩnh vực) để lọc |
| **Mô hình gợi ý** | `rec_model_versions`, `course_chunks`, `learner_profile_chunks`, `data_versions` | 4 | Phiên bản mô hình (tham số, từ điển BM25, 54 ô XGBoost), văn bản và vector của chunk, bộ đếm thay đổi dữ liệu |
| **Danh mục chuẩn** (chỉ đọc) | `cip_programs`, `soc_major_groups`, `onet_occupations`, `onet_alt_titles`, `taxonomy_aliases` | 5 | Danh mục quốc tế CIP 2020, SOC 2018, O\*NET-SOC 2019 và bảng tra "chữ → mã" |

Khi trình bày có thể chia gọn: **14 bảng nghiệp vụ** (ba nhóm đầu) và **5 bảng danh mục chuẩn** nạp từ nguồn công khai, không
đổi khi hệ thống chạy.

### 1.2 Nguyên tắc thiết kế

| Nguyên tắc | Áp dụng |
|---|---|
| **Chuẩn hóa tới 3NF cho dữ liệu nghiệp vụ** | Mỗi sự kiện lưu một nơi: lịch sử học chỉ ở `interactions`; nhóm nghề SOC là bảng riêng thay vì lặp tên trong mỗi nghề; ngành / nghề thứ 2…5 là dòng của `learner_profile_extras`, không phải cột `field_2`…`field_5` (sẽ vi phạm 1NF) |
| **Khóa tự nhiên khi bảng không có thuộc tính riêng** | `course_tags` dùng khóa (`course_id`, `kind`, `name`); `learner_profile_chunks` dùng (`user_id`, `chunk_key`); `saved_courses` dùng (`user_id`, `course_id`). Không thêm cột `id` không mang nghĩa |
| **Dữ liệu 1–1 với một dòng thì là cột của dòng đó** | Vector BGE-M3 và vector BM25 của một chunk là cột của `course_chunks`; từ điển BM25 và 54 ô XGBoost là cột của `rec_model_versions` (mục 1.3) |
| **Ràng buộc nằm trong DB, không chỉ trong code** | Khóa ngoại, 22 ràng buộc CHECK, kiểu `vector(1024)` cố định số chiều, trigger kiểm số chiều BM25 (mục 3). Ghi sai từ psql hay script cũng bị chặn |
| **Phi chuẩn hóa có kiểm soát** | Chỉ ở ba chỗ, mỗi chỗ có lý do và có cơ chế giữ đồng bộ: `learner_profiles.field_of_study` / `career_goal` (tên của mã, CHECK buộc đi kèm mã); `courses.skills_text` / `domain` (văn bản gốc, nguồn của chunk) song song với `course_tags` (bản tách dòng để lọc), cả hai được ghi trong cùng giao dịch; `recommendation_runs` lưu lại trọng số đã dùng (bản chụp lịch sử, không phải dữ liệu dẫn xuất cần cập nhật) |
| **Không lưu dữ liệu tính lại được rẻ** | Ma trận Markov, độ phổ biến, Knowledge & Skills được tính khi đọc (mục 2.5) |

### 1.3 Rút gọn lược đồ 27 → 19 bảng (25/12/2026)

Lược đồ cũ tách mỗi khái niệm phụ ra một bảng để "mở rộng sau này" (nhiều mô hình mã hóa, nhiều phiên bản cùng lúc).
Thực tế hệ thống chỉ dùng **một** mô hình mã hóa và giữ **một** phiên bản mô hình, nên các bảng đó chỉ có quan hệ 1–1 hoặc luôn
được đọc cả khối. Script `scripts/migrate_schema_compact.py` gộp chúng trong một giao dịch:

| Bảng cũ (dòng) | Dữ liệu chuyển tới | Vì sao gộp được |
|---|---|---|
| `embedding_models` (1) | `rec_model_versions.embedding_model`, `embedding_dim` | Chỉ một mô hình. `max_tokens`, `normalized` là hằng số của code (`recsys/hybrid/config.py`) |
| `course_chunk_embeddings` (1.504) | `course_chunks.embedding vector(1024)` | 1–1 với chunk. Kiểu cố định số chiều thay cho trigger kiểm số chiều |
| `course_chunk_lexical` (1.504) | `course_chunks.bm25`, `bm25_doc_len` | 1–1 với chunk khi chỉ giữ một phiên bản. Cột `n_terms` bỏ vì bằng số phần tử khác 0 của `bm25` |
| `learner_profile_chunk_embeddings` (17.952) | `learner_profile_chunks.embedding vector(1024)` | 1–1 với chunk hồ sơ |
| `lexical_terms` (17.041) | `rec_model_versions.vocab TEXT[]` | Engine luôn đọc cả từ điển một lần; không truy vấn từng thuật ngữ. Vị trí trong mảng = số chiều của `sparsevec` |
| `fusion_weights` (108) | `rec_model_versions.features JSONB` | 54 ô × 2 họ luôn đọc cả khối theo đúng thứ tự đặc trưng XGBoost |
| `skills` (1.119), `course_skills` (4.086), `course_categories` (788) | `course_tags` (4.874) | `skills` chỉ có `id` + `name`: khóa thay thế không thêm thông tin. Gộp thành một bảng nhãn với `kind` ∈ `gained`, `required`, `domain`, `subdomain` |

9 bảng bỏ, 1 bảng thêm: 27 → 19. Dung lượng 184 → 182 MB.

**Các bảng đã cân nhắc nhưng giữ lại**, vì bỏ sẽ làm thiết kế sai chuẩn hoặc mất chức năng:

| Bảng | Lý do giữ |
|---|---|
| `learner_profiles` | 1–1 với `users`, nhưng `users` là dữ liệu đăng nhập, còn hồ sơ có 12 cột khác vòng đời (sửa thường xuyên, 5 CHECK riêng) và là bảng cha của `learner_profile_extras`. Gộp thì `users` có 22 cột, phần lớn NULL với admin |
| `learner_profile_extras` | Nhóm lặp (ngành / nghề thứ 2…5). Đưa vào cột thì vi phạm 1NF và không đặt được khóa ngoại cho từng lựa chọn |
| `recommendation_items` | Có thể nhét vào JSONB của `recommendation_runs`, nhưng sẽ mất khóa ngoại tới `courses`, và trang Admin đếm "số lần được gợi ý" theo khóa bằng chỉ mục `ix_recitems_course` |
| `saved_courses` | Quan hệ N–N người học – khóa, là chức năng *Save* đang dùng |
| `activity_logs` | Nhật ký kiểm toán, độc lập với dữ liệu nghiệp vụ |
| `soc_major_groups` | 23 dòng, nhưng là đích khóa ngoại của 3 bảng. Gộp tên nhóm vào `onet_occupations` tạo phụ thuộc bắc cầu (vi phạm 3NF) |
| `onet_alt_titles`, `taxonomy_aliases` | `taxonomy_service` tra hai bảng này mỗi khi người học gõ ngành / nghề |
| `data_versions` | 1 dòng, nhưng thay thế được bằng `SEQUENCE` thì không: sequence tăng cả khi giao dịch rollback (mục 8) |

**Kiểm chứng sau khi rút gọn:**

- 119/119 test qua, gồm test lược đồ mới (`test_schema_is_lean_and_constrained`) và test số chiều sai bị chặn.
- Cùng người học, cùng điểm: người 11651 vẫn nhận *Applied Data Science Capstone* ở hạng 1 với điểm thô từng thành phần
  không đổi; 100/100 người được so có cùng top-10, chênh lệch điểm lớn nhất 0.
- Chạy toàn bộ quy trình trên bản sao DB (`courserec_tmp`): khôi phục bản sao lưu → `migrate_schema_compact apply` →
  `extend_hybrid_catalog --from-build` xuất bản phiên bản mới. Từ điển, 54 ô, ma trận vector, giá trị điền ô thiếu đều trùng
  bản thật.
- Bản sao lưu trước khi gộp: `D:\DATN\_archive\schema_compact_20261225\courserec_before.dump` (112 MB).

### 1.4 Cách đọc sơ đồ

Các sơ đồ dưới được vẽ theo lược đồ thật của DB (đọc từ `information_schema`, `pg_constraint` ngày 25/12/2026). Hình 1.1
là tổng quan; Hình 1.2–1.5 vẽ đủ cột từng nhóm. Ý nghĩa từng cột và ví dụ ở mục 2.

| Ký hiệu | Ý nghĩa |
|---|---|
| `PK` | Khóa chính. Nhiều cột cùng ghi `PK` là khóa chính ghép |
| `FK` | Khóa ngoại, trỏ tới bảng ở đầu kia của đường nối |
| `UK` | Duy nhất (UNIQUE). Ghi chú "UK cùng …" là ràng buộc duy nhất trên nhiều cột |
| `\|\|` ở một đầu | Đúng một dòng |
| `o\|` ở một đầu | Không hoặc một dòng (khóa ngoại cho phép NULL) |
| `o{` / `\|{` ở một đầu | Không / một, hoặc nhiều dòng |
| Đường **nét đứt** | Liên kết logic không phải khóa ngoại: `course_chunks.bm25` phải có số chiều bằng `vocab_size` của phiên bản đang hoạt động, do trigger kiểm |
| Bảng chỉ có 1–2 cột, ghi "chi tiết ở Hình …" | Bảng thuộc nhóm khác, chỉ vẽ cột khóa để thấy liên kết |

Kiểu dữ liệu ghi theo PostgreSQL: `varchar(n)` chuỗi tối đa n ký tự; `float8` số thực 8 byte; `vector(1024)` vector 1.024
chiều của pgvector; `sparsevec` vector thưa; `halfvec` vector số thực nửa độ chính xác; `text_array` là `TEXT[]` (Mermaid
không vẽ được dấu `[]`).

### 1.5 Tổng quan

![Hình 1.1. Tổng quan quan hệ giữa 19 bảng](images/erd_0_tong_quan.png)

*Hình 1.1. Tổng quan quan hệ giữa 19 bảng (không vẽ cột). `data_versions` không có khóa ngoại: nó chỉ giữ số phiên bản của
`interactions`.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  learner_profiles ||--o{ learner_profile_extras : "ngành / nghề 2…5"
  users ||--o{ interactions : "lịch sử học"
  users ||--o{ saved_courses : ""
  users |o--o{ activity_logs : ""
  users ||--o{ recommendation_runs : ""
  recommendation_runs ||--|{ recommendation_items : "Top-K"
  users ||--o{ learner_profile_chunks : "≤ 11 chunk + vector"
  courses ||--o{ interactions : ""
  courses ||--o{ saved_courses : ""
  courses |o--o{ activity_logs : ""
  courses ||--o{ recommendation_items : ""
  courses ||--o{ course_tags : "kỹ năng, lĩnh vực"
  courses ||--o{ course_chunks : "≤ 6 chunk + vector"
  rec_model_versions ||..o{ course_chunks : "bm25 theo từ điển"
  cip_programs |o--o{ learner_profiles : ""
  onet_occupations |o--o{ learner_profiles : ""
  soc_major_groups |o--o{ learner_profiles : ""
  cip_programs |o--o{ learner_profile_extras : ""
  onet_occupations |o--o{ learner_profile_extras : ""
  soc_major_groups ||--o{ onet_occupations : ""
  onet_occupations ||--o{ onet_alt_titles : ""
  cip_programs |o--o{ taxonomy_aliases : ""
  onet_occupations |o--o{ taxonomy_aliases : ""
  soc_major_groups |o--o{ taxonomy_aliases : ""
  data_versions {
    varchar(40) name PK "interactions"
  }
```

</details>

### 1.6 Người học và hoạt động

Bảng trung tâm là `users`. Mỗi người có tối đa 1 hồ sơ, nhiều lượt học, khóa đã lưu, nhật ký và lần gợi ý. Hồ sơ trỏ tới ba
danh mục chuẩn: ngành CIP, nghề O\*NET và nhóm nghề SOC.

Từ 23/12/2026 người học chọn được **tối đa 5 ngành và 5 mục tiêu nghề**. Lựa chọn thứ nhất (ngành / nghề chính) nằm ở
`learner_profiles`; lựa chọn thứ 2…5 nằm ở `learner_profile_extras`. Nhờ vậy hồ sơ của bộ dữ liệu (mỗi người một ngành, một
nghề) không phải chuyển dữ liệu.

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
    jsonb timings "ms từng bước"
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

### 1.7 Khóa học

`courses` có 33 cột, chia theo vai trò:

| Vai trò | Cột |
|---|---|
| Định danh | `id`, `course_key`, `vector_index`, `slug` |
| Văn bản dựng 6 chunk | `title`, `skills_text`, `learning_objectives`, `required_skills_text`, `description`, `content` |
| Luật chuỗi và tiên quyết | `series`, `series_order`, `prerequisite_*` |
| Thông tin hiển thị | các cột còn lại |

Kỹ năng và lĩnh vực được tách thành từng dòng ở `course_tags` để lọc và đếm nhanh.

![Hình 1.3. ERD nhóm khóa học](images/erd_2_khoa_hoc.png)

*Hình 1.3. ERD nhóm khóa học: 2 bảng, đủ cột.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  courses ||--o{ course_tags : "kỹ năng, lĩnh vực"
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
  course_tags {
    int course_id PK, FK "courses.id"
    varchar(10) kind PK "gained | required | domain | subdomain"
    varchar(200) name PK "tên kỹ năng / lĩnh vực"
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

### 1.8 Danh mục chuẩn

Các danh mục quốc tế, chỉ đọc: CIP 2020 (ngành), SOC 2018 (nhóm nghề lớn), O\*NET-SOC 2019 (nghề và chức danh thay thế).
Thêm bảng tra `taxonomy_aliases` để đổi chữ người học đã gõ thành mã. Chi tiết nguồn: [TAXONOMY.md](TAXONOMY.md).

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
    vector(1024) vector "BGE-M3 (không còn dùng khi tra cứu)"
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

### 1.9 Mô hình gợi ý

Ba bảng mang toàn bộ dữ liệu của mô hình lai:

- `rec_model_versions`: **một dòng = một phiên bản**: tham số BM25, từ điển, 54 ô của 2 mô hình XGBoost, công thức λ, kết quả
  đánh giá, đường dẫn file mô hình.
- `course_chunks`: mỗi dòng là một trường văn bản của khóa **cùng hai vector của nó** (BGE-M3 và BM25).
- `learner_profile_chunks`: mỗi dòng là một trường của hồ sơ **cùng vector BGE-M3**.

`data_versions` giữ số phiên bản của `interactions` để engine biết khi nào phải đếm lại ma trận Markov.

![Hình 1.5. ERD nhóm mô hình gợi ý](images/erd_4_mo_hinh_lai.png)

*Hình 1.5. ERD nhóm mô hình gợi ý: 4 bảng, đủ cột. Giải thích sâu ở mục 5–6.*

<details>
<summary>Mã nguồn sơ đồ (Mermaid)</summary>

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  courses ||--o{ course_chunks : "tối đa 6 chunk"
  rec_model_versions ||..o{ course_chunks : "bm25: số chiều = vocab_size (trigger)"
  users ||--o{ learner_profile_chunks : "tối đa 11 chunk"
  rec_model_versions {
    int id PK
    varchar(60) version UK "hybrid-lambda-..."
    varchar(120) method "Công thức λ"
    varchar(100) embedding_model "BAAI/bge-m3"
    int embedding_dim "CHECK = 1024"
    float8 bm25_k1 "0,9"
    float8 bm25_b "0,75"
    int vocab_size "CHECK = cardinality(vocab)"
    text_array vocab "từ điển BM25: phần tử j = chiều j"
    jsonb features "54 ô x 2 họ: side, q, d, agg, importance"
    jsonb tokenizer "tham số tách từ"
    jsonb config "μ, β, λmax, XGBoost, pair_fill..."
    jsonb metrics "kết quả val / test"
    varchar(300) artifact_dir "thư mục file XGBoost"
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
    varchar(40) content_sha1 "khóa bộ đệm mã hóa"
    vector(1024) embedding "BGE-M3, chuẩn hóa L2"
    sparsevec bm25 "trọng số BM25 theo vocab"
    float8 bm25_doc_len "dl của BM25"
  }
  learner_profile_chunks {
    int user_id PK, FK
    varchar(12) chunk_key PK "field, career, interests, field_2..5, career_2..5"
    text content "định nghĩa CIP, mô tả O*NET, sở thích"
    varchar(40) content_sha1 "phát hiện văn bản đổi"
    varchar(60) source "bảng.cột nguồn"
    vector(1024) embedding "BGE-M3; NULL = chờ mã hóa"
    timestamp updated_at
  }
  data_versions {
    varchar(40) name PK "interactions"
    bigint version "trigger tăng mỗi câu lệnh ghi"
    timestamp updated_at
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

Số dòng và dung lượng đo ngày 25/12/2026. Dung lượng gồm dữ liệu chính, TOAST và chỉ mục; "–" là dưới 0,5 MB.

Quy ước cho mọi bảng chi tiết cột:

- Cột **NULL** để trống nghĩa là `NOT NULL`, "có" nghĩa là cho phép NULL.
- `now()` là `timezone('UTC', now())`.

### 2.1 Người học và hoạt động

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `users` | 20.546 | 6,1 MB | Tài khoản: 20.544 người học của bộ dữ liệu, 1 tài khoản web, 1 admin |
| `learner_profiles` | 20.546 | 3,1 MB | Hồ sơ 1–1 với `users`: ngành CIP, nghề O\*NET, nhóm SOC, sở thích |
| `learner_profile_extras` | 0 | – | Ngành / mục tiêu nghề **thứ 2…5** của hồ sơ (từ 23/12/2026) |
| `interactions` | 97.722 | 14,3 MB | **Lịch sử học**: đầu vào của gợi ý, ma trận Markov và Knowledge & Skills |
| `saved_courses` | 0 | – | Khóa đã lưu. Không ảnh hưởng điểm gợi ý |
| `activity_logs` | 1.403 | – | Nhật ký sự kiện ([FUNCTIONAL_FLOWS.md](FUNCTIONAL_FLOWS.md) §9) |
| `recommendation_runs` | 362 | – | Mỗi lần gợi ý: chế độ, trọng số, độ trễ từng bước, phiên bản mô hình |
| `recommendation_items` | 3.045 | 0,8 MB | Từng khóa của một lần gợi ý: hạng, điểm, đóng góp từng thành phần |

**`users`**: tài khoản

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Mã tài khoản trong hệ thống |
| `email` | varchar(255) | | UNIQUE | Email đăng nhập. Người học của bộ dữ liệu có email giả `…@dataset.local` |
| `password_hash` | varchar(100) | có | | Mật khẩu đã băm bằng bcrypt; không lưu mật khẩu gốc |
| `full_name` | varchar(150) | | | Tên hiển thị |
| `role` | varchar(10) | | CHECK `user`, `admin`; mặc định `user`; chỉ mục `ix_users_role` | Quyền: 20.545 `user`, 1 `admin` |
| `is_active` | boolean | | mặc định true | false = tài khoản bị khóa, không đăng nhập được |
| `is_dataset_user` | boolean | | mặc định false | true với 20.544 người học của bộ dữ liệu; false với tài khoản đăng ký trên web |
| `dataset_user_id` | bigint | có | chỉ mục `ix_users_dataset_user_id` | `userId` gốc trong bộ dữ liệu, ví dụ 7970114. NULL với tài khoản web |
| `created_at` | timestamp | | mặc định `now()` | Thời điểm tạo tài khoản |
| `last_login_at` | timestamp | có | | Lần đăng nhập gần nhất |

**`learner_profiles`**: hồ sơ, quan hệ 1–1 với `users`

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `users.id` (CASCADE) | Hồ sơ của ai |
| `field_cip_code` | varchar(7) | có | FK → `cip_programs.code`; CHECK định dạng `^[0-9]{2}\.[0-9]{4}$` | Mã ngành CIP 2020, ví dụ `30.7001` |
| `field_of_study` | varchar(255) | có | CHECK: có tên thì phải có mã | Tên ngành của mã, ví dụ *Data Science, General* |
| `field_input` | varchar(255) | có | | Chữ người học đã gõ trước khi chọn mã |
| `field_match` | varchar(20) | có | | Cách ra mã ngành: `rule` (2.129), `dataset_map` (164), `lexical` (1). Có thể có: `code`, `exact_name`, `semantic`, `browse`, `user_pick` |
| `career_onet_code` | varchar(10) | có | FK → `onet_occupations.code` | Mã nghề O\*NET-SOC 2019, ví dụ `15-2051.00` |
| `career_goal` | varchar(255) | có | CHECK: có tên thì phải có mã | Tên nghề của mã, ví dụ *Data Scientists* |
| `career_soc_major` | varchar(7) | có | FK → `soc_major_groups.code`; CHECK = 2 số đầu của mã nghề + `-0000` | Nhóm nghề lớn, **suy từ mã nghề**, ví dụ `15-0000` |
| `career_input` | varchar(255) | có | | Chữ người học đã gõ |
| `career_match` | varchar(20) | có | | Cách ra mã nghề: `exact_title` (2.185), `dataset_map` (27), `lexical` (1). Có thể có: `alt_title`, `semantic`, `soc_major`, `user_pick` |
| `interests` | varchar(1000) | có | | Sở thích, cách nhau bằng `; `, ví dụ `Data Analysis; Business Essentials; Math and Logic` |
| `onboarding_completed` | boolean | | mặc định false | Đã qua bước khai báo ban đầu chưa (20.544 true) |
| `updated_at` | timestamp | | mặc định `now()`, tự cập nhật | Lần sửa hồ sơ gần nhất |

**`learner_profile_extras`**: ngành / mục tiêu nghề bổ sung (thêm ngày 23/12/2026)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `learner_profiles.user_id` (CASCADE) | Hồ sơ của ai |
| `kind` | varchar(6) | | PK; CHECK `field`, `career` | Loại lựa chọn: ngành hay mục tiêu nghề |
| `position` | smallint | | PK; CHECK 2–5 | Thứ tự người học chọn. Vị trí 1 là ngành / nghề chính ở `learner_profiles` |
| `cip_code` | varchar(7) | có | FK → `cip_programs.code`; UNIQUE (`user_id`, `cip_code`) | Mã ngành khi `kind = field`, ví dụ `11.0701` |
| `onet_code` | varchar(10) | có | FK → `onet_occupations.code`; UNIQUE (`user_id`, `onet_code`) | Mã nghề khi `kind = career`, ví dụ `15-1252.00` |
| `input_text` | varchar(255) | có | | Chữ người học đã gõ (như `field_input` / `career_input`) |
| `match_method` | varchar(20) | có | | Cách ra mã (như `field_match` / `career_match`), ví dụ `browse` |
| `created_at` | timestamp | | mặc định `now()` | Lúc thêm lựa chọn |

Ràng buộc `ck_profile_extra_code`: `kind = field` thì chỉ có `cip_code`, `kind = career` thì chỉ có `onet_code`. Trùng mã với
lựa chọn chính bị loại ở `taxonomy_service.resolve_choices`. Bảng chỉ được ghi qua `taxonomy_service.write_choices`: mỗi lần
lưu hồ sơ, danh sách gửi lên thay cả danh sách cũ; phần tử đầu vào `learner_profiles`, phần còn lại vào bảng này.

**`interactions`**: lịch sử học

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Cùng với `interaction_date` quyết định thứ tự lịch sử (phá hòa khi cùng ngày) |
| `user_id` | integer | | FK → `users.id` (CASCADE); UNIQUE (`user_id`, `course_id`) | Người học. Mỗi cặp (người, khóa) chỉ một dòng |
| `course_id` | integer | | FK → `courses.id` (**không** cascade); chỉ mục `ix_interactions_course` | Khóa đã học. Không xóa được khóa đã có lịch sử |
| `status` | varchar(12) | | CHECK `completed`, `not_learned` | `completed` = đã học (97.719 dòng), dùng cho gợi ý. `not_learned` = giữ bản ghi nhưng loại khỏi mọi tính toán (3 dòng) |
| `rating` | integer | có | CHECK 0–5 | Số sao: 5 (77.287), 4 (15.211), 3 (2.751), 2 (1.216), 1 (1.240), 0 (14, lượt không có sao) |
| `interaction_date` | date | | | Ngày học, từ 15/12/2013 đến 20/12/2026. Với bộ dữ liệu là ngày viết review |
| `source` | varchar(10) | | CHECK `dataset`, `web`; mặc định `web` | Nguồn: bộ dữ liệu (97.719) hay tạo trên web (3) |
| `dataset_split` | varchar(5) | có | CHECK `train`, `val`, `test`, `cf` | Vai trò trong giao thức đánh giá: `train` 56.631 · `val` 20.544 · `test` 20.544. NULL với lượt tạo trên web. `cf` chỉ có ở nhánh `main` |
| `created_at` | timestamp | | mặc định `now()` | Lúc ghi dòng |
| `updated_at` | timestamp | | mặc định `now()`, tự cập nhật | Lúc sửa gần nhất, ví dụ khi chuyển sang `not_learned` |

Mọi câu lệnh ghi vào bảng này kích hoạt trigger `trg_interactions_version` (mục 3).

**`saved_courses`**: khóa đã lưu

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `users.id` (CASCADE) | Người lưu |
| `course_id` | integer | | PK, FK → `courses.id`; chỉ mục `ix_saved_courses_course` | Khóa được lưu |
| `created_at` | timestamp | | mặc định `now()` | Lúc lưu |

**`activity_logs`**: nhật ký sự kiện

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | bigint | | PK, tự tăng | |
| `user_id` | integer | có | FK → `users.id` (CASCADE); chỉ mục (`user_id`, `created_at`) | Ai làm |
| `event_type` | varchar(30) | | chỉ mục (`event_type`, `created_at`) | Loại sự kiện: `recommend` 645, `login` 496, `view_course` 122, `logout` 40, `profile_update` 26, `complete` 23, `search` 18, `unenroll` 16… |
| `course_id` | integer | có | FK → `courses.id`; chỉ mục `ix_activity_logs_course` | Khóa liên quan, nếu có |
| `detail` | varchar(1000) | có | | Chi tiết, ví dụ `mode=hybrid; k=10; top=[39, 24, 66, 113, 6]` |
| `created_at` | timestamp | | mặc định `now()` | Thời điểm |

**`recommendation_runs`**: mỗi lần gợi ý

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | bigint | | PK, tự tăng | |
| `user_id` | integer | | FK → `users.id` (CASCADE); chỉ mục (`user_id`, `created_at`) | Gợi ý cho ai |
| `preset` | varchar(30) | | | Chế độ: `hybrid` 196, `lai_tat_ca` 116 (tên cũ của hybrid), `markov` 22, `semantic` 11, `cf` 9 (đã gỡ), `lexical` 7 |
| `weights` | jsonb | | | Trọng số từng thành phần của lần đó, ví dụ `{"markov": 0.5058, "semantic": 0.2471, "lexical": 0.2471}` |
| `n_history` | integer | | | Số khóa đã học, ví dụ 3 |
| `n_candidates` | integer | | | Số khóa ứng viên được chấm, ví dụ 275 |
| `has_profile_vector` | boolean | | | Người học có vector hồ sơ không |
| `ncf_available` | boolean | | | Engine có nạp NCF không. true ở 172 lần trước 18/12/2026; false từ khi gỡ NCF |
| `latency_ms` | double precision | | | Thời gian engine, gồm cả tạo câu Why |
| `timings` | jsonb | có | | Thời gian từng bước (ms): `context_ms`, `markov_ms`, `lexical_cells_ms`, `lexical_xgb_ms`, `semantic_cells_ms`, `semantic_xgb_ms`, `zscore_ms`, `fusion_ms`, `rerank_ms`, `explain_ms`, `rank_ms`, `total_ms`… NULL ở 323 lượt trước 25/12/2026 |
| `artifact_version` | varchar(60) | | | Phiên bản mô hình đã dùng, ví dụ `hybrid-lambda-20261225-141451` |
| `created_at` | timestamp | | mặc định `now()` | Thời điểm |

**`recommendation_items`**: từng khóa trong một lần gợi ý

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `run_id` | bigint | | PK, FK → `recommendation_runs.id` (CASCADE) | Thuộc lần gợi ý nào |
| `rank` | integer | | PK | Hạng hiển thị 1…K |
| `course_id` | integer | | FK → `courses.id`; chỉ mục `ix_recitems_course` | Khóa được gợi ý |
| `score` | double precision | | | Điểm hybrid, ví dụ 0,6507 |
| `components` | jsonb | | | Đóng góp (trọng số × z) của từng thành phần, ví dụ `{"markov": 0.5048, "semantic": 0.0653, "lexical": 0.0805}`. Tổng các phần = `score` |

### 2.2 Khóa học

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `courses` | 278 | 1,3 MB | Danh mục khóa học: 178 Coursera (`vector_index` 0–177) và 100 Udemy (178–277) |
| `course_tags` | 4.874 | 0,7 MB | Nhãn của khóa, mỗi dòng một giá trị: kỹ năng đạt được / đầu vào, lĩnh vực / lĩnh vực con |

**`courses`**: danh mục khóa học. Ví dụ là khóa `id` 48 *Excel Skills for Business: Advanced*.

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Mã khóa trong hệ thống, ví dụ 48 |
| `course_key` | varchar(40) | | UNIQUE | `courseId` gốc của nền tảng |
| `vector_index` | integer | | UNIQUE | Hàng của khóa trong mọi ma trận mô hình, ví dụ 47. Liên tục 0…n−1 |
| `slug` | varchar(200) | | UNIQUE | Đường dẫn trên web |
| `title` | varchar(300) | | | Tên khóa. Là chunk `title` |
| `description` | text | có | | Mô tả. Là chunk `description` (cả 278 khóa đều có) |
| `content` | text | có | | Giáo trình theo module. Là chunk `syllabus` |
| `n_modules`, `n_lessons` | integer | có | | Số module và số bài |
| `learning_objectives` | text | có | | Mục tiêu học. Là chunk `learn`. NULL ở 61 khóa |
| `skills_text` | text | có | | Kỹ năng đạt được, cách nhau bằng `; `. Là chunk `skills`, nguồn của *Knowledge & Skills* và của `course_tags` (`gained`) |
| `required_skills_text` | text | có | | Kỹ năng đầu vào, cách nhau bằng `; `. Là chunk `prereq`, dùng cho luật kỹ năng (có ở 175 khóa) và nguồn của `course_tags` (`required`) |
| `recommended_background` | text | có | | Nền tảng khuyến nghị (văn bản gốc) |
| `prerequisite_raw` | text | có | | Câu tiên quyết gốc của khóa |
| `prerequisite_source` | varchar(30) | có | | `required_skills_text` được xác định từ đâu (bảng dưới) |
| `level` | varchar(20) | có | chỉ mục `ix_courses_level` | `BEGINNER` 135, `MIXED` 92, `INTERMEDIATE` 49, `ADVANCED` 2 |
| `language` | varchar(10) | có | | `en` cho cả 278 khóa |
| `domain`, `subdomain` | varchar(300) | có | | Lĩnh vực / lĩnh vực con dạng chuỗi `a; b`, ví dụ `Business; Data Science`. Bản tách dòng ở `course_tags` |
| `specialization` | varchar(300) | có | | Tên chương trình chứa khóa |
| `series` | varchar(300) | có | chỉ mục (`series`, `series_order`) | Tên chuỗi khóa cho luật chuỗi, ví dụ *Excel Skills for Business*. Có ở 82 khóa, thuộc 14 chuỗi |
| `series_order` | integer | có | | Thứ tự trong chuỗi |
| `partner` | varchar(300) | có | | Trường / đối tác, ví dụ *Macquarie University* |
| `instructors` | varchar(1000) | có | | Giảng viên |
| `duration_hours` | double precision | có | | Thời lượng (giờ) |
| `rating` | double precision | có | | Điểm sao trung bình **trên nền tảng** |
| `rating_count`, `review_count` | integer | có | | Số lượt chấm sao, số review trên nền tảng |
| `enrollment_count` | integer | có | | Số đăng ký trên nền tảng |
| `learners_in_data` | integer | | mặc định 0 | Số người học chụp từ CSV lúc nhập. **Không hiển thị**: web đếm trực tiếp từ `interactions` |
| `in_specialization` | boolean | | mặc định false | Khóa thuộc một chương trình (143 khóa) |
| `is_active` | boolean | | mặc định true | false = ẩn khóa khỏi web và gợi ý (cả 278 khóa đều true) |
| `created_at` | timestamp | | mặc định `now()` | Lúc nhập |

Giá trị của `prerequisite_source` (theo `data_Final/README.md`):

| Giá trị | Số khóa | Ý nghĩa |
|---|---:|---|
| `text` | 138 | Yêu cầu trích từ văn bản tiên quyết / nền tảng khuyến nghị của khóa |
| `spec_prev` | 55 | Tiên quyết là khóa liền trước trong chuỗi; yêu cầu lấy từ kỹ năng của khóa đó |
| `beginner_none` | 52 | Khóa cơ bản, không nêu tiên quyết, xem như không yêu cầu |
| `explicit_none` | 16 | Khóa ghi rõ không cần kiến thức trước |
| `unknown` | 15 | Không xác định được |
| `spec_ref` | 2 | Văn bản tiên quyết nhắc tới một khóa cụ thể |

**`course_tags`**: nhãn của khóa (thay 3 bảng `skills`, `course_skills`, `course_categories` từ 25/12/2026)

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `course_id` | integer | | PK, FK → `courses.id` (CASCADE) | Khóa có nhãn |
| `kind` | varchar(10) | | PK; CHECK `gained`, `required`, `domain`, `subdomain` | Loại nhãn: kỹ năng đạt được (2.958 dòng, 1.087 tên), kỹ năng đầu vào (1.128 dòng, 572 tên), lĩnh vực (373 dòng, 12 tên), lĩnh vực con (415 dòng, 48 tên) |
| `name` | varchar(200) | | PK; chỉ mục (`kind`, `name`) | Tên nhãn, ví dụ *Microsoft Excel*, *Data Science* |

Khóa 48 có 36 nhãn: 2 lĩnh vực (*Business*, *Data Science*), 2 lĩnh vực con (*Business Essentials*, *Data Analysis*),
18 kỹ năng đạt được (*Microsoft Excel*, *Excel Macros*, *Dashboard Creation*…) và 14 kỹ năng đầu vào (*Excel Formulas*,
*Financial Modeling*…). Một tên có thể vừa là `gained` vừa là `required` của cùng khóa (ví dụ *Excel Formulas*), nên `kind`
nằm trong khóa chính.

Bảng phục vụ bộ lọc và bảng đếm (facets) của trang *Courses* (`course_service`): lọc "khóa dạy kỹ năng X" là
`EXISTS (SELECT 1 FROM course_tags WHERE course_id = c.id AND kind IN ('gained','required') AND name = 'X')`, đi bằng chỉ mục
`ix_course_tags_kind_name`. Khi admin thêm khóa, `catalog_admin_service._canonical_tags` tra tên đã có (không phân biệt hoa
thường) để cùng một kỹ năng luôn có cùng cách viết.

### 2.3 Danh mục chuẩn

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `cip_programs` | 2.325 | 13,5 MB | CIP 2020. `definition` là văn bản chunk `field`; `vector` (BGE-M3) không còn dùng khi tra cứu |
| `soc_major_groups` | 23 | – | 23 nhóm nghề lớn SOC 2018 |
| `onet_occupations` | 1.016 | 11,8 MB | Nghề O\*NET-SOC 2019. `description` là văn bản chunk `career`; `vector_doc`, `vector_title` không còn dùng khi tra cứu |
| `onet_alt_titles` | 58.575 | 12,3 MB | Chức danh thay thế để tra nghề |
| `taxonomy_aliases` | 162 | – | Bảng tra tất định "chữ đã chuẩn hóa → mã" |

**`cip_programs`**: ngành CIP 2020

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `code` | varchar(7) | | PK | Mã 6 chữ số, ví dụ `30.7001` |
| `title` | varchar(255) | | | Tên ngành, ví dụ *Data Science, General* |
| `definition` | text | | | Định nghĩa CIP, ví dụ *"A program that focuses on the analysis of large scale data sources…"*. **Đây là văn bản chunk `field`** của hồ sơ |
| `series_code`, `series_title` | varchar(5), varchar(255) | | | Cấp 4 chữ số, ví dụ `30.70` |
| `family_code`, `family_title` | varchar(2), varchar(255) | | | Cấp 2 chữ số, ví dụ `30` *Multi/Interdisciplinary Studies* |
| `action` | varchar(30) | có | | Thay đổi so với CIP 2010: *No substantive changes* 1.568, *New* 460, *Moved from* 145, *Moved to* 145, *Deleted* 7 |
| `cross_references` | text | có | | Mã liên quan |
| `examples` | text | có | | Ví dụ chương trình đào tạo |
| `selectable` | boolean | | mặc định true | true ở 2.143 mã chọn được; false ở 182 mã *Reserved* / đã dời / đã xóa |
| `vector` | vector(1024) | có | | BGE-M3 của "tên. Field of study: …", có ở 2.143 mã; ô tìm ngành không còn đọc (bỏ gợi ý gần nghĩa 26/12/2026) |

**`soc_major_groups`**: nhóm nghề lớn SOC 2018

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `code` | varchar(7) | | PK | Ví dụ `15-0000` |
| `name` | varchar(255) | | | Ví dụ *Computer and Mathematical Occupations* |

**`onet_occupations`**: nghề O\*NET-SOC 2019

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `code` | varchar(10) | | PK | Ví dụ `15-2051.00` |
| `title` | varchar(255) | | | Ví dụ *Data Scientists* |
| `description` | text | có | | Mô tả nghề, ví dụ *"Develop and implement a set of techniques or analytics applications…"*. **Đây là văn bản chunk `career`** của hồ sơ |
| `soc_detailed` | varchar(7) | | | Nghề chi tiết SOC = 7 ký tự đầu của mã, ví dụ `15-2051` |
| `soc_major` | varchar(7) | | FK → `soc_major_groups.code`; chỉ mục | Nhóm nghề lớn, ví dụ `15-0000` |
| `vector_doc` | vector(1024) | có | | BGE-M3 của "tên. mô tả" (có ở cả 1.016 nghề) |
| `vector_title` | vector(1024) | có | | BGE-M3 của riêng tên nghề |

**`onet_alt_titles`**: chức danh thay thế

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | |
| `onet_code` | varchar(10) | | FK → `onet_occupations.code` (CASCADE); UNIQUE (`onet_code`, `title`) | Thuộc nghề nào, ví dụ `15-2051.00` |
| `title` | varchar(255) | | | Chức danh khác của nghề, ví dụ *Analytics Consultant* |
| `title_key` | varchar(255) | | chỉ mục `ix_onet_alt_titles_key` | Chữ đã chuẩn hóa để tra, ví dụ `analytics consultant` |
| `vector` | halfvec(1024) | có | | Tùy chọn (`migrate_taxonomy --alt-vectors`). Hiện NULL ở mọi dòng |

**`taxonomy_aliases`**: bảng tra "chữ → mã"

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | |
| `kind` | varchar(10) | | CHECK `field`, `career`; UNIQUE (`kind`, `key`) | Tra ngành (95 dòng) hay nghề (67 dòng) |
| `key` | varchar(255) | | | Chữ đã chuẩn hóa, ví dụ `computer science` |
| `raw_example` | varchar(255) | có | | Một chữ gốc ví dụ |
| `cip_code` | varchar(7) | có | FK → `cip_programs.code` | Mã ngành ra được, ví dụ `11.0701` |
| `onet_code` | varchar(10) | có | FK → `onet_occupations.code` | Mã nghề ra được |
| `soc_major` | varchar(7) | có | FK → `soc_major_groups.code` | Nhóm nghề ra được |
| `method` | varchar(20) | | | Nguồn của dòng tra: `notebook` (90), `quy_tac` (72) |
| `needs_review` | boolean | | mặc định false | Cần người xem lại (hiện 0 dòng) |
| `n_learners` | integer | | mặc định 0 | Số người học của bộ dữ liệu dùng chữ này |

### 2.4 Mô hình gợi ý

Khái niệm vector, cách lưu và ví dụ: mục 5. Đọc / ghi và vòng đời: mục 6.

| Bảng | Dòng | Dung lượng | Vai trò |
|---|---:|---:|---|
| `rec_model_versions` | 1 | 0,2 MB | Phiên bản mô hình: tham số, từ điển BM25, 54 ô × 2 họ, công thức, kết quả đánh giá. Chỉ một bản `is_active` |
| `course_chunks` | 1.504 | 10,3 MB | Văn bản 6 chunk của 278 khóa cùng vector BGE-M3 và vector BM25 của từng chunk |
| `learner_profile_chunks` | 17.952 | 105,1 MB | Văn bản chunk hồ sơ của 14.216 người cùng vector BGE-M3 |
| `data_versions` | 1 | – | Số phiên bản của `interactions`, do trigger tăng (từ 25/12/2026) |

**`rec_model_versions`**: một dòng = một phiên bản mô hình

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | Hiện là 19 |
| `version` | varchar(60) | | UNIQUE | `hybrid-lambda-20261225-141451` |
| `method` | varchar(120) | | | `Công thức λ (mục 3b)` |
| `embedding_model` | varchar(100) | | | Mô hình mã hóa của mọi cột `embedding`: `BAAI/bge-m3` |
| `embedding_dim` | integer | | CHECK `= 1024` | Số chiều vector; khớp kiểu `vector(1024)` của các cột `embedding` |
| `bm25_k1`, `bm25_b` | double precision | | | 0,9 và 0,75 (chọn trên tập val) |
| `vocab_size` | integer | | CHECK `= cardinality(vocab)` | 17.041 thuật ngữ = số chiều của `course_chunks.bm25` |
| `vocab` | text[] | | | Từ điển BM25. Phần tử thứ j (đếm từ 1 trong SQL) là thuật ngữ ở chiều j của `sparsevec`, ví dụ `vocab[472] = 'advanced'`. 128 KB |
| `features` | jsonb | | | `{"lexical": [54 ô], "semantic": [54 ô]}` theo đúng thứ tự cột `f0…f53` của XGBoost. Mỗi ô: `side` (`course` / `profile`), `q` (chunk truy vấn), `d` (chunk khóa ứng viên), `agg` (`tong` / `max`, NULL với ô hồ sơ), `importance` (total gain, tổng một họ = 1). Ví dụ `{"side": "course", "q": "title", "d": "title", "agg": "tong", "importance": 0.0203}` |
| `tokenizer` | jsonb | | | Tham số tách từ: `{"stop_words": "english", "ngram_range": [1, 2], "min_df": 2, "max_df": 0.5}` |
| `config` | jsonb | | | 17 khóa, gồm `formula` (μ = 100, β = 0,5, λmax = 0,55), `content` (2 XGBoost), `pair_fill` (giá trị điền ô thiếu chunk), `markov`, `catalog`, `course_chunks`, `profile_chunks`, `semantic_model`… |
| `metrics` | jsonb | | | 8 khóa: `methods` (val / test từng phương pháp), `paired` (so cặp, KTC 95%), `groups`, `protocol`, `bm25`, `content`, `formula`, `minutes` |
| `artifact_dir` | varchar(300) | | | Thư mục file mô hình: `hybrid\hybrid-lambda-20261225-141451` (chứa `xgb_lexical.json`, `xgb_semantic.json`) |
| `artifact_sha256` | jsonb | | | sha256 của từng file artifact. Engine kiểm trước khi nạp |
| `is_active` | boolean | | mặc định false; chỉ mục duy nhất `ux_rec_model_active … WHERE is_active` | Chỉ một phiên bản phục vụ tại một thời điểm |
| `created_at` | timestamp | | mặc định `now()` | 2026-12-25 07:14:52 UTC |

**`course_chunks`**: văn bản và hai vector của mỗi chunk khóa học

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ (khóa 48, chunk `title`) |
|---|---|---|---|---|
| `id` | integer | | PK, tự tăng | 265 |
| `course_id` | integer | | FK → `courses.id` (CASCADE); UNIQUE (`course_id`, `chunk_key`) | 48 |
| `chunk_key` | varchar(12) | | CHECK 6 giá trị; chỉ mục `ix_course_chunks_key` | `title` 278, `description` 278, `syllabus` 278, `skills` 278, `learn` 217, `prereq` 175 |
| `content` | text | | CHECK độ dài > 0 | Chỉ **giá trị** của trường, không ghép tên trường; danh sách `a; b` đổi thành `a, b`. Ví dụ *Excel Skills for Business: Advanced* |
| `n_chars` | integer | | | Số ký tự, ví dụ 35 |
| `content_sha1` | varchar(40) | | | sha1 (hex) của `content`: khóa của bộ đệm mã hóa `artifacts/cache/bge_m3_chunks.npz` (văn bản không đổi thì không mã hóa lại). Ví dụ `4dc55377b5…` |
| `embedding` | vector(1024) | có | | Vector BGE-M3, chuẩn hóa L2. NULL = chưa mã hóa (engine từ chối nạp) |
| `bm25` | sparsevec | có | trigger `trg_course_chunk_bm25_dim`: số chiều = `vocab_size` của phiên bản đang hoạt động | Trọng số BM25 của từng thuật ngữ có trong chunk, ví dụ `{472:3.509,2025:3.297,…}/17041` |
| `bm25_doc_len` | double precision | có | CHECK `(bm25 IS NULL) = (bm25_doc_len IS NULL)` | Số lần xuất hiện của các thuật ngữ trong từ điển = độ dài `dl` trong công thức BM25, ví dụ 7 |

**`learner_profile_chunks`**: văn bản và vector của mỗi chunk hồ sơ

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ (người 1068, chunk `career`) |
|---|---|---|---|---|
| `user_id` | integer | | PK, FK → `users.id` (CASCADE) | 1068 |
| `chunk_key` | varchar(12) | | PK; CHECK `field`, `career`, `interests`, `field_2`…`field_5`, `career_2`…`career_5` | `interests` 13.445, `field` 2.294, `career` 2.213 dòng |
| `content` | text | | CHECK độ dài > 0 | Văn bản đưa vào mô hình, **không phải** chữ người học gõ (mục 6.3), ví dụ *Develop and implement a set of techniques or analytics applications…* |
| `content_sha1` | varchar(40) | | | sha1 của `content`; lưu hồ sơ chỉ mã hóa lại chunk có sha1 đổi |
| `source` | varchar(60) | | | Văn bản lấy từ đâu: `onet_occupations.description`, `cip_programs.definition`, `learner_profiles.interests` |
| `embedding` | vector(1024) | có | | Vector BGE-M3, cùng không gian với vector khóa học. NULL = văn bản vừa đổi, chờ mã hóa |
| `updated_at` | timestamp | | mặc định `now()`, tự cập nhật | Lần cuối văn bản hoặc vector đổi; trang hồ sơ hiện là "vector cập nhật lúc" |

**`data_versions`**: bộ đếm thay đổi dữ liệu

| Cột | Kiểu | NULL | Ràng buộc / mặc định | Ý nghĩa · ví dụ |
|---|---|---|---|---|
| `name` | varchar(40) | | PK | Tên bảng được theo dõi, hiện chỉ có `interactions` |
| `version` | bigint | | mặc định 0 | Tăng 1 sau mỗi câu lệnh làm đổi bảng, ví dụ 33 |
| `updated_at` | timestamp | | mặc định `now()` | Lần tăng gần nhất |

### 2.5 Dữ liệu tính khi đọc (không lưu)

| Dữ liệu | Cách tính |
|---|---|
| Knowledge & Skills | Hợp `skills_text` của các khóa `completed`: tách theo `;`, chuẩn hóa nhãn, gộp nhãn trùng (không phân biệt hoa thường), đếm số khóa cung cấp mỗi kỹ năng |
| Câu tóm tắt hồ sơ (`profile_text`) | Ghép ngành, sở thích, mục tiêu nghề (`recsys.components.profile_text`) |
| Trạng thái vector hồ sơ (`has_vector`, `vector_updated_at`) | `learner_profile_chunks.embedding IS NOT NULL` và `updated_at` |
| Ma trận Markov, độ phổ biến | Đếm từ `interactions` khi backend nạp engine và mỗi khi `data_versions.version` đổi |
| Số lần được gợi ý, số lượt học của khóa (trang Admin) | `count(*)` trên `recommendation_items`, `interactions` theo `course_id` (có chỉ mục) |

## 3. Ràng buộc toàn vẹn

| Loại | Ràng buộc |
|---|---|
| Khóa ngoại | Mọi quan hệ ở mục 1. Bảng con của `users`, `courses`, `learner_profiles`, `recommendation_runs`, `onet_occupations` dùng `ON DELETE CASCADE`. Riêng `interactions.course_id`, `saved_courses.course_id`, `recommendation_items.course_id`, `activity_logs.course_id` không cascade: không xóa được khóa đã có lịch sử |
| Duy nhất | `users.email`; `courses.course_key`, `slug`, `vector_index`; (user, course) của `interactions`; (course, chunk_key) của `course_chunks`; `rec_model_versions.version`; một phiên bản `is_active` (chỉ mục duy nhất có điều kiện); (user, mã) của `learner_profile_extras`; (kind, key) của `taxonomy_aliases`; (onet_code, title) của `onet_alt_titles` |
| CHECK – giá trị liệt kê (9) | `users.role`; `interactions.status`, `source`, `dataset_split`; `course_tags.kind`; `course_chunks.chunk_key` (6 giá trị); `learner_profile_chunks.chunk_key` (11 giá trị); `learner_profile_extras.kind`; `taxonomy_aliases.kind` |
| CHECK – miền giá trị (2) | `interactions.rating` 0–5; `learner_profile_extras.position` 2–5 |
| CHECK – hồ sơ (6) | Mã CIP đúng định dạng; tên ngành / nghề luôn đi kèm mã; nhóm SOC khớp mã nghề; nhóm SOC chỉ có khi có mã nghề (`ck_profile_*`); lựa chọn bổ sung có đúng một loại mã (`ck_profile_extra_code`) |
| CHECK – nội dung (2) | Chunk khóa / hồ sơ không rỗng (`ck_course_chunk_nonempty`, `ck_profile_chunk_nonempty`) |
| CHECK – mô hình (3) | `ck_rec_model_vocab_size`: `cardinality(vocab) = vocab_size`; `ck_rec_model_embedding_dim`: `embedding_dim = 1024`; `ck_course_chunk_bm25`: `bm25` và `bm25_doc_len` cùng có hoặc cùng NULL |
| Kiểu dữ liệu | Cột `embedding vector(1024)`: pgvector từ chối vector khác 1.024 chiều ngay khi ghi |
| Trigger (2) | `trg_course_chunk_bm25_dim`, `trg_interactions_version` (dưới) |

Tổng cộng 22 ràng buộc CHECK. Hai trigger định nghĩa ở `app/db/ddl_extras.py`:

```sql
-- 1) Vector BM25 phải đúng số chiều từ điển của phiên bản đang hoạt động (ràng buộc liên bảng, CHECK không làm được)
CREATE FUNCTION check_bm25_dim() RETURNS trigger AS $$
DECLARE v integer;
BEGIN
    IF NEW.bm25 IS NULL THEN RETURN NEW; END IF;
    SELECT vocab_size INTO v FROM rec_model_versions WHERE is_active;
    IF v IS NOT NULL AND (NEW.bm25::text ~ ('/' || v || '$')) IS NOT TRUE THEN      -- '{j:w,…}/N' → N = số chiều
        RAISE EXCEPTION 'course_chunks.bm25 không khớp vocab_size % của phiên bản đang hoạt động', v;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER trg_course_chunk_bm25_dim BEFORE INSERT OR UPDATE OF bm25 ON course_chunks
    FOR EACH ROW EXECUTE FUNCTION check_bm25_dim();

-- 2) Tăng số phiên bản của interactions sau mỗi CÂU LỆNH ghi (kể cả COPY hàng loạt, TRUNCATE)
CREATE FUNCTION bump_data_version() RETURNS trigger AS $$
BEGIN
    UPDATE data_versions SET version = version + 1, updated_at = timezone('UTC', now()) WHERE name = TG_TABLE_NAME;
    RETURN NULL;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER trg_interactions_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON interactions
    FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version();
```

Test kiểm các ràng buộc: `tests/test_hybrid.py::test_dimension_checks_reject_wrong_vector` (ghi vector 3 chiều vào
`embedding`, sparsevec 5 chiều vào `bm25` → bị từ chối), `test_interactions_version_trigger_is_transactional`,
`tests/test_api.py::test_schema_is_lean_and_constrained` (đúng 19 bảng, không còn bảng cũ, đủ CHECK, cột `vector(1024)`).

## 4. Chỉ mục

PostgreSQL không tự tạo chỉ mục cho khóa ngoại, nên mọi cột khóa ngoại đều có chỉ mục (khai báo trong `models.py`,
`FK_INDEXES`). Tổng 52 chỉ mục, gồm 19 khóa chính.

| Chỉ mục | Phục vụ |
|---|---|
| `uq_interaction_user_course`, `ix_interactions_course` | Lịch sử của một người; đếm lượt học theo khóa |
| `ix_courses_level`, `ix_courses_series` | Lọc theo cấp độ; tra khóa cùng chuỗi (luật chuỗi) |
| `ix_course_tags_kind_name` | Lọc khóa theo kỹ năng / lĩnh vực; bảng đếm facets |
| `uq_course_chunk`, `ix_course_chunks_key` | Mỗi khóa một chunk mỗi loại; nạp chunk theo loại |
| `learner_profile_chunks_pkey` | Đọc chunk và vector hồ sơ của **một** người mỗi request |
| `ux_rec_model_active` | Duy nhất có điều kiện `WHERE is_active`: tìm phiên bản đang phục vụ, chặn hai bản cùng hoạt động |
| `ix_onet_alt_titles_key`, `uq_taxonomy_alias` | Tra ngành / nghề theo chữ |
| `ix_activity_user_time`, `ix_activity_type_time`, `ix_recruns_user_time` | Nhật ký, lịch sử gợi ý theo thời gian |
| `ix_recitems_course`, `ix_saved_courses_course`, `ix_activity_logs_course` | Khóa ngoại tới `courses`; đếm "số lần được gợi ý" |
| `ix_learner_profiles_cip`, `_onet`, `_soc_major`, `ix_taxonomy_aliases_*`, `ix_onet_occupations_major` | Khóa ngoại tới danh mục chuẩn |

**Không dùng chỉ mục ANN (HNSW / IVFFlat) cho vector:**

- Engine nạp toàn bộ vector khóa học vào RAM một lần và tính cosine **chính xác** cho mọi khóa bằng NumPy; không có truy vấn
  láng giềng gần nào chạy trong PostgreSQL khi gợi ý.
- Ô tìm ngành / nghề chỉ khớp chữ trong bộ nhớ, không truy vấn vector (bỏ gợi ý gần nghĩa 26/12/2026).
- Chỉ mục HNSW cũ (152 MB) chưa từng được dùng và đã gỡ ngày 17/12/2026. Test lược đồ kiểm tra không còn chỉ mục HNSW.

## 5. Vector: khái niệm, cách lưu và cách dùng

Mục này trả lời ba câu hỏi theo thứ tự:

1. **Vector là gì, vì sao hệ thống cần nó?** (5.1–5.4)
2. **Vector được lưu ở đâu, dạng gì?** (5.5–5.7)
3. **Từ các vector đã lưu, hệ thống tính ra điểm gợi ý thế nào?** (5.8)

Xuyên suốt mục là một ví dụ có thật trong DB: **người học 1068** và **khóa 48** *Excel Skills for Business: Advanced*.
Số liệu đo ngày 25/12/2026 trên phiên bản `hybrid-lambda-20261225-141451`.

### 5.1 Vì sao cần vector

Để gợi ý, hệ thống phải trả lời liên tục các câu hỏi dạng: *"Khóa X giống khóa người này vừa học đến mức nào?"*, *"Khóa X hợp
với nghề Data Scientist đến mức nào?"*. Máy tính không so được hai đoạn văn bản trực tiếp. Nó cần đổi mỗi đoạn thành
**một dãy số** (vector), rồi dùng một công thức so hai dãy số ra **một con số** đo độ giống.

Hệ thống có ba loại dữ liệu, mỗi loại cần một cách biểu diễn khác nhau:

| Dữ liệu | Câu hỏi cần trả lời | Cách biểu diễn | Lưu vector trong DB? |
|---|---|---|---|
| **Khóa học** (tên, kỹ năng, mô tả…) | Khóa này nói về gì, giống khóa khác đến đâu? | Vector từ vựng BM25 **và** vector ngữ nghĩa BGE-M3 | Có, cả hai, ở `course_chunks` |
| **Hồ sơ** (ngành, nghề, sở thích) | Người này muốn học về gì? | Vector ngữ nghĩa BGE-M3 | Có, BGE-M3 ở `learner_profile_chunks` (BM25 tính lúc chạy, 5.9) |
| **Lịch sử học** | Người này đã học gì, theo thứ tự nào? Người khác học gì tiếp sau đó? | Dòng dữ liệu bình thường, đếm lúc chạy | **Không** (5.7) |

### 5.2 Cách 1 – Vector từ vựng (BM25): so bằng từ chung

**Ý tưởng:** hai văn bản càng có nhiều **từ chung**, và từ chung càng **hiếm**, thì càng giống nhau.

**Bước 1. Tách thành thuật ngữ.** Viết thường, bỏ từ dừng (the, for, of…), lấy từng từ đơn và từng cặp từ đứng liền nhau.

```
"Excel Skills for Business: Advanced"
  → bỏ "for" → excel, skills, business, advanced
  → cặp từ   → excel skills, skills business, business advanced
  → 7 thuật ngữ
```

**Bước 2. Tra từ điển.** Từ điển của phiên bản (`rec_model_versions.vocab`) có 17.041 thuật ngữ. Vector của một đoạn văn có
17.041 ô, mỗi ô ứng với một thuật ngữ. Ô của thuật ngữ có trong văn bản mang một trọng số; mọi ô còn lại bằng 0.

**Bước 3. Tính trọng số BM25** cho từng thuật ngữ có mặt. Trọng số lớn khi:

| Yếu tố | Ý nghĩa | Ví dụ trong tên khóa 48 |
|---|---|---|
| Thuật ngữ **hiếm** (idf) | Từ ít khóa dùng mang nhiều thông tin hơn | "skills" có trong 11 / 278 tên khóa → 3,21. "business advanced" chỉ có trong 2 tên → 4,74 |
| Xuất hiện **nhiều lần** (tf) | Lặp lại thì tăng, nhưng có trần (k1 = 0,9) | Tên khóa ngắn, mỗi thuật ngữ xuất hiện 1 lần |
| Đoạn văn **ngắn** (b) | Cùng một từ, đoạn ngắn hơn thì từ đó chiếm tỷ trọng lớn hơn (b = 0,75) | "business" nặng 3,30 trong tên "Advanced" (7 thuật ngữ) nhưng chỉ 3,00 trong tên "Intermediate II" (9 thuật ngữ) |

Công thức: `idf(t) · tf · (k1 + 1) / (tf + k1 · (1 − b + b · dl / avgdl))`, với idf và độ dài trung bình `avgdl` tính **riêng
cho từng loại chunk**.

**Bước 4. So hai văn bản.** Văn bản đóng vai **câu hỏi** (khóa đã học, hoặc hồ sơ) chỉ cần biết *có* thuật ngữ nào, nên
dùng vector **nhị phân** (có = 1, không = 0). Văn bản đóng vai **tài liệu** (khóa ứng viên) dùng vector **trọng số**.
Điểm = tổng trọng số của tài liệu tại các thuật ngữ mà câu hỏi cũng có.

Ví dụ: người học đã học "Excel Skills for Business: **Intermediate II**", hệ thống so với tên khóa 48 "Excel Skills for
Business: **Advanced**":

| Thuật ngữ | Câu hỏi: tên "Intermediate II" (nhị phân) | Tài liệu: tên "Advanced" (trọng số) | Được cộng |
|---|:---:|---:|---:|
| excel | 1 | 3,779 | 3,779 |
| skills | 1 | 3,206 | 3,206 |
| business | 1 | 3,297 | 3,297 |
| excel skills | 1 | 4,149 | 4,149 |
| skills business | 1 | 4,149 | 4,149 |
| advanced | 0 | 3,509 | – |
| business advanced | 0 | 4,740 | – |
| intermediate, ii, intermediate ii, business intermediate | 1 | 0 | – |
| **Điểm BM25** | | | **18,579** |

**Điểm mạnh:** chính xác khi hai văn bản dùng cùng từ, và giải thích được ngay ("chung các từ excel, skills…").
**Điểm yếu:** không hiểu nghĩa. "Microsoft SQL for Beginners" cũng là công cụ xử lý dữ liệu như Excel nhưng không chung từ
nào với tên khóa 48, nên điểm BM25 = 0. Ngược lại "Writing for Business Advanced" chung "business", "advanced",
"business advanced" nên được 11,546 dù nói về kỹ năng viết.

### 5.3 Cách 2 – Vector ngữ nghĩa (BGE-M3): so bằng nghĩa

**Ý tưởng:** một mô hình ngôn ngữ đã học từ rất nhiều văn bản (BGE-M3) đọc cả đoạn văn và trả về **1.024 số**. Có thể hình
dung 1.024 số này là **tọa độ của đoạn văn trên một "bản đồ nghĩa"**: các đoạn cùng chủ đề nằm gần nhau, dù dùng từ khác
nhau. Từng số riêng lẻ không đọc được nghĩa; chỉ vị trí tương đối giữa các vector là có ý nghĩa.

```
"Excel Skills for Business: Advanced"  →  BGE-M3  →  [-0.02945, 0.01056, -0.03898, 0.00037, … ]  (1.024 số)
```

**So hai vector bằng cosine:** đo góc giữa hai vector, từ −1 đến 1; càng gần 1 càng giống nghĩa. Mọi vector đã chuẩn hóa độ
dài = 1, nên cosine chỉ là tích vô hướng (tổng 1.024 phép nhân), trong SQL là `1 − (a <=> b)`.

So tên khóa 48 với tên một số khóa khác trong danh mục 278 khóa:

| Khóa | Cosine (BGE-M3) | Điểm BM25 | Nhận xét |
|---|---:|---:|---|
| Excel Skills for Business: Intermediate II | 0,879 | 18,579 | Cùng chuỗi, cùng chủ đề: cả hai cách đều thấy giống |
| Writing for Business Advanced | 0,716 | 11,546 | Chung từ nhưng khác chủ đề: BM25 đánh giá cao hơn thực tế |
| Microsoft SQL for Beginners | 0,658 | 0 | Không chung từ nhưng cùng mảng công cụ dữ liệu: **chỉ BGE-M3 thấy** |
| Data Science Math Skills | 0,607 | 3,206 | Chỉ chung "skills", nghĩa liên quan vừa phải |
| Community Awareness: What is a Socially Just University | 0,296 | 0 | Khác chủ đề: cả hai cách đều thấy xa |

**Hai cách bổ sung cho nhau,** vì vậy hệ thống dùng cả hai:

| | Vector từ vựng (BM25) | Vector ngữ nghĩa (BGE-M3) |
|---|---|---|
| Mỗi ô của vector là | Một thuật ngữ cụ thể, đọc được tên | Một đặc trưng nghĩa, không đọc được tên |
| Số ô | 17.041, hầu hết bằng 0 (**vector thưa**) | 1.024, đều khác 0 (**vector dày**) |
| Lưu trong DB | Chỉ các cặp (vị trí, giá trị) khác 0: `course_chunks.bm25 sparsevec` | Đủ 1.024 số: `course_chunks.embedding vector(1024)` |
| So hai đoạn bằng | Tổng trọng số của thuật ngữ chung | Cosine |
| Mạnh khi | Hai đoạn dùng đúng cùng từ | Hai đoạn cùng nghĩa nhưng khác từ |
| Yếu khi | Đồng nghĩa, diễn đạt khác | Cần phân biệt chi tiết chính xác (tên công cụ, phiên bản) |

### 5.4 Vì sao chia văn bản thành chunk

Một khóa gồm nhiều trường rất khác nhau: tên khóa 48 dài 35 ký tự, còn giáo trình dài 4.724 ký tự. Gộp tất cả thành một
vector thì phần dài lấn át phần ngắn, và không còn biết sự giống nhau đến từ đâu. Vì vậy mỗi trường là một **chunk** có vector
riêng:

| Chunk của khóa (`course_chunks.chunk_key`) | Nội dung | Chunk của hồ sơ (`learner_profile_chunks.chunk_key`) | Nội dung |
|---|---|---|---|
| `title` | Tên khóa | `field` | Định nghĩa ngành CIP |
| `skills` | Kỹ năng đạt được | `career` | Mô tả nghề O\*NET |
| `learn` | Mục tiêu học tập | `interests` | Sở thích |
| `prereq` | Yêu cầu đầu vào | `field_2…5`, `career_2…5` | Ngành / nghề bổ sung |
| `description` | Mô tả | | |
| `syllabus` | Nội dung chương trình | | |

Khi so, hệ thống so **từng cặp chunk**, mỗi cặp là một **ô**:

- **36 ô lịch sử** = 6 chunk của khóa đã học × 6 chunk của khóa ứng viên, ví dụ ô `title → title`.
- **18 ô hồ sơ** = 3 chunk hồ sơ × 6 chunk của khóa ứng viên, ví dụ ô `career → skills`: mô tả nghề so với kỹ năng khóa dạy.

Mỗi họ (BM25, BGE-M3) có đủ 54 ô. Danh sách 54 ô và thứ tự của chúng nằm ở `rec_model_versions.features`; mô hình XGBoost
của mỗi họ tự học ô nào quan trọng.

### 5.5 Lưu vector khóa học: một dòng `course_chunks` = văn bản + 2 vector

Khóa 48 có đủ 6 chunk, tức 6 dòng. Mỗi dòng chứa văn bản **và** cả hai vector của văn bản đó:

| `id` | `chunk_key` | `n_chars` | `content_sha1` | `embedding` | `bm25` | `bm25_doc_len` |
|---:|---|---:|---|---|---:|---:|
| 265 | `title` | 35 | `4dc55377b5…` | 1.024 số (4.100 B) | 69 B | 7 |
| 266 | `skills` | 343 | `f52b750090…` | 1.024 số (4.100 B) | 448 B | 68 |
| 267 | `learn` | 325 | `7edbeee138…` | 1.024 số (4.100 B) | 504 B | 67 |
| 268 | `prereq` | 262 | `8cd4c1d356…` | 1.024 số (4.100 B) | 400 B | 57 |
| 269 | `description` | 1.012 | `90245a4cde…` | 1.024 số (4.100 B) | 1.052 B | 157 |
| 270 | `syllabus` | 4.724 | `8158c814cc…` | 1.024 số (4.100 B) | 2.508 B | 627 |

**Đọc cột `bm25`** của chunk `title`:

```
{472:3.5094528,2025:3.2970355,2026:4.739646,5760:3.7791235,5773:4.1487765,13920:3.2055867,13926:4.1487765}/17041
```

Dạng `{vị trí:trọng số, …}/tổng số chiều`. Chỉ 7 ô khác 0 được ghi; 17.034 ô còn lại bằng 0 và không tốn chỗ. Vị trí trong
chuỗi văn bản đếm từ 1, **trùng với chỉ số mảng của PostgreSQL** (cũng đếm từ 1), nên tra thẳng `vocab[vị trí]`:

| Vị trí | `vocab[vị trí]` | Trọng số BM25 |
|---:|---|---:|
| 472 | advanced | 3,509 |
| 2.025 | business | 3,297 |
| 2.026 | business advanced | 4,740 |
| 5.760 | excel | 3,779 |
| 5.773 | excel skills | 4,149 |
| 13.920 | skills | 3,206 |
| 13.926 | skills business | 4,149 |

```sql
-- Giải mã vector BM25 của tên khóa 48 thành (thuật ngữ, trọng số)
SELECT v.vocab[split_part(kv, ':', 1)::int] AS term, split_part(kv, ':', 2)::float AS weight
FROM course_chunks c, rec_model_versions v,
     unnest(string_to_array(trim(both '{}' from split_part(c.bm25::text, '/', 1)), ',')) AS kv
WHERE c.course_id = 48 AND c.chunk_key = 'title' AND v.is_active;
```

Trong Python, `pgvector.SparseVector` trả vị trí đếm từ 0, khớp chỉ số list `vocab` của Python, nên code dùng thẳng.

**Kích thước.** Vector BGE-M3 luôn 4.100 B (1.024 × 4 byte + đầu). Vector BM25 chỉ lưu phần khác 0: tên khóa 69 B, giáo trình
dài nhất 4,7 KB, trong khi lưu đủ 17.041 ô sẽ cần khoảng 68 KB mỗi dòng.

**Toàn danh mục:** 1.504 chunk của 278 khóa (152 khóa đủ 6 chunk, 88 khóa 5 chunk, 38 khóa 4 chunk). Khóa thiếu trường nào
(thường là `learn`, `prereq`) thì không có dòng đó.

### 5.6 Lưu vector hồ sơ người học

Hồ sơ người học 1068 trong `learner_profiles` chỉ chứa **mã**:

| Cột | Giá trị |
|---|---|
| `field_cip_code` | 30.7001 (Data Science, General) |
| `career_onet_code` | 15-2051.00 (Data Scientists) |
| `interests` | Data Analysis; Business Essentials; Math and Logic |

Mã "15-2051.00" không mang nghĩa gì với mô hình ngôn ngữ, còn tên "Data Scientists" quá ngắn. Vì vậy hệ thống lấy **đoạn mô tả
chuẩn** của danh mục làm văn bản, rồi mã hóa bằng BGE-M3. Văn bản và vector cùng nằm trong một dòng `learner_profile_chunks`:

| `chunk_key` | `source` | Độ dài | `content` (đầu đoạn) | `embedding` (đầu vector) |
|---|---|---:|---|---|
| `career` | `onet_occupations.description` | 436 | Develop and implement a set of techniques or analytics applications to transform raw data… | `[-0.03185, -0.00078, -0.01320, 0.05834, …]` |
| `field` | `cip_programs.definition` | 462 | A program that focuses on the analysis of large scale data sources… | `[-0.03771, -0.01067, -0.04025, 0.01799, …]` |
| `interests` | `learner_profiles.interests` | 50 | Data Analysis, Business Essentials, Math and Logic | `[-0.04536, 0.00637, -0.02645, -0.00532, …]` |

Cùng mô hình, cùng 1.024 chiều với vector khóa học, nên so thẳng được. Cosine giữa `career` của người 1068 và `skills` của
khóa 48 = **0,7046**:

```sql
SELECT 1 - (p.embedding <=> c.embedding) AS cosine                               -- 0.7046
FROM learner_profile_chunks p
JOIN course_chunks c ON c.course_id = 48 AND c.chunk_key = 'skills'
WHERE p.user_id = 1068 AND p.chunk_key = 'career';
```

**Khi nào vector hồ sơ được tạo lại** (`hybrid_service.sync_profile_chunks`, chạy khi lưu hồ sơ và trước mỗi lần gợi ý): hệ
thống dựng lại văn bản, so sha1 với bản đã lưu, và chỉ gọi BGE-M3 cho chunk đã đổi.

| Người học làm gì | Dòng chunk | Vector |
|---|---|---|
| Không sửa hồ sơ | Giữ nguyên | Giữ nguyên, không gọi BGE-M3 |
| Đổi nghề sang mã khác | `career` nhận mô tả nghề mới, sha1 đổi, `embedding` = NULL | Chỉ mã hóa lại `career` |
| Bỏ trống ngành | Xóa dòng `field` | Vector bị xóa cùng dòng |
| Tài khoản mới chưa điền | Không có dòng | Không có vector |

### 5.7 Lịch sử học: lưu dạng dòng, không lưu vector

Lịch sử học không phải văn bản cần hiểu nghĩa. Thông tin cần là **thứ tự** (học gì trước, gì sau) và **số đếm** (bao nhiêu
người học B ngay sau A). Mỗi lượt học chỉ là một dòng của `interactions`; học thêm một khóa là thêm một dòng, không phải mã
hóa lại gì.

Các dòng của người 1068:

| `id` | `course_id` | `vector_index` | Khóa | `interaction_date` | `status` |
|---:|---:|---:|---|---|---|
| 2689 | 131 | 130 | Data Science Math Skills | 2020-07-18 | `completed` |
| 2690 | 46 | 45 | Excel Skills for Business: Intermediate I | 2020-09-27 | `completed` |
| 48974 | 47 | 46 | Excel Skills for Business: Intermediate II | 2020-10-08 | `completed` |
| 63211 | 16 | 15 | Foundations: Data, Data, Everywhere | 2024-06-08 | `not_learned` (bỏ qua) |

Mỗi lần gợi ý, engine dựng **hai cấu trúc** từ các dòng này, chỉ trong bộ nhớ:

**(a) Trọng số gần đây *w* của người này.** Sắp các khóa `completed` theo ngày; khóa gần nhất nặng nhất, mỗi khóa lùi về
trước nhẹ đi một nửa:

| Thứ tự từ gần nhất (k) | Khóa | w = 0,5^k |
|---:|---|---:|
| 0 | Excel Intermediate II | 1 |
| 1 | Excel Intermediate I | 0,5 |
| 2 | Data Science Math Skills | 0,25 |

**(b) Ma trận Markov *M* của toàn hệ thống.** Với mọi người học, hai khóa `completed` **liền nhau** trong lịch sử tạo một
**lượt chuyển** A → B; M[A, B] = số lượt chuyển từ A sang B. Người 1068 góp 2 lượt: Data Science Math Skills → Intermediate I
→ Intermediate II.

| Số liệu (25/12/2026) | Giá trị |
|---|---:|
| Dòng `completed` dùng để đếm | 97.719 |
| Kích thước M | 278 × 278 |
| Ô khác 0 | 13.718 |
| Tổng lượt chuyển | 77.174 |

Ví dụ hàng "Excel Intermediate II": có 664 lượt học tiếp sau khóa này, trong đó **338 lượt** học tiếp khóa 48. Xác suất học
khóa 48 ngay sau Intermediate II là P = 338 / 664 = **50,9%**.

*M* không được lưu: engine đếm lại từ `interactions` khi khởi động và mỗi khi `data_versions.version` đổi (mục 8).

### 5.8 Ví dụ trọn vẹn: từ DB đến điểm 0,6507 của khóa 48

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG2[" "]
    direction TB
    S1["Bước 1. Nạp vào RAM, một lần<br/>course_chunks.embedding, .bm25<br/>+ rec_model_versions.vocab, .features"]
    S2["Bước 2. Mỗi request<br/>đọc vector hồ sơ, dựng w và M từ interactions"]
    S3["Bước 3. Tính 54 ô × 2 họ<br/>cho mọi khóa chưa học"]
    S4["Bước 4. XGBoost<br/>54 ô → 1 điểm BM25, 1 điểm BGE-M3"]
    S5["Bước 5. Markov<br/>từ w và M"]
    S6["Bước 6. Chuẩn hóa z<br/>trên 275 khóa chưa học"]
    S7["Bước 7. Công thức λ<br/>→ điểm cuối, xếp hạng"]
    S1 --> S2 --> S3 --> S4 --> S6
    S2 --> S5 --> S6
    S6 --> S7
  end
  style BG2 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

**Bước 1. Nạp vào bộ nhớ** (`hybrid_service.load_bundle`, một lần khi khởi động hoặc khi đổi phiên bản). Một truy vấn đọc
1.504 dòng `course_chunks`; mỗi vector được xếp vào hàng `vector_index` của khóa (khóa 48 ở hàng 47):

| Cấu trúc | Kích thước | Lấy từ |
|---|---|---|
| `E[title]` … `E[syllabus]` | 6 ma trận 278 × 1.024 | `course_chunks.embedding` |
| `D[title]` … `D[syllabus]` | 6 ma trận thưa 278 × 17.041 (trọng số) | `course_chunks.bm25` |
| `Q[title]` … `Q[syllabus]` | Như `D`, mọi giá trị khác 0 đổi thành 1 (nhị phân) | Tính từ `D` |
| `HAS[k]` | Khóa có chunk k hay không | Có dòng trong `course_chunks` hay không |
| Bộ tách từ, 54 ô mỗi họ | | `rec_model_versions.vocab`, `.tokenizer`, `.features` |

**Bước 2. Đọc dữ liệu của người học:** 3 vector hồ sơ (5.6), trọng số *w* và ma trận *M* (5.7).

**Bước 3. Tính các ô.** Hai ô tiêu biểu của khóa 48:

*Ô lịch sử `title → title`* (cách gộp `tong`): so tên từng khóa đã học với tên khóa 48, rồi cộng theo trọng số *w*:

| Khóa đã học | w | BM25 | w × BM25 | Cosine | w × Cosine |
|---|---:|---:|---:|---:|---:|
| Excel Intermediate II | 1 | 18,579 | 18,579 | 0,879 | 0,879 |
| Excel Intermediate I | 0,5 | 18,579 | 9,290 | 0,879 | 0,439 |
| Data Science Math Skills | 0,25 | 3,206 | 0,801 | 0,607 | 0,152 |
| **Giá trị ô** | | | **28,670** | | **1,470** |

*Ô hồ sơ `career → skills`:* so mô tả nghề Data Scientists với kỹ năng của khóa 48: BM25 = 13,247; cosine = 0,7046.

Mỗi ô sau đó được chuẩn hóa z trên 275 khóa chưa học, để XGBoost so được các ô có thang đo khác nhau (chặn ở ±10):

| Ô | Giá trị khóa 48 | Trung bình | Độ lệch chuẩn | z của khóa 48 |
|---|---:|---:|---:|---:|
| BM25 `title → title` | 28,670 | 0,632 | 2,771 | 10,0 (chặn) |
| BGE-M3 `title → title` | 1,470 | 0,814 | 0,121 | 5,44 |
| BM25 `career → skills` | 13,247 | 4,445 | 5,336 | 1,65 |
| BGE-M3 `career → skills` | 0,705 | 0,567 | 0,084 | 1,65 |

**Bước 4–6. Ba thành phần và chuẩn hóa z.** XGBoost của mỗi họ đọc 54 ô và cho một điểm; Markov tính từ *w* và *M*. Mỗi điểm
được chuẩn hóa z trên 275 khóa chưa học: z = (điểm − trung bình) / độ lệch chuẩn.

| Thành phần | Điểm thô khóa 48 | Trung bình | Độ lệch chuẩn | z | z hiển thị (× 0,0617) | Hạng |
|---|---:|---:|---:|---:|---:|---:|
| Markov: 1 × 338/664 + 0,5 × 91/859 + 0,25 × 0/209 | 0,5620 | 0,0050 | 0,0344 | 16,18 | **0,998** | 1 |
| BM25 (XGBoost) | 3,2220 | −3,8124 | 1,3309 | 5,29 | **0,326** | 1 |
| BGE-M3 (XGBoost) | 2,3634 | −3,7949 | 1,4368 | 4,29 | **0,264** | 1 |

Trên nhánh này, cả ba z được nhân cùng hệ số 0,998 / max|z| (max|z| = 16,18, chính là z Markov của khóa 48) để điểm nằm trong
khoảng (−1, 1). Hệ số dương chung không đổi thứ tự xếp hạng.

**Bước 7. Công thức λ** (μ = 100, β = 0,5, λmax = 0,55 trong `rec_model_versions.config.formula`):

```
n_u = 1·664 + 0,5·859 + 0,25·209 = 1.145,75          (lượt học tiếp từ các khóa đã học, có trọng số w)
λ   = 0,55 · 1.145,75 / (1.145,75 + 100)  = 0,5058

điểm = λ · z_Markov + (1 − λ) · [0,5 · z_BGE-M3 + 0,5 · z_BM25]
     = 0,5058 · 0,998 + 0,4942 · [0,5 · 0,264 + 0,5 · 0,326]
     = 0,5048 + 0,1459
     = 0,6507                                          → #1 (hạng 2: Excel Skills for Business: Essentials, 0,1809)
```

Khóa 48 đứng đầu ở cả ba thành phần: nhiều người học nó ngay sau Intermediate II (Markov), và nội dung khớp cả về từ lẫn
nghĩa. Hạng ở đây là thứ tự theo điểm, trước bước lọc luật chuỗi / kỹ năng ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md)).

### 5.9 Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Vì sao lịch sử học không lưu vector? | Thông tin cần là thứ tự và số đếm, không phải nghĩa văn bản. Ma trận Markov đếm lại từ `interactions` mỗi khi bảng đổi, nên luôn khớp dữ liệu hiện tại |
| Vì sao khóa học lưu BM25 còn hồ sơ thì không? | Trọng số BM25 của khóa cần thống kê trên **toàn danh mục** (idf, độ dài trung bình), nên tính một lần khi xuất bản rồi lưu. Phía hồ sơ chỉ cần vector nhị phân "có / không có thuật ngữ", tách từ trong tích tắc lúc gợi ý |
| Vì sao vector là cột của chunk, không phải bảng riêng? | Mỗi chunk có đúng một vector BGE-M3 và một vector BM25 (một mô hình mã hóa, một phiên bản đang hoạt động): quan hệ 1–1. Đổi mô hình mã hóa thì XGBoost phải học lại trên cosine mới, tức là một phiên bản mới, nên không cần giữ vector của nhiều mô hình cùng lúc |
| Văn bản và vector có thể lệch nhau không? | Với khóa học: không, vì cả hai được ghi trong cùng một lệnh khi xuất bản (`extend_hybrid_catalog`) hoặc khi admin thêm khóa. Với hồ sơ: khi văn bản đổi, `embedding` được đặt NULL trong cùng lệnh, rồi mã hóa lại |
| Vector chiếm bao nhiêu dung lượng? | Vector khóa học: 1.504 × 4,1 KB ≈ 6,2 MB (nằm trong 8,9 MB TOAST của `course_chunks`). Vector hồ sơ: 17.952 × 4,1 KB ≈ 74 MB (trong 99,6 MB TOAST). BM25: 0,8 MB |

## 6. Lưu trữ mô hình lai: đọc, ghi, vòng đời

Mô hình lai chia khóa học và hồ sơ thành **chunk** (mỗi trường một đoạn văn bản) thay vì một vector cho cả khóa: mỗi chunk đủ
ngắn để BGE-M3 đọc hết, và XGBoost học được trường nào nên so với trường nào (54 ô). Thuật toán:
[HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md).

### 6.1 `rec_model_versions`: một phiên bản = một dòng

Mọi thứ thuộc về một lần huấn luyện nằm trong một dòng, được ghi và đọc cả khối:

| Nhóm cột | Nội dung | Ai dùng |
|---|---|---|
| Định danh | `version`, `method`, `created_at`, `is_active` | Mọi request (phiên bản đang phục vụ), `recommendation_runs.artifact_version` |
| Mã hóa | `embedding_model` = `BAAI/bge-m3`, `embedding_dim` = 1.024 | `load_bundle` kiểm số chiều ma trận `E` |
| BM25 | `bm25_k1`, `bm25_b`, `tokenizer`, `vocab_size`, `vocab` | Dựng lại bộ tách từ (`CountVectorizer` với đúng từ điển) để tách từ hồ sơ lúc gợi ý; trigger kiểm số chiều `course_chunks.bm25` |
| 54 ô × 2 họ | `features` | Thứ tự cột đầu vào của 2 XGBoost; cách gộp lịch sử (`tong` / `max`) của từng ô; câu giải thích *Why* dùng `importance` |
| Cấu hình | `config.formula` (μ, β, λmax), `config.pair_fill`, `config.content`… | Engine |
| Đánh giá | `metrics` | Trang Admin › Model, báo cáo |
| File | `artifact_dir`, `artifact_sha256` | Engine kiểm sha256 của `xgb_lexical.json`, `xgb_semantic.json` trước khi nạp |

`features` hiện có: họ BM25 35 ô lịch sử gộp `tong`, 1 ô gộp `max`, 18 ô hồ sơ; họ BGE-M3 32 ô `tong`, 4 ô `max`, 18 ô hồ sơ.
Đóng góp của một ô cho **một khóa cụ thể** là giá trị SHAP (`pred_contribs`), tính lúc phục vụ, không lưu.

Chỉ giữ **một** dòng: test lược đồ yêu cầu điều này, và vector BM25 của chunk chỉ hợp với từ điển của phiên bản đang hoạt động.

### 6.2 `course_chunks`: ai ghi, ai đọc

**Ai ghi.** Hai đường, đều trong một giao dịch:

1. **Xuất bản phiên bản** (`scripts/extend_hybrid_catalog`):
   1. Thêm dòng `rec_model_versions` mới, tắt mọi bản khác, bật bản mới (trigger BM25 so với bản **đang hoạt động** nên phải
      bật trước khi ghi chunk).
   2. Với mỗi chunk: lấy vector BGE-M3 trong bộ đệm `artifacts/cache/bge_m3_chunks.npz` theo `content_sha1`, chưa có thì mã hóa
      (cắt 2.048 token, chuẩn hóa L2); tính BM25 theo từ điển mới.
   3. `INSERT … ON CONFLICT (course_id, chunk_key) DO UPDATE` văn bản, `embedding`, `bm25`, `bm25_doc_len`.
   4. Xóa chunk không còn trong danh mục, xóa các phiên bản cũ. `COMMIT`.

   Engine không bao giờ thấy trạng thái ghi dở. Thời gian trên 278 khóa (vector đã có trong bộ đệm): khoảng 0,1 phút.
2. **Admin thêm khóa** (`catalog_admin_service`, trang Admin › Courses): mã hóa ≤ 6 chunk bằng BGE-M3, tính BM25 bằng từ
   điển và idf của phiên bản đang hoạt động (`avgdl` lấy từ trung bình `bm25_doc_len`), ghi `courses`, `course_tags`,
   `course_chunks` trong một giao dịch, rồi yêu cầu engine nạp lại.

Web không sửa văn bản chunk ở chỗ nào khác.

**Ai đọc.** `hybrid_service.load_bundle`, khi backend khởi động hoặc khi phiên bản / danh mục đổi:

1. Đọc phiên bản đang hoạt động (từ điển, 54 ô, tham số).
2. Một truy vấn `SELECT course_id, chunk_key, content, embedding, bm25 FROM course_chunks`.
3. Chép vector vào hàng `vector_index` của `E[chunk_key]` (6 ma trận 278 × 1.024 `float32`, 6,8 MB RAM) và `D[chunk_key]`
   (6 ma trận thưa CSR). Khóa thiếu chunk có hàng 0 và cờ `HAS[chunk_key] = false`; ô tương ứng nhận giá trị
   `config.pair_fill` nên khóa không bị phạt vì thiếu dữ liệu.
4. Từ chối nạp (`HybridUnavailable`) nếu có chunk thiếu `embedding` hoặc `bm25`, hoặc `bm25` sai số chiều. Hệ thống không bao
   giờ gợi ý bằng dữ liệu không đầy đủ.

Sau bước nạp, mọi phép so (54 ô) là phép nhân ma trận NumPy trong RAM; không có truy vấn vector nào tới PostgreSQL trong lúc
gợi ý.

**Thống kê theo loại chunk** (độ dài tính theo ký tự):

| `chunk_key` | Trường nguồn | Số khóa có | Ngắn nhất | Trung vị | Trung bình | Dài nhất | `bm25` TB | `bm25_doc_len` TB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `title` | Tên khóa | 278 | 11 | 43 | 43 | 91 | 69 B | 7,1 |
| `skills` | Kỹ năng đạt được | 278 | 7 | 192 | 198 | 435 | 258 B | 36,2 |
| `learn` | Mục tiêu học tập | 217 | 24 | 325 | 431 | 3.061 | 427 B | 63,9 |
| `prereq` | Yêu cầu đầu vào | 175 | 4 | 55 | 122 | 428 | 180 B | 24,5 |
| `description` | Mô tả | 278 | 137 | 1.428 | 1.401 | 4.023 | 1.035 B | 172,4 |
| `syllabus` | Giáo trình | 278 | 43 | 2.286 | 2.389 | 16.500 | 1.185 B | 276,5 |

BGE-M3 cắt ở 2.048 token, nên phần cuối của giáo trình rất dài không vào vector ngữ nghĩa; BM25 vẫn dùng toàn văn.

**Cách PostgreSQL lưu cột vector.** Mỗi vector BGE-M3 khoảng 4,1 KB, lớn hơn ngưỡng khoảng 2 KB của một dòng, nên PostgreSQL
chuyển nó sang **bảng TOAST** và để lại một con trỏ nhỏ trong bảng chính, không nén. Vì vậy `course_chunks` chỉ có 1,2 MB dữ
liệu chính, 8,9 MB nằm ở TOAST. Truy vấn chỉ đọc `course_id`, `chunk_key`, `content_sha1` (ví dụ bộ lọc, đếm) không phải đọc
vector.

**Vòng đời:**

| Sự kiện | `course_chunks` |
|---|---|
| Admin thêm khóa | Thêm ≤ 6 dòng đủ văn bản + 2 vector (mã hóa khoảng 5–6 s / khóa trên CPU) |
| Xuất bản phiên bản mới | Ghi lại `bm25` theo từ điển mới cho mọi dòng; `embedding` lấy từ bộ đệm nếu văn bản không đổi |
| Xóa khóa | `CASCADE` xóa các chunk. Khóa đã có lượt học thì không xóa được (`interactions.course_id` không cascade); dùng `is_active = false` để ẩn |

**Kiểm tra toàn vẹn (25/12/2026):** 1.504/1.504 chunk có `embedding` và `bm25`; độ dài vector trong [0,9999999; 1,0000002];
sha1 tính lại từ `content` trùng 1.504/1.504.

```sql
-- 6 chunk của khóa 48: số chiều, độ dài vector, số thuật ngữ BM25
SELECT chunk_key, n_chars, vector_dims(embedding) AS dim, round(vector_norm(embedding)::numeric, 6) AS norm,
       bm25_doc_len, pg_column_size(bm25) AS bm25_bytes
FROM course_chunks WHERE course_id = 48 ORDER BY id;

-- Điều kiện nạp của engine: phải ra 0
SELECT count(*) FROM course_chunks WHERE embedding IS NULL OR bm25 IS NULL;
```

### 6.3 `learner_profile_chunks`: ai ghi, ai đọc

Khác với khóa học, chunk hồ sơ được **web ghi trực tiếp** mỗi khi người học lưu hồ sơ. Văn bản của từng loại chunk
(`hybrid_service._chunks_of`, biến thể "mô tả thay tên" của notebook):

| `chunk_key` | `content` lấy từ | `source` | Khi không có |
|---|---|---|---|
| `field` | Định nghĩa CIP 2020 của `learner_profiles.field_cip_code` | `cip_programs.definition` (không có thì `cip_programs.title`) | Chưa chọn ngành → không có dòng |
| `career` | Mô tả nghề O\*NET của `learner_profiles.career_onet_code` | `onet_occupations.description` (không có thì `.title`) | Chưa chọn nghề → không có dòng |
| `interests` | `learner_profiles.interests`, `a; b` → `a, b` | `learner_profiles.interests` | Chưa có sở thích → không có dòng |
| `field_k`, `career_k` (k = 2…5) | Định nghĩa CIP / mô tả nghề của lựa chọn thứ k trong `learner_profile_extras` | như `field` / `career` | Không chọn thêm → không có dòng |

XGBoost học với một ngành và một nghề mỗi người. Khi có nhiều lựa chọn, mỗi ô hồ sơ của ngành (hoặc nghề) lấy **giá trị lớn
nhất theo từng khóa** trên các lựa chọn, rồi mới điền trung tính và chuẩn hóa z. Chỉ một lựa chọn thì phép tính giữ nguyên
([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §6).

**Ai ghi** (`hybrid_service.sync_profile_chunks`):

| Lúc nào | Gọi từ |
|---|---|
| Người học lưu hồ sơ (`PUT /api/me/profile`) | `profile_service.update`, ngay sau khi lưu mã CIP / O\*NET / sở thích |
| Trước mỗi lần gợi ý | `hybrid_service.build_context`; thường không làm gì vì sha1 không đổi |
| Nạp hàng loạt người học của bộ dữ liệu | `scripts.backfill_profile_chunks` (dùng bộ đệm sha1) |

Các bước của `sync_profile_chunks(user_id)`:

1. Dựng văn bản bằng một truy vấn `learner_profiles` JOIN `cip_programs`, `onet_occupations` (và `learner_profile_extras`).
2. Chunk có trong DB nhưng không còn trong hồ sơ → `DELETE` (vector đi cùng dòng).
3. Chunk mới hoặc có sha1 khác → `INSERT … ON CONFLICT (user_id, chunk_key) DO UPDATE` văn bản, sha1, `source` và đặt
   `embedding = NULL`.
4. Danh sách cần mã hóa = các chunk có `embedding IS NULL`.
5. Mã hóa cả danh sách trong **một** lần gọi BGE-M3 (khoảng 0,4 s / chunk), rồi `UPDATE … SET embedding = …` với điều kiện
   `content_sha1` vẫn là sha1 vừa mã hóa (tránh ghi vector cũ nếu có lần lưu khác chen vào).
6. `COMMIT`.

Nếu BGE-M3 chưa sẵn sàng lúc lưu hồ sơ, văn bản vẫn được lưu với `embedding = NULL`; lần gợi ý kế tiếp phát hiện và mã hóa.

**Ai đọc.** Vector hồ sơ **không** được nạp hết vào RAM. Mỗi request gợi ý chỉ đọc các dòng của đúng người đó (theo khóa
chính) trong `build_context`, rồi nhân với 6 ma trận khóa học trong RAM để ra 18 ô hồ sơ. Trang hồ sơ đọc `embedding IS NOT
NULL` và `updated_at` để hiện trạng thái vector.

**Thống kê:**

| `chunk_key` | Dòng | Văn bản khác nhau | Độ dài ký tự (ngắn nhất / TB / dài nhất) |
|---|---:|---:|---|
| `field` | 2.294 | 39 | 161 / 399 / 701 |
| `career` | 2.213 | 41 | 69 / 329 / 689 |
| `interests` | 13.445 | 1.968 | 3 / 42 / 92 |

14.216 người có ít nhất 1 chunk (11.418 người 1 chunk, 1.860 người 2 chunk, 938 người đủ 3 chunk). 6.330 hồ sơ không có chunk
nào (6.329 người của bộ dữ liệu không khai báo hồ sơ, 1 tài khoản web chưa điền): 18 ô hồ sơ bằng 0 và gợi ý chỉ dựa vào lịch
sử. Mọi chunk đều có vector; `updated_at` từ 13/12/2026 (lần chạy `backfill_profile_chunks`) đến 24/12/2026.

**Một đánh đổi cần biết: vector hồ sơ bị lặp.** Văn bản `field` và `career` lấy từ danh mục chuẩn, nên nhiều người có
**cùng** văn bản và cùng vector. Ví dụ 93 người có chung chunk `career` = mô tả nghề *Data Scientists* với người 1068. Cả bảng
chỉ có 39 + 41 + 1.968 = **2.048** văn bản khác nhau cho 17.952 vector.

| Cách lưu | Dung lượng vector | Ưu điểm | Nhược điểm |
|---|---:|---|---|
| **Hiện tại:** một vector / người / chunk | khoảng 74 MB | Đọc theo khóa chính; xóa tài khoản thì `CASCADE` dọn sạch; người này đổi hồ sơ không ảnh hưởng người khác | Lặp dữ liệu |
| Lưu theo văn bản: bảng `(content_sha1) → vector`, chunk hồ sơ chỉ trỏ tới sha1 | khoảng 8 MB | Mỗi văn bản chỉ mã hóa và lưu một lần | Thêm một bảng, cần dọn vector không còn ai dùng |

Với quy mô hiện tại, cách thứ nhất đơn giản và đủ nhanh. Khi số người học tăng mạnh, cách thứ hai là hướng tối ưu tự nhiên.

### 6.4 So sánh hai bảng chunk

| | Khóa học (`course_chunks`) | Người học (`learner_profile_chunks`) |
|---|---|---|
| Khóa | `id` + `UNIQUE (course_id, chunk_key)` | `(user_id, chunk_key)` |
| Loại chunk | 6 | 3 (+ 8 loại ngành / nghề bổ sung) |
| Vector BGE-M3 | Cột `embedding` | Cột `embedding` |
| Vector BM25 lưu sẵn | Có: cột `bm25`, theo từ điển phiên bản | Không: tách từ lúc gợi ý |
| Ai ghi | Script xuất bản; admin thêm khóa | Web khi lưu hồ sơ; `backfill_profile_chunks` |
| Mã hóa lúc nào | Trước, offline (hoặc lúc admin thêm khóa) | Lúc lưu hồ sơ, chỉ chunk đổi |
| Engine đọc | Toàn bộ, một lần khi nạp → 12 ma trận trong RAM | Vài dòng mỗi request |
| Thiếu vector | Từ chối nạp engine | Mã hóa ngay |
| Dung lượng | 1.504 dòng, 10,3 MB | 17.952 dòng, 105,1 MB |

### 6.5 Các cột vector khác

| Cột | Kiểu | Dùng cho |
|---|---|---|
| `cip_programs.vector` | `vector(1024)` | Không còn dùng: ô tìm ngành chỉ khớp chữ từ 26/12/2026 (cột giữ lại, `migrate_taxonomy` vẫn ghi) |
| `onet_occupations.vector_doc`, `vector_title` | `vector(1024)` | Không còn dùng (như trên) |
| `onet_alt_titles.vector` | `halfvec(1024)` (tùy chọn) | Không còn dùng (như trên) |

### 6.6 Truy vấn mẫu

```sql
-- 5 khóa có chunk 'learn' gần nghĩa nhất với chunk nghề của người học 1068 (quét chính xác)
SELECT c.course_id, 1 - (c.embedding <=> p.embedding) AS cosine
FROM course_chunks c
JOIN learner_profile_chunks p ON p.user_id = 1068 AND p.chunk_key = 'career'
WHERE c.chunk_key = 'learn'
ORDER BY c.embedding <=> p.embedding
LIMIT 5;


-- 54 ô của họ BM25 theo thứ tự đặc trưng XGBoost, kèm độ quan trọng
SELECT ord - 1 AS position, f->>'side' AS side, f->>'q' AS q, f->>'d' AS d, f->>'agg' AS agg,
       round((f->>'importance')::numeric, 4) AS importance
FROM rec_model_versions, jsonb_array_elements(features->'lexical') WITH ORDINALITY AS t(f, ord)
WHERE is_active ORDER BY importance DESC LIMIT 10;
```

## 7. Nguồn dữ liệu và luồng nạp

| Nguồn | Nội dung | Nạp vào |
|---|---|---|
| `data_Final_can_bang` | 20.544 người học, 278 khóa (178 Coursera + 100 Udemy), 97.719 lượt (`train` / `val` / `test`) | `users`, `learner_profiles`, `interactions`, `courses`, `course_tags` |
| CIP 2020, O\*NET-SOC 2019, SOC 2018 | Danh mục ngành / nghề | 5 bảng danh mục chuẩn |
| Notebook 3b (huấn luyện) | k1 / b, cách gộp, 2 XGBoost, μ / β / λmax chọn trên val | `rec_model_versions`, `artifacts/hybrid/<version>/` |

```
khoa_hoc.csv, train/val/test ──import_data──► courses, course_tags, users, learner_profiles, interactions
                          ──encode_bge_m3_chunks──► artifacts/cache/bge_m3_chunks.npz (bộ đệm theo sha1 văn bản)
data_Final_can_bang ──build_hybrid──► chọn tham số trên val, đo test → logs/hybrid_eval_<ts>.{pkl,json}
                    ──extend_hybrid_catalog──► MỘT giao dịch: rec_model_versions (vocab, features, is_active)
                                               + course_chunks (content, embedding, bm25) + xóa phiên bản cũ
                                               + artifacts/hybrid/<version>/xgb_{lexical,semantic}.json
learner_profiles ──backfill_profile_chunks──► learner_profile_chunks (content + embedding)
```

Thứ tự lệnh đầy đủ: [README](../README.md#xây-dựng-dữ-liệu-và-mô-hình). Cài DB mới: `python -m scripts.init_db` tạo đủ 19
bảng, ràng buộc, trigger và xuất `database/schema.sql`.

## 8. Bảo trì

**Kiểm tra hiện trạng lược đồ**

```powershell
cd backend
.venv\Scripts\python -m scripts.migrate_schema_compact status   # số bảng, dung lượng, bảng cũ còn sót
.venv\Scripts\python -m pytest tests/test_api.py -k schema      # lược đồ DB trùng models.py, đủ ràng buộc
```

**Nâng DB cũ (27 bảng) lên lược đồ 19 bảng**: `python -m scripts.migrate_schema_compact apply`. Script chép dữ liệu sang cột
mới, so số dòng trước / sau (sai thì hủy cả giao dịch), xóa bảng cũ, cài trigger mới, rồi `VACUUM FULL ANALYZE`. Sao lưu trước
khi chạy (dưới).

**Sau mỗi lần xuất bản mô hình:** không cần dọn gì. `extend_hybrid_catalog` tự xóa phiên bản cũ trong cùng giao dịch. Muốn
quay lại phiên bản trước: chạy lại `extend_hybrid_catalog --from-build logs/hybrid_eval_<ts>.pkl` của lần build đó (vector có
sẵn trong bộ đệm, khoảng 0,1 phút). Thư mục `backend/artifacts/hybrid/<phiên bản cũ>` có thể chuyển vào archive.

**Phiên bản dữ liệu `data_versions` (từ 25/12/2026).** Engine giữ ma trận Markov và độ phổ biến trong RAM. Trước mỗi lần gợi
ý, nó phải biết `interactions` đã đổi chưa. Trước đây việc này dùng `SELECT count(*), max(id), max(updated_at)` trên cả bảng:
quét tuần tự 97.722 dòng mỗi request (28,1 ms). Cách mới đọc đúng 1 dòng (0,33 ms):

- Trigger `trg_interactions_version` chạy `FOR EACH STATEMENT`: một lệnh nạp hàng loạt chỉ tăng 1 lần.
- Trigger chạy **trong cùng giao dịch** với lệnh ghi. Giao dịch rollback thì `version` cũng không đổi; engine không bao giờ
  thấy số mới khi dữ liệu chưa commit. Đây là lý do không dùng `SEQUENCE`: sequence tăng cả khi rollback.
- Mọi đường ghi đều đi qua trigger, kể cả psql, script và COPY.
- DB chưa có trigger (chưa chạy `migrate_perf_tuning`) thì `hybrid_service.interactions_stamp` tự quay về câu `count(*)` cũ.

Số đo trước / sau: [PERFORMANCE.md](PERFORMANCE.md) §11.3.

**Test lược đồ** (`tests/test_api.py::test_schema_is_lean_and_constrained`): đúng 19 bảng và trùng `models.py`; không còn 9
bảng đã gộp; một phiên bản mô hình; không có chỉ mục HNSW; đủ ràng buộc CHECK; hai cột `embedding` là `vector(1024)`; các cột
cấu hình là JSONB.

**Sao lưu / khôi phục**

```powershell
pg_dump -h localhost -U postgres -Fc -f courserec.dump courserec
pg_restore -h localhost -U postgres -d courserec --clean --if-exists courserec.dump
```

## 9. Lịch sử thay đổi

Các script migration chạy một lần được xóa khỏi `scripts/` sau khi không còn cần; mã còn trong lịch sử git.

| Ngày | Thay đổi | Bản sao lưu |
|---|---|---|
| 19/11/2026 | Chuyển 15 bảng từ SQL Server sang PostgreSQL, giữ nguyên ID | – |
| 07/12/2026 | Gỡ `ai_explanations`, `search_logs`; thêm chỉ mục cho 10 khóa ngoại | `_archive\app_backups_20261212\` |
| 13/12/2026 | Xóa 10 phiên bản CombSUM, vector và mô hình e5-base-v2 | `_archive\app_backups_20261212\pre_cleanup_20261213\courserec_full.dump` |
| 17/12/2026 | **Tối ưu lược đồ** (`migrate_db_optimize`): 28 → 25 bảng, 922 → 370 MB. Xóa 3 phiên bản cũ, chỉ mục HNSW không dùng (152 MB), `course_embeddings`, `profile_skills`, `model_registry`, 10 cột thừa của `learner_profiles`, 2 cột của `courses`; thêm 9 CHECK; `recommendation_runs.weights`, `recommendation_items.components` chuyển sang JSONB | `_archive\app_backups_20261217\optimize_20261217_210236\courserec_before.dump` |
| 20/12/2026 | Bỏ trạng thái `in_progress`: gộp vào `completed`; `ck_interaction_status` chỉ còn `completed`, `not_learned` | – |
| 23/12/2026 | **Chọn nhiều ngành / mục tiêu nghề** (`migrate_profile_multi`): thêm `learner_profile_extras` (25 → 26 bảng), nới `ck_profile_chunk_key` cho `field_2…5`, `career_2…5` | – |
| 24/12/2026 | Nhánh `catalog-278`: CSDL chỉ còn 278 khóa, 20.544 người học của notebook ([CATALOG_278.md](CATALOG_278.md)) | `_archive\catalog_4114_20261224_234532\courserec_4114.dump` |
| 25/12/2026 | Thêm cột `recommendation_runs.timings` (JSONB, `migrate_run_timings`) | – |
| 25/12/2026 | **Tối ưu hiệu suất** (`migrate_perf_tuning`): thêm `data_versions` (26 → 27 bảng) và trigger `trg_interactions_version` | – |
| 25/12/2026 | **Rút gọn lược đồ 27 → 19 bảng** (`migrate_schema_compact apply`, mục 1.3): vector BGE-M3 / BM25 thành cột của `course_chunks`, `learner_profile_chunks`; từ điển, 54 ô, mô hình mã hóa thành cột của `rec_model_versions`; `skills` + `course_skills` + `course_categories` → `course_tags`. Trigger kiểm số chiều thay bằng kiểu `vector(1024)` và `trg_course_chunk_bm25_dim`; thêm 4 CHECK. `extend_hybrid_catalog` tự xóa phiên bản cũ. Gỡ script `migrate_hybrid`, `migrate_db_optimize`, `publish_cf_kaggle` | `_archive\schema_compact_20261225\courserec_before.dump` |
