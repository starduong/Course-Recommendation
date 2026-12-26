# Kiến trúc hệ thống

Tài liệu mô tả CourseRec AI ở mức tổng thể: các thành phần, cách chúng kết nối và nơi đặt mã nguồn. Chi tiết của từng phần nằm ở các tài liệu được liên kết trong mục 7.

## 1. Tổng quan

CourseRec AI gợi ý khóa học cho người học dựa trên ba nguồn tín hiệu:

| Nguồn | Dữ liệu | Thành phần mô hình |
|---|---|---|
| Hành vi | Thứ tự các khóa người học đã hoàn thành | Markov bậc 1 |
| Nội dung khóa học | 6 chunk văn bản của mỗi khóa (tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, chương trình) | BM25 và BGE-M3, mỗi họ 54 ô ghép bằng XGBoost |
| Hồ sơ | Ngành (CIP 2020), mục tiêu nghề (O\*NET-SOC), sở thích | 18 trong 54 ô của BM25 và BGE-M3 |

Ba điểm thành phần được chuẩn hóa z rồi trộn theo **công thức λ**:

```
score(u, i) = λ_u · z_Markov + (1 − λ_u) · [β · z_BGE-M3 + (1 − β) · z_BM25],   λ_u = n_u / (n_u + μ)
```

Nhánh `catalog-278` dùng **λmax = 0,55**, μ = 100, β = 0,5 (μ, β chọn theo giao thức ô 25 của notebook trên lưới μ 1–1.000) và hiển thị z chuẩn hóa về (−1; 1) (nhánh `main`, 4.114 khóa: λmax = 0,4, μ = 50). Chuyển giữa hai bản: [CATALOG_278.md](CATALOG_278.md).

Sau đó hệ thống lọc khóa không đủ điều kiện (đã học, bị ẩn, chưa học khóa trước trong chuỗi, thiếu kỹ năng đầu vào, trùng tên) và giải thích từng khóa được gợi ý bằng bằng chứng lấy từ chính phép tính. Chi tiết: [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md).

**Quy mô dữ liệu đang phục vụ:**

| Đối tượng | Số lượng |
|---|---:|
| Khóa học trong danh mục | 278 (178 Coursera + 100 Udemy, đúng `data_Final_can_bang`) |
| Người học của bộ dữ liệu | 20.544 |
| Lượt học | 97.719 (train / val / test) |
| Ngành CIP 2020 / nghề O\*NET | 2.325 / 1.016 |

## 2. Sơ đồ thành phần

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG1[" "]
    direction LR
    subgraph FE["Frontend · React + TypeScript (Vite, :5173)"]
      P["Pages<br/>Courses · Profile · Recommendations<br/>History · Admin"]
      Q["TanStack Query + axios<br/>(JWT trong header)"]
      P --> Q
    end

    subgraph BE["Backend · FastAPI (:8000)"]
      R["api/routes<br/>auth · learner · catalog · admin"]
      S["services<br/>profile · interaction · course<br/>recommendation · hybrid · taxonomy · admin"]
      E["recsys/hybrid<br/>HybridEngine"]
      ENC["BGE-M3 encoder<br/>(sentence-transformers, CPU)"]
      R --> S --> E
      S --> ENC
      E --> ENC
    end

    subgraph DB["PostgreSQL 17 + pgvector"]
      T1[("Người học, lịch sử,<br/>nhật ký")]
      T2[("Khóa học, kỹ năng,<br/>danh mục CIP / O*NET")]
      T3[("Chunk, vector, BM25,<br/>phiên bản mô hình")]
    end

    ART[["artifacts/hybrid/&lt;version&gt;<br/>xgb_lexical.json · xgb_semantic.json"]]
    OFF["scripts/ (offline)<br/>import · encode · build · publish"]

    Q -- "REST /api/*" --> R
    S -- "SQLAlchemy 2 · psycopg 3" --> DB
    E -- "nạp một lần / phiên bản" --> T3
    E -- "kiểm sha256" --> ART
    OFF --> DB
    OFF --> ART
  end
  style BG1 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

## 3. Các lớp

### 3.1 Frontend (`frontend/src`)

Ứng dụng một trang (SPA). Mọi dữ liệu lấy qua REST API; frontend không chứa logic gợi ý.

| Thư mục | Nội dung |
|---|---|
| `pages/` | `Landing`, `Auth` (đăng nhập / đăng ký), `Courses`, `CourseDetail`, `Profile`, `Recommendations`, `History`, `Admin`, `NotFound` |
| `components/` | `CourseCard`, `Recommendation` (thẻ gợi ý + panel *Why this course*), `TaxonomyPicker` (chọn ngành / nghề), `TagInput`, `ui`, `visual`, `covers` |
| `api/` | `client.ts` (axios, gắn token, chuyển lỗi về một dạng), `endpoints.ts` (danh sách lời gọi API) |
| `hooks/` | `useAuth`, `useCourseActions` (học / chưa học / lưu), `useToast` |
| `layouts/` | `AppLayout` (thanh điều hướng, kiểm tra quyền) |
| `types/` | Kiểu TypeScript khớp với response của API |

Định tuyến (`App.tsx`): `/`, `/login`, `/register` công khai; `/courses`, `/courses/:id` xem được khi chưa đăng nhập; `/profile`, `/recommendations`, `/history` cần đăng nhập; `/admin` cần quyền admin. `/dashboard` chuyển hướng sang `/recommendations`.

### 3.2 Backend API (`backend/app`)

| Thư mục | Vai trò |
|---|---|
| `main.py` | Tạo ứng dụng FastAPI, CORS, middleware đo thời gian (header `X-Response-Time-ms`), đăng ký 4 router, `GET /api/health`. Khi khởi động, một luồng nền nạp mô hình lai và BGE-M3 để server nhận request ngay |
| `api/routes/` | Lớp HTTP mỏng: kiểm tra đầu vào bằng Pydantic rồi gọi service. `auth` (`/api/auth`), `learner` (`/api/me`), `catalog` (`/api/courses`, `/api/meta`, `/api/recommendations`), `admin` (`/api/admin`) |
| `api/deps.py` | Phụ thuộc dùng chung: phiên DB, người dùng hiện tại từ JWT, kiểm tra quyền admin |
| `services/` | Nghiệp vụ, mỗi file một nhóm chức năng (bảng ở mục 3.3) |
| `schemas.py` | Mô hình Pydantic cho request / response |
| `db/` | `models.py` (19 bảng SQLAlchemy, nguồn của `database/schema.sql`), `session.py`, `ddl_extras.py` (trigger kiểm số chiều vector BM25; trigger tăng `data_versions` khi `interactions` đổi) |
| `core/` | `config.py` (cấu hình đọc từ `.env`), `security.py` (bcrypt, JWT), `errors.py` (định dạng lỗi chung), `logging.py` |

### 3.3 Service

| Service | Chức năng |
|---|---|
| `profile_service` | Đọc / lưu hồ sơ, tổng hợp *Knowledge & Skills* từ khóa đã học, lịch sử dùng cho gợi ý |
| `taxonomy_service` | Tra cứu và gán mã CIP 2020 / O\*NET-SOC cho chữ người học gõ |
| `interaction_service` | Lịch sử học (đã học / chưa học), khóa đã lưu, nhật ký hoạt động |
| `course_service` | Danh sách khóa (lọc, sắp xếp, phân trang), bộ lọc, chi tiết khóa, tùy chọn cho form hồ sơ |
| `recommendation_service` | Gọi engine, ghép thẻ khóa học, lưu lần gợi ý, tab Compare |
| `hybrid_service` | Nạp mô hình lai từ DB + artifacts, đếm Markov / độ phổ biến từ DB, đồng bộ chunk và vector hồ sơ |
| `ai_runtime` | Bộ mã hóa BGE-M3 cho `migrate_taxonomy` và health check (ô tìm ngành / nghề chỉ khớp chữ từ 26/12/2026) |
| `dashboard_service` | Số liệu tổng hợp cho `GET /api/me/dashboard` |
| `admin_service` | Quản lý người dùng, ẩn / hiện khóa học, nhật ký gợi ý |
| `manual_test_service` | Kịch bản kiểm thử thủ công "gợi ý lại khóa cuối" ([TESTING.md](TESTING.md)) |
| `common` | Ghi nhật ký, dựng thẻ khóa học, trạng thái khóa của người dùng, danh sách khóa ẩn |

### 3.4 Thư viện gợi ý (`backend/recsys`)

Gói Python độc lập với FastAPI. Cả script huấn luyện và backend dùng chung, nên văn bản chunk và công thức lúc huấn luyện trùng với lúc phục vụ.

| Module | Nội dung |
|---|---|
| `hybrid/config.py` | Hằng số: 6 chunk khóa, 3 chunk hồ sơ, lưới BM25, mô hình BGE-M3, 4 chế độ phục vụ, `PREREQ_MIN_COVERAGE` |
| `hybrid/core.py` | z-score (`ztk`), λ_u, công thức λ, dựng chunk hồ sơ |
| `hybrid/markov.py` | Ma trận chuyển tiếp bậc 1, điểm Markov theo lịch sử có trọng số 0,5^k |
| `hybrid/content.py` | 54 ô BM25 / BGE-M3, XGBoost LambdaMART, TreeSHAP cho giải thích |
| `hybrid/engine.py` | `HybridEngine`: tính điểm 4 chế độ, lọc, giải thích, bảng Compare |
| `encoder.py`, `hybrid/encoder.py` | Một mô hình BGE-M3 dùng chung trong tiến trình: 512 token cho tra cứu ngành / nghề, 2.048 token cho chunk của mô hình lai; bộ đệm vector chunk theo sha1 văn bản |
| `hybrid/diversity.py` | Vector nội dung khóa dùng cho câu giải thích |
| `hybrid/cf.py` | Mã NCF (NeuMF) chỉ còn để đọc artifact tham chiếu; không được gọi khi phục vụ |
| `components.py`, `text.py` | Câu tóm tắt hồ sơ, tách danh sách `a; b` |

### 3.5 Cơ sở dữ liệu

PostgreSQL 17.10 với pgvector 0.8.7, 19 bảng, 182 MB trên nhánh `catalog-278` (rút gọn từ 27 bảng ngày 25/12/2026; nhánh `main` 4.114 khóa: 27 bảng, 439 MB). Có 4 nhóm bảng: người học và hoạt động (8), khóa học (2), mô hình gợi ý (4), danh mục chuẩn (5). Vector dense (BGE-M3, `vector(1024)`) và vector thưa BM25 (`sparsevec`) là cột của bảng chunk; từ điển BM25 và 54 ô XGBoost là cột của `rec_model_versions`. Chi tiết: [DATABASE.md](DATABASE.md).

### 3.6 Script offline (`backend/scripts`)

Chạy bằng `python -m scripts.<tên>` trong `backend/`. Không chạy khi phục vụ.

| Nhóm | Script |
|---|---|
| Khởi tạo | `init_db` (tạo DB, extension, bảng), `import_data` (nạp khóa học, người học, lượt học, tài khoản admin), `migrate_taxonomy` (CIP 2020, O\*NET) |
| Mô hình lai | `encode_bge_m3_chunks`, `build_hybrid` (học và đánh giá; `--lambda-max 0.55` cho nhánh `catalog-278`, `--no-cap` = không trần, `--notebook-grid` cho đúng lưới gốc mục 3b), `extend_hybrid_catalog` (xuất bản trên danh mục trong CSDL, xóa phiên bản cũ), `backfill_profile_chunks` |
| Dữ liệu bổ sung | `migrate_cf_history`, `migrate_cf_users` (nạp đủ `data_cf_4114`, chỉ dùng ở bản 4.114 khóa) |
| Chuyển bản | `migrate_catalog_278` (`status`, `apply`, `rollback`): thu CSDL về 278 khóa của notebook, sao lưu và khôi phục bản 4.114 |
| Bảo trì | `migrate_schema_compact` (`status`, `apply`: 27 → 19 bảng), `migrate_perf_tuning`, `migrate_run_timings`, `migrate_drop_in_progress` |
| Đánh giá / kiểm thử | `eval_catalog`, `manual_rec_test` |

Thứ tự chạy đầy đủ nằm trong [README](../README.md#xây-dựng-dữ-liệu-và-mô-hình).

## 4. Vòng đời mô hình

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG2[" "]
    direction LR
    A["data_Final_can_bang<br/>20.544 người · 278 khóa"] -->|build_hybrid| B["Chọn k1/b BM25, cách gộp ô,<br/>XGBoost, μ · β trên val<br/>(giao thức notebook,<br/>λmax = 0,55)<br/>đo trên test"]
    B -->|"logs/hybrid_eval_&lt;ts&gt;.pkl"| C["extend_hybrid_catalog"]
    C -->|"một giao dịch"| D[("rec_model_versions (is_active)<br/>chunk · vector · BM25 · 54 ô")]
    C --> E[["artifacts/hybrid/&lt;version&gt;"]]
    D --> F["HybridRuntime<br/>(backend)"]
    E --> F
    G[("interactions")] -->|"đếm lại khi có lượt học mới"| F
  end
  style BG2 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

- **Huấn luyện** (`build_hybrid`) dùng giao thức leave-last-out trên tập đánh giá. Mọi tham số chọn trên tập val, số liệu báo cáo trên tập test.
- **Xuất bản** (`extend_hybrid_catalog`) giữ nguyên tham số đã học, tính lại BM25 và vector cho các khóa đang có trong CSDL (278 khóa: từ điển BM25 trùng đúng lúc build), ghi một phiên bản mới và đặt `is_active` trong cùng một giao dịch.
- **Phục vụ:** `HybridRuntime.engine()` kiểm tra mỗi request:
  - phiên bản `is_active` đổi thì nạp lại toàn bộ mô hình;
  - dấu thời gian của bảng `interactions` đổi thì chỉ đếm lại Markov và độ phổ biến (`set_online`).

  Nhờ vậy lượt học mới trên web có tác dụng ngay với lần gợi ý sau, không cần khởi động lại.
- **Kiểm tra khi nạp:** mỗi chunk có vector của mô hình đang dùng và `content_sha1` khớp văn bản; từ điển BM25 đủ `vocab_size`; sha256 của artifact khớp. Sai một điều kiện thì API trả `503 engine_unavailable`, không phục vụ kết quả sai.

## 5. Bảo mật và vận hành

| Mục | Cách làm |
|---|---|
| Mật khẩu | bcrypt; mật khẩu mới phải đủ độ mạnh (`422 weak_password`) |
| Phiên đăng nhập | JWT HS256, hạn 8 giờ (`JWT_EXPIRE_MINUTES`), gửi trong header `Authorization: Bearer`. Đăng xuất chỉ hủy token ở client |
| Phân quyền | `role` ∈ `user`, `admin`. Route `/api/admin/*` kiểm tra admin; tài khoản `is_active = false` không đăng nhập được |
| Đăng nhập nhanh tài khoản demo | Chỉ khi `ENV=development` |
| Lỗi | Một định dạng JSON chung `{error: {code, message, details}}` ([API.md](API.md)) |
| Nhật ký | Mỗi request `/api/*` ghi method, đường dẫn, mã trạng thái, thời gian. Sự kiện nghiệp vụ ghi vào bảng `activity_logs` |
| Cấu hình | `backend/.env` (không commit). Mẫu: `backend/.env.example` |
| Mô hình ngôn ngữ | `HF_OFFLINE=true`: dùng BGE-M3 có sẵn trong cache HuggingFace, không tải mạng khi chạy |

## 6. Phạm vi hiện tại

- **4 chế độ gợi ý:** `hybrid` (mặc định), `markov`, `lexical`, `semantic`.
- **Trạng thái lịch sử học:** chỉ `completed` (đã học) và `not_learned` (chưa học, giữ bản ghi).
- **Không còn trong ứng dụng:**
  - chế độ CF / NCF (gỡ 18/12/2026; `ncf.pt` chỉ còn trong thư mục artifact để kiểm sha256);
  - giải thích bằng LLM, trang *Pipeline Insights*, *Semantic Search*, *Similar courses*;
  - đa dạng hóa MMR, ưu tiên cấp độ, khóa thay thế khi bị chặn.

## 7. Đọc tiếp

| Muốn biết | Tài liệu |
|---|---|
| Công nghệ và phiên bản | [TECH_STACK.md](TECH_STACK.md) |
| Từng chức năng chạy qua những bước nào | [FUNCTIONAL_FLOWS.md](FUNCTIONAL_FLOWS.md) |
| Bảng, cột, ràng buộc, vector | [DATABASE.md](DATABASE.md) |
| Endpoint và định dạng dữ liệu | [API.md](API.md) |
| Công thức gợi ý và kết quả đánh giá | [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) |
| Luật lọc sau mô hình | [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) |
| Câu giải thích *Why this course* | [WHY_THIS_COURSE.md](WHY_THIS_COURSE.md) |
| Danh mục ngành / nghề | [TAXONOMY.md](TAXONOMY.md) |
| Kiểm thử | [TESTING.md](TESTING.md) |
| Kịch bản demo | [DEMO.md](DEMO.md) |
