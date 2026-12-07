# CourseRec AI – Giới thiệu toàn bộ hệ thống

> **Cập nhật 07/12/2026.** Phần mô tả / số liệu về engine Baseline (*ensemble 'lai tat ca'*: BM25, BGE, User Profile,
> NCF, **Markov Order-1**, MostPop) và chức năng **Semantic Search** (trang `/search`) trong tài liệu này là **lịch sử**
> (Semantic Search đã gỡ khỏi ứng dụng). Ứng dụng hiện phục vụ
> **Lai CombSUM · CF (ItemKNN, BPR-MF, NCF) + từ vựng + ngữ nghĩa** – thuật toán Markov đã **gỡ khỏi ứng dụng**.
> Xem [HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md) và [VECTOR_DB.md](docs/VECTOR_DB.md).


> Hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa. Đây là sản phẩm ứng dụng của đồ án tốt nghiệp *"Nghiên cứu và xây dựng hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa"*.

Tài liệu này giải thích **toàn bộ mã nguồn trong `D:\DATN\app`**: hệ thống làm được gì, được tổ chức ra sao, dữ liệu lưu ở đâu và mỗi yêu cầu đi qua những bước nào. Đọc từ trên xuống là đủ để hiểu hệ thống. Khi cần chi tiết hơn, xem các tài liệu chuyên sâu trong [docs/](docs/).

**Mục lục**

1. [Bài toán và nguyên tắc thiết kế](#1-bài-toán-và-nguyên-tắc-thiết-kế)
2. [Kiến trúc tổng thể](#2-kiến-trúc-tổng-thể)
3. [Cấu trúc mã nguồn](#3-cấu-trúc-mã-nguồn)
4. [Chức năng của hệ thống](#4-chức-năng-của-hệ-thống)
5. [AI Recommendation Engine (`recsys/`)](#5-ai-recommendation-engine-recsys)
6. [Cơ sở dữ liệu](#6-cơ-sở-dữ-liệu)
7. [Backend (FastAPI)](#7-backend-fastapi)
8. [Frontend (React)](#8-frontend-react)
9. [Các luồng hoạt động từ đầu đến cuối](#9-các-luồng-hoạt-động-từ-đầu-đến-cuối)
10. [Dữ liệu, artifacts và kiểm chứng với notebook](#10-dữ-liệu-artifacts-và-kiểm-chứng-với-notebook)
11. [Cấu hình và vận hành](#11-cấu-hình-và-vận-hành)
12. [Kiểm thử](#12-kiểm-thử)
13. [Giới hạn đã biết](#13-giới-hạn-đã-biết)
14. [Tra cứu nhanh: muốn sửa X thì mở file nào](#14-tra-cứu-nhanh-muốn-sửa-x-thì-mở-file-nào)

---

## 1. Bài toán và nguyên tắc thiết kế

### 1.1 Bài toán

Cho một người học với **hồ sơ** (ngành học, sở thích, mục tiêu nghề nghiệp, kỹ năng) và **lịch sử học** (các khóa đã học, theo thứ tự thời gian), hệ thống chọn ra **Top-K khóa học nên học tiếp** trong 178 khóa và **giải thích** lý do gợi ý từng khóa.

Ngoài gợi ý, hệ thống còn hỗ trợ:

- **Tìm kiếm ngữ nghĩa:** gõ câu tự nhiên, kể cả tiếng Việt, và nhận về các khóa có nội dung gần nghĩa.
- **Quản lý lịch sử học:** đang học, đã hoàn thành, đánh giá.
- **Lưu khóa học** để xem sau.
- **Dashboard** cho người học.
- **Trang quản trị** cho admin.
- **Trang Technical Demo:** hiển thị từng bước của pipeline AI để trình bày trước hội đồng.

### 1.2 Nguyên tắc bắt buộc

Các nguyên tắc sau lấy từ yêu cầu đề bài ([../promt.md](../promt.md)). Toàn bộ mã nguồn tuân theo chúng:

| Nguyên tắc | Cách hệ thống đáp ứng |
|---|---|
| Tái sử dụng đúng logic của notebook `Baseline_Final.ipynb` | Mọi hằng số (k1, b, mô hình, số chiều, trọng số ensemble…) nằm ở [backend/recsys/config.py](backend/recsys/config.py), chép nguyên văn từ notebook. Công thức nằm ở [backend/recsys/components.py](backend/recsys/components.py) |
| Không tự đặt trọng số mới | Trọng số mặc định là cấu hình **"lai tat ca"**, được notebook chọn bằng tìm kiếm lưới 65.511 tổ hợp trên tập val. Các cấu hình so sánh trong [presets.py](backend/recsys/presets.py) cũng lấy từ bảng kết quả của notebook |
| Không dùng dữ liệu giả hoặc điểm mô phỏng | Mọi điểm số trên giao diện được tính trực tiếp bởi engine tại thời điểm request |
| Chứng minh kết quả khớp notebook | Script [verify_notebook_parity.py](backend/scripts/verify_notebook_parity.py) chạy lại giao thức đánh giá của notebook và ghi kết quả ra `parity_report.json`. Trang Quản trị → Hệ thống hiển thị bảng này |
| Không sửa dữ liệu gốc | `D:\DATN\data_Final` chỉ được đọc |
| Không lộ bí mật | Mật khẩu DB và JWT secret nằm trong `backend/.env` (không commit). Mẫu cấu hình nằm ở `.env.example` |

---

## 2. Kiến trúc tổng thể

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "primaryColor": "#EEF2FF", "primaryTextColor": "#0F172A", "primaryBorderColor": "#64748B", "lineColor": "#64748B", "textColor": "#0F172A", "clusterBkg": "#F8FAFC", "clusterBorder": "#94A3B8", "edgeLabelBackground": "#FFFFFF", "titleColor": "#0F172A"}}}%%
flowchart LR
  subgraph FE["Frontend · React 18 + TypeScript + Tailwind (:5173)"]
    P[Pages] --> RQ[React Query] --> AX[axios + JWT]
  end
  AX -- "REST /api (Vite proxy)" --> R
  subgraph BE["Backend · FastAPI (:8000)"]
    R["Routes<br/>validate + phân quyền"] --> S["Services<br/>nghiệp vụ"]
    S --> RT["AIRuntime<br/>singleton"]
    S --> ORM["SQLAlchemy 2"]
  end
  subgraph AI["recsys · AI Recommendation Engine"]
    RT --> ENC["TextEncoder<br/>BAAI/bge-m3"]
    RT --> ENG[RecommenderEngine]
    ENG --> ART[("artifacts/<br/>E · G_bm25 · P · pop · NCF")]
  end
  subgraph DBS["Database"]
    DB[("PostgreSQL 17 + pgvector<br/>courserec")]
  end
  subgraph OFF["Offline · scripts/"]
    DF[("data_Final/*.csv")] --> BA[build_artifacts]
    DF --> IM[import_data]
    VP[verify_notebook_parity]
    MT[manual_rec_test]
  end
  ORM --> DB
  BA --> ART
  IM --> DB
  ART --> VP
  MT --> DB
  classDef fe fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef be fill:#DCFCE7,stroke:#16A34A,color:#0F172A
  classDef ai fill:#EDE9FE,stroke:#7C3AED,color:#0F172A
  classDef db fill:#FEF3C7,stroke:#D97706,color:#0F172A
  classDef off fill:#F1F5F9,stroke:#64748B,color:#0F172A
  classDef cf fill:#FFEDD5,stroke:#EA580C,color:#0F172A
  linkStyle default stroke:#64748B,stroke-width:1.6px
  class P,RQ,AX fe
  class R,S,RT,ORM be
  class ENC,ENG,ART ai
  class DB,DF db
  class BA,IM,VP,MT off
  style FE fill:#F8FAFC,stroke:#93C5FD,color:#0F172A
  style BE fill:#F8FAFC,stroke:#86EFAC,color:#0F172A
  style AI fill:#F8FAFC,stroke:#C4B5FD,color:#0F172A
  style DBS fill:#F8FAFC,stroke:#FCD34D,color:#0F172A
  style OFF fill:#F8FAFC,stroke:#CBD5E1,color:#0F172A
```

Hệ thống có **bốn khối**:

| Khối | Vai trò | Công nghệ |
|---|---|---|
| **Frontend** | Giao diện cho người học và admin | React 18, TypeScript, Vite 5, Tailwind CSS, React Query, axios, Recharts, lucide-react |
| **Backend** | REST API, xác thực, nghiệp vụ, ghi log | FastAPI, Pydantic, SQLAlchemy 2, psycopg 3, pgvector, PyJWT, bcrypt |
| **AI Engine (`recsys/`)** | Biểu diễn, chấm điểm, lai, tái xếp hạng, giải thích | numpy, scipy, scikit-learn, PyTorch, sentence-transformers (BGE-M3) |
| **Cơ sở dữ liệu** | Tài khoản, hồ sơ, khóa học, lịch sử học, nhật ký, **vector** (`vector(1024)`, truy hồi cosine) | PostgreSQL 17 + pgvector 0.8.7 |

**Ba quyết định kiến trúc quan trọng:**

1. **Engine độc lập với web và DB.**
   - `recsys/` không import FastAPI hay SQLAlchemy.
   - Engine nhận một `UserContext` (lịch sử, vector hồ sơ, kỹ năng) và trả về dict.
   - Ba nơi dùng chung đúng một đoạn mã engine: API, script kiểm chứng notebook và unit test. Nhờ đó, **kết quả trên web chính là kết quả của pipeline đã được đánh giá**.
2. **Mô hình chỉ nạp một lần.**
   - `AIRuntime` là singleton. Nó nạp BGE-M3 (khoảng 2,3 GB RAM) trong một luồng nền khi server khởi động, nên server nhận request ngay mà không phải chờ.
   - Artifacts được kiểm tra sha256 trước khi dùng.
3. **Route chỉ là lớp mỏng.**
   - Route chỉ kiểm tra dữ liệu vào và quyền truy cập.
   - Mọi nghiệp vụ nằm ở `services/`. Mọi logic gợi ý nằm ở `recsys/`.

---

## 3. Cấu trúc mã nguồn

```
app/
├── run.bat / stop.bat           Chạy / dừng cả backend + frontend (nhấp đúp)
├── start-backend.ps1            Chạy riêng backend (PowerShell)
├── start-frontend.ps1           Chạy riêng frontend
├── README.md                    Hướng dẫn cài đặt
├── INTRO.md                     Tài liệu này
│
├── backend/
│   ├── .env / .env.example      Cấu hình (DB, JWT, đường dẫn, tài khoản khởi tạo)
│   ├── requirements.txt         Thư viện Python
│   ├── pytest.ini
│   │
│   ├── recsys/                  ★ AI Recommendation Engine (không phụ thuộc web/DB)
│   │   ├── config.py            Hằng số notebook: BM25, BGE-M3, NCF, trọng số ensemble
│   │   ├── components.py        Công thức: trọng số gần đây, BM25, chuyển tiếp, phổ biến,
│   │   │                        văn bản hồ sơ, z-score, ensemble, hạng, metric
│   │   ├── encoder.py           TextEncoder: bọc BGE-M3, thread-safe, nạp lười
│   │   ├── ncf.py               Mô hình NeuMF (GMF + MLP) và hàm huấn luyện
│   │   ├── artifacts.py         Nạp artifacts + kiểm tra sha256 và kích thước
│   │   ├── engine.py            RecommenderEngine: search, recommend, rerank, explain, insights
│   │   └── presets.py           Các cấu hình lai đã thực nghiệm (dùng cho ablation)
│   │
│   ├── app/                     ★ Ứng dụng web FastAPI
│   │   ├── main.py              Tạo app, CORS, middleware đo thời gian, lifespan, /api/health
│   │   ├── schemas.py           Pydantic schema cho request/response
│   │   ├── core/
│   │   │   ├── config.py        Settings đọc từ .env (pydantic-settings)
│   │   │   ├── security.py      bcrypt, tạo/kiểm JWT
│   │   │   ├── errors.py        AppError + handler → định dạng lỗi thống nhất
│   │   │   └── logging.py       Log ra stdout + logs/app.log
│   │   ├── db/
│   │   │   ├── session.py       Engine SQLAlchemy, SessionLocal, get_db
│   │   │   └── models.py        15 bảng ORM
│   │   ├── api/
│   │   │   ├── deps.py          current_user, optional_user, admin_user
│   │   │   └── routes/          auth.py · learner.py · catalog.py · admin.py
│   │   └── services/            Nghiệp vụ
│   │       ├── ai_runtime.py    Singleton giữ Engine + Encoder
│   │       ├── profile_service.py        User Profile, Knowledge & Skills, mã hóa vector, dựng UserContext
│   │       ├── recommendation_service.py Gọi engine, lưu recommendation_runs
│   │       ├── search_service.py         Tìm kiếm ngữ nghĩa / từ khóa / so sánh
│   │       ├── course_service.py         Danh sách, bộ lọc, chi tiết khóa
│   │       ├── interaction_service.py    Lịch sử học, khóa đã lưu, nhật ký
│   │       ├── dashboard_service.py      Learning Dashboard
│   │       ├── admin_service.py          Thống kê, quản lý, trạng thái hệ thống
│   │       ├── manual_test_service.py    Chạy gợi ý cho 3 test case trong .env (manual test)
│   │       └── common.py                 card() khóa học, log_event()
│   │
│   ├── scripts/                 ★ Công cụ offline
│   │   ├── build_artifacts.py   data_Final → artifacts/ (embedding, BM25, P, pop, NCF)
│   │   ├── init_db.py           Tạo DB courserec + extension vector + bảng, xuất database/schema.sql
│   │   ├── import_data.py       data_Final + artifacts → PostgreSQL
│   │   ├── migrate_from_mssql.py  Chuyển toàn bộ dữ liệu SQL Server cũ → PostgreSQL (giữ ID)
│   │   ├── verify_notebook_parity.py  Tái lập số liệu notebook → parity_report.json
│   │   └── manual_rec_test.py   Manual test: chọn 3 người học, backup, đổi status not_learned, report, rollback
│   │
│   ├── artifacts/               Đầu ra của build_artifacts (xem mục 10)
│   ├── backups/                 Backup của manual test (git-ignored)
│   ├── logs/app.log
│   └── tests/                   42 test: test_recsys.py (engine) · test_api.py (API ↔ DB ↔ engine)
│
├── frontend/
│   ├── vite.config.ts           Alias @ → src, proxy /api → 127.0.0.1:8000
│   ├── tailwind.config.js, tsconfig.json, package.json
│   └── src/
│       ├── main.tsx, App.tsx    Khởi tạo React Query, Router, bảng định tuyến
│       ├── api/                 client.ts (axios + JWT + xử lý lỗi) · endpoints.ts
│       ├── hooks/               useAuth · useToast · useCourseActions
│       ├── components/          ui.tsx (bộ UI dùng chung) · CourseCard · Recommendation · TagInput
│       ├── layouts/AppLayout.tsx  Sidebar + header + trạng thái AI engine
│       ├── pages/               13 trang (xem mục 4)
│       └── types/index.ts       Kiểu dữ liệu khớp với API
│
├── database/schema.sql          DDL sinh tự động từ models.py
└── docs/                        ARCHITECTURE · DATABASE · API · DEMO · RECOMMENDATION_MANUAL_TEST · openapi.json
```

---

## 4. Chức năng của hệ thống

### 4.1 Vai trò người dùng

| Vai trò | Mô tả |
|---|---|
| **Khách** | Xem trang giới thiệu, danh mục khóa học, chi tiết khóa học, tìm kiếm |
| **Người học** (`role = user`) | Có hai loại tài khoản: **người dùng web** tự đăng ký, và **14.237 người học thật của bộ dữ liệu** được import làm tài khoản demo (`is_dataset_user = 1`) |
| **Quản trị** (`role = admin`) | Có toàn bộ quyền của người học, thêm trang Quản trị |

### 4.2 Các trang và chức năng

| Trang (route) | File | Chức năng chính | API dùng |
|---|---|---|---|
| Trang chủ `/` | [Landing.tsx](frontend/src/pages/Landing.tsx) | Giới thiệu hệ thống, số liệu thực nghiệm, lối vào đăng nhập / đăng ký | `/api/recommendations/presets` |
| Đăng nhập `/login`, Đăng ký `/register` | [Auth.tsx](frontend/src/pages/Auth.tsx) | Đăng nhập / đăng ký. Khi `ENV=development` có danh sách **tài khoản demo** để đăng nhập nhanh bằng một người học thật | `/api/auth/*` |
| Dashboard `/dashboard` | [Dashboard.tsx](frontend/src/pages/Dashboard.tsx) | Thống kê cá nhân (Completed, In Progress, Saved, Searches), lĩnh vực trong lịch sử, **Skills Acquired** (cùng nguồn với Knowledge & Skills), Top Recommended Courses, hoạt động gần đây | `/api/me/dashboard` |
| User Profile `/profile` | [Profile.tsx](frontend/src/pages/Profile.tsx) | 5 bước: **Basic Info**; **Field & Career**; **Interests** (chỉ hiển thị nhãn dạng chip, vẫn nhập / xóa được); **Knowledge & Skills** (chỉ đọc, tổng hợp từ `ky_nang_dat_duoc` của khóa đã học, xem mục 5.2); **Completed Courses** (khóa Not Learned có nhãn vàng và nút khôi phục). Thanh **Profile Completeness**. Panel **Semantic Representation**: văn bản đầu vào, vector 1.024 chiều, chuẩn, các khóa gần nhất | `/api/me/profile`, `/profile/representation`, `/api/meta/profile-options` |
| Recommended Courses `/recommendations` | [Recommendations.tsx](frontend/src/pages/Recommendations.tsx) | Top-K khóa học kèm Match (percentile), **bằng chứng của engine lai** (% chuyển tiếp, người học chung, cặp chunk + thuật ngữ chung / cosine), 4 chế độ Hybrid / CF / Lexical / Semantic + so sánh, Skills Acquired (new), Prerequisite skills, Career Goal match. Banner **cold start** khi chưa có dữ liệu | `/api/recommendations` |
| Semantic Search `/search` | [Search.tsx](frontend/src/pages/Search.tsx) | Ba chế độ: **Semantic** (BGE-M3), **Keyword** (BM25), **Compare** (hai cột cạnh nhau, đánh dấu kết quả chỉ một bên có). Lọc theo cấp độ, lĩnh vực, Hide Completed Courses. Hiển thị thời gian mã hóa và truy hồi | `POST /api/search` |
| Course Explorer `/courses` | [Courses.tsx](frontend/src/pages/Courses.tsx) | Danh mục có lọc (lĩnh vực, lĩnh vực con, cấp độ, chuỗi, kỹ năng), sắp xếp, phân trang | `/api/courses`, `/api/courses/facets` |
| Chi tiết `/courses/:id` | [CourseDetail.tsx](frontend/src/pages/CourseDetail.tsx) | Thông tin đầy đủ, module bài học, kỹ năng đạt / yêu cầu, các khóa cùng chuỗi, **Similar Courses (BGE)** (cosine BGE-M3), **Next Courses (Markov Order-1)** (xác suất chuyển tiếp). Nút: bắt đầu học, hoàn thành + đánh giá, lưu | `/api/courses/{id}`, `/api/me/courses`, `/api/me/saved` |
| Saved Courses `/saved` | [Saved.tsx](frontend/src/pages/Saved.tsx) | Danh sách khóa đã lưu | `/api/me/saved` |
| Learning History `/history` | [History.tsx](frontend/src/pages/History.tsx) | Tab All / Completed Courses / In Progress / **Not Learned**; đổi trạng thái (Mark Completed, Mark as Not Learned), xóa lượt học tạo trên web; Activity Log có phân trang và lọc theo loại sự kiện | `/api/me/courses`, `/api/me/activity` |
| Technical Demo `/insights` | [Insights.tsx](frontend/src/pages/Insights.tsx) | Trình bày 6 bước pipeline cho chính người đang đăng nhập (mục 5.6), nhãn nhóm CF / CBF / Baseline. Đổi cấu hình hybrid để xem **ablation**. Bảng **Benchmark** gồm 9 phương pháp của notebook | `/api/recommendations/insights`, `/presets`, `/benchmark` |
| Admin `/admin` | [Admin.tsx](frontend/src/pages/Admin.tsx) | 5 tab: **Overview** (thống kê, số lượt Not Learned, biểu đồ theo ngày, Top Queries, Most Recommended Courses), **Users** (tìm, đổi quyền, khóa tài khoản), **Courses** (ẩn / hiện), **Activity** (log tìm kiếm / gợi ý), **System** (DB, engine, mô hình, **Manual Recommendation Test**, Notebook reproducibility check, model registry, Reload engine) | `/api/admin/*` |
| 404 | [NotFound.tsx](frontend/src/pages/NotFound.tsx) | Trang không tồn tại | – |

### 4.3 Sự kiện được ghi nhật ký

Mọi hành động quan trọng được ghi vào bảng `activity_logs` qua `log_event()` trong [common.py](backend/app/services/common.py):

`register`, `login`, `logout`, `profile_update`, `search`, `recommend`, `view_course`, `enroll`, `complete`, `update_progress`, `mark_not_learned`, `unenroll`, `save`, `unsave`.

Nhãn hiển thị là tiếng Anh, ví dụ "Recommendation Generated", "Marked as Not Learned" (`EVENT_LABEL` trong [interaction_service.py](backend/app/services/interaction_service.py)).

---

## 5. AI Recommendation Engine (`recsys/`)

Đây là phần lõi của đồ án. Toàn bộ pipeline nằm trong [engine.py](backend/recsys/engine.py). Công thức nằm trong [components.py](backend/recsys/components.py).

### 5.1 Pipeline 8 bước

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "primaryColor": "#EEF2FF", "primaryTextColor": "#0F172A", "primaryBorderColor": "#64748B", "lineColor": "#64748B", "textColor": "#0F172A", "clusterBkg": "#F8FAFC", "clusterBorder": "#94A3B8", "edgeLabelBackground": "#FFFFFF", "titleColor": "#0F172A"}}}%%
flowchart TB
  A["1 · Learner representation<br/>Learning History (recency weight) + User Profile embedding"] --> C
  B["2 · Course representation<br/>BGE-M3 embedding (artifact)"] --> C
  C["3 · Semantic retrieval<br/>candidates = mọi khóa chưa học"] --> D
  D["4–5 · Component scoring (6 models)<br/>CBF: BM25 · BGE · User Profile (BGE)<br/>CF: NCF · Markov Order-1 · Baseline: MostPop"] --> E
  E["6 · Ensemble<br/>z-score theo người · Σ w·z"] --> F
  F["7 · Re-ranking<br/>loại đã học / thiếu khóa trước / trùng / ẩn"] --> G
  G["8 · Explanation<br/>đóng góp w·z + bằng chứng từ dữ liệu"]
  classDef fe fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef be fill:#DCFCE7,stroke:#16A34A,color:#0F172A
  classDef ai fill:#EDE9FE,stroke:#7C3AED,color:#0F172A
  classDef db fill:#FEF3C7,stroke:#D97706,color:#0F172A
  classDef off fill:#F1F5F9,stroke:#64748B,color:#0F172A
  classDef cf fill:#FFEDD5,stroke:#EA580C,color:#0F172A
  linkStyle default stroke:#64748B,stroke-width:1.6px
  class A,B fe
  class C,D ai
  class E,F be
  class G db
```

### 5.2 Biểu diễn người học và khóa học

**Khóa học**

- Văn bản của khóa là cột `van_ban` trong `khoa_hoc.csv`, lưu trong DB ở cột `courses.embedding_text`.
- Văn bản được mã hóa bằng **BAAI/bge-m3**: lấy 512 token đầu (chế độ `firstp`), ra 1.024 chiều, chuẩn hóa L2.
- Kết quả là ma trận `E` kích thước 178 × 1.024, lưu ở `artifacts/course_emb_bge-m3_firstp.npy`.

**User Profile embedding**

- Chỉ dùng **3 trường** giống notebook để tạo văn bản: Field of Study, Interests và Career Goal. Knowledge & Skills chỉ dùng để giải thích và cảnh báo.
- Văn bản hồ sơ có dạng:

  ```
  Field of study: Computer Science. Interests: Machine Learning; Data Analysis. Career goal: Data Scientists.
  ```

- Văn bản được mã hóa bằng BGE-M3, **không thêm chỉ dẫn truy vấn**. Notebook cho thấy thêm chỉ dẫn làm nDCG@10 giảm từ 0.1410 xuống 0.0918.
- Vector được lưu vào `learner_profiles.profile_vector` (kiểu `vector(1024)` của pgvector).
- Vector chỉ được mã hóa lại khi văn bản hồ sơ thay đổi (hàm `ensure_vectors` trong [profile_service.py](backend/app/services/profile_service.py)).
- Ngoài ra, hệ thống mã hóa riêng `"Career goal: …"` thành `career_vector`. Vector này chỉ dùng để tính *mức đáp ứng mục tiêu nghề nghiệp* trong phần giải thích.

**Knowledge & Skills (chỉ đọc)**

Hàm `knowledge_skills()` trong [profile_service.py](backend/app/services/profile_service.py) tổng hợp như sau:

1. Lấy các khóa **đã học**: lượt học có `status ∈ LEARNED_STATUSES = (in_progress, completed)`.
2. Đọc `ky_nang_dat_duoc` của các khóa đó (cột `courses.skills_text`) và tách theo `;`.
3. Chuẩn hóa từng nhãn: giải mã HTML, gộp khoảng trắng, bỏ dấu câu thừa.
4. Gộp trùng không phân biệt hoa thường, giữ cách viết gặp nhiều nhất, và đếm số khóa cung cấp mỗi kỹ năng.
5. Đếm riêng các khóa có `ky_nang_dat_duoc` null hoặc rỗng; các khóa này không sinh kỹ năng.

Kết quả không lưu bảng riêng mà được tính khi đọc. Vì vậy khi danh sách khóa đã học thay đổi, kết quả phản ánh ngay. Danh sách này cũng thay cho "kỹ năng hiện có" trong phần giải thích. Hệ thống đã bỏ kỹ năng tự khai báo, Current Education Level và Learning Goals.

**Lịch sử học**

- Chỉ gồm các lượt `in_progress` / `completed`. Lượt `not_learned` được giữ trong DB nhưng xem như chưa học.
- Các khóa được sắp theo (ngày, courseId).
- Mỗi khóa có trọng số gần đây `w = 0.5^(số khóa lùi về trước)`: khóa gần nhất có w = 1, khóa trước đó 0.5, rồi 0.25…
- Công thức này giống hàm `wmat` của notebook (cách `gan_day_1`).
- Với `W` là vector trọng số lịch sử, mọi thành phần dựa trên lịch sử có dạng `W · G`, trong đó `G` là ma trận khóa × khóa.

### 5.3 Sáu model chấm điểm

| Mã nội bộ | Method (tên trên UI) | Nhóm | Điểm thô cho khóa *i* | Artifact | Trọng số |
|---|---|---|---|---|---|
| `bm25` | BM25 | CBF | `Σⱼ wⱼ · G_bm25[j, i]`. Truy vấn là tập từ của khóa j, tài liệu là khóa i. Tham số k1 = 0.9, b = 1.0, từ đơn + từ đôi | `G_bm25.npy` (178 × 178) | 0.25 |
| `bge` | BGE | CBF | `Σⱼ wⱼ · cos(E[j], E[i])` | tính từ `E` | 0.25 |
| `ho_so` | User Profile (BGE) | CBF | `cos(profile_vec, E[i])` | `E` | 0.25 |
| `ncf` | NCF | CF | Đầu ra mạng NeuMF (GMF + MLP, f = 64) cho cặp (người, khóa) | `ncf_neumf.pt`, `ncf_users.json` | 1.0 |
| `chuyen` | Markov Order-1 | CF | `Σⱼ wⱼ · P[j, i]`, với `P[a, b]` là xác suất học b **ngay sau** a | `transition.npy` | 1.0 |
| `pho_bien` | MostPop | Baseline | `log(1 + số lượt học khóa i)` | `popularity.npy` | 0.25 |

- CF = Collaborative Filtering, CBF = Content-Based Filtering, Baseline = phương pháp đối chứng.
- Tên hiển thị nằm ở `COMPONENT_LABELS` / `COMPONENT_GROUP` trong [config.py](backend/recsys/config.py). Mã nội bộ giữ nguyên như notebook.
- TF-IDF (CBF), SBERT (CBF) và Random (Baseline) cũng có trong notebook nhưng không thuộc hybrid: TF-IDF và SBERT có trọng số 0, Random chỉ để đối chứng. Kết quả test của cả 9 phương pháp nằm trong `BENCHMARK` của [presets.py](backend/recsys/presets.py) (chép từ ô 17) và hiển thị ở trang Technical Demo.

### 5.4 Ensemble: chuẩn hóa z theo người

Các thành phần có thang điểm rất khác nhau. Ví dụ, BM25 có thể lên vài trăm, còn cosine nằm trong [-1, 1]. Vì vậy mỗi thành phần được chuẩn hóa z **riêng cho từng người học**, và **chỉ trên các khóa chưa học**:

```
z_c[i] = (raw_c[i] − mean_c) / std_c        (mean, std tính trên các khóa chưa học)
score[i] = Σ_c  w_c · z_c[i]
```

- Khóa đã học nhận z = −10⁴, nên không bao giờ lọt vào Top-K.
- Nếu một thành phần **không có tín hiệu**, mọi khóa có cùng giá trị nên z = 0 và thành phần đó tự động không ảnh hưởng. Đây là cách hệ thống xử lý cold-start mà không cần nhánh mã riêng:

| Tình huống | Thành phần bị "tắt" (z = 0) | Thành phần còn hoạt động |
|---|---|---|
| Người dùng mới, chưa có hồ sơ và lịch sử | BM25, BGE, User Profile (BGE), Markov Order-1, NCF | MostPop |
| Đã khai báo hồ sơ, chưa có lịch sử | BM25, BGE, Markov Order-1, NCF | User Profile (BGE), MostPop |
| Người dùng web đã có lịch sử | NCF (người này không có trong dữ liệu huấn luyện) | 5 thành phần còn lại |
| Người học của bộ dữ liệu | – | Đủ 6 thành phần |

### 5.5 Tái xếp hạng và giải thích

**Tái xếp hạng.** Hệ thống duyệt các khóa theo điểm lai giảm dần và loại những khóa sau:

1. Khóa **đã học** (giống notebook).
2. Khóa đang bị admin **tạm ẩn**.
3. Khóa thuộc một chuỗi (specialization) có nguồn tiên quyết `spec_prev`, trong khi người học **chưa học khóa liền trước** trong chuỗi. Với các yêu cầu kỹ năng đầu vào khác, hệ thống chỉ **cảnh báo**, không loại.
4. Khóa **trùng tên** với một khóa đã có trong danh sách.

Các khóa bị loại được giữ lại kèm lý do để hiển thị trên trang Technical Demo.

**Giải thích.** Mọi lý do đều được tính từ dữ liệu, không dùng câu mẫu cố định:

| Lý do hiển thị | Cách tính |
|---|---|
| "38.3% người học *khóa A* học tiếp ngay khóa này" | `P[A, i]`, với A là khóa trong lịch sử đóng góp nhiều nhất (`argmaxⱼ wⱼ·P[j, i]`) |
| "Nội dung gần về ngữ nghĩa với khóa bạn đã học *A* (cosine 0.81)" | `cos(E[A], E[i])` |
| "Chia sẻ nhiều thuật ngữ chuyên môn với *A* (BM25 365.9)" | `G_bm25[A, i]` |
| "Tương đồng ngữ nghĩa với User Profile: cosine 0.52 (cao hơn 93% khóa học)" | cosine User Profile và phân vị của nó |
| "Người học có lịch sử tương tự thường chọn (NCF +1.8σ)" | z của NCF |
| "Được nhiều người học lựa chọn (N người)" | Số lượt học trong dữ liệu |
| Skills Acquired (new) | Kỹ năng của khóa trừ Knowledge & Skills |
| Prerequisite skills | `yeu_cau_dau_vao` của khóa chưa có trong Knowledge & Skills |
| Career Goal match | High nếu phân vị cosine với `career_vector` ≥ 80, Medium nếu ≥ 50, còn lại Low |

Ba điểm cần lưu ý:

- Chỉ hiển thị lý do của các thành phần có **đóng góp dương**. Lý do được sắp theo mức đóng góp.
- Tổng các đóng góp `w·z` của một khóa **bằng đúng** điểm lai. Test `test_explanations_are_consistent` kiểm tra điều này.
- "Match" (0–100%) là **phân vị xếp hạng** của khóa trong tập ứng viên, **không phải xác suất**.

### 5.6 Insights cho trang Technical Demo

Khi gọi `recommend(..., insights=True)`, engine trả thêm toàn bộ dữ liệu trung gian của pipeline:

| Bước trên trang | Dữ liệu |
|---|---|
| 1. Learner Representation | Văn bản hồ sơ, 16 chiều đầu của vector, chuẩn ‖v‖, bảng lịch sử kèm trọng số gần đây |
| 2. Semantic Retrieval | Top-10 khóa theo cosine với hồ sơ, Top-10 khóa theo BGE-M3 của lịch sử |
| 3. Component Scoring | mean, std, min, max và top-5 của từng model, kèm nhãn CF / CBF / Baseline. Model không có tín hiệu được đánh dấu "No signal" |
| 4. Ensemble | Bảng z-score của từng khóa (dạng heatmap), điểm lai, trạng thái *được chọn / bị loại / dưới ngưỡng* |
| 5. Re-ranking | Danh sách khóa bị loại kèm vị trí ban đầu và lý do |
| 6. Top-K | Biểu đồ đóng góp `w·z` xếp chồng của từng khóa được chọn |
| Benchmark | Kết quả test của 9 phương pháp (Markov Order-1, NCF, BM25, TF-IDF, BGE, SBERT, MostPop, User Profile (BGE), Random) và cấu hình hybrid |

Trang này còn hỗ trợ **ablation**: chọn một cấu hình khác trong [presets.py](backend/recsys/presets.py) để xem thứ hạng thay đổi. Các cấu hình gồm *BM25 only*, *User Profile (BGE) only*, *Hybrid CF*, *BM25 + Markov Order-1*… Mỗi cấu hình hiển thị kèm nDCG@10 của nó trong notebook.

### 5.7 Tìm kiếm: ngữ nghĩa và từ khóa

| | Tìm kiếm ngữ nghĩa | Tìm kiếm từ khóa (đối chứng) |
|---|---|---|
| Hàm | `vector_store.nearest_courses(db, qvec, k, ...)` | `engine.keyword_search(query, k, mask)` |
| Cách tính | Mã hóa truy vấn bằng BGE-M3, rồi truy vấn **pgvector** trong PostgreSQL: `ORDER BY vector <=> q` (cosine), lọc level / domain / khóa đã học bằng SQL | BM25 với cùng bộ tách từ, k1 và b như notebook |
| Ưu điểm | Hiểu đồng nghĩa, hiểu tiếng Việt và các ngôn ngữ khác | Khớp chính xác thuật ngữ |

- Chế độ **Compare** chạy cả hai cách và đánh dấu kết quả chỉ một bên có. Đây là minh họa trực quan cho giá trị của biểu diễn ngữ nghĩa.
- `mask` lọc theo cấp độ, lĩnh vực, khóa bị ẩn và tùy chọn "Hide Completed Courses" (khóa `not_learned` được xem là chưa học).

**Khác nhau giữa Tìm kiếm và Gợi ý:** tìm kiếm chỉ dựa trên **một truy vấn**. Gợi ý dựa trên **hồ sơ, lịch sử và hành vi cộng đồng** (6 thành phần).

### 5.8 Lưu trữ vector và hiệu năng

- Vector lưu bằng kiểu **`vector(1024)` của pgvector** (`course_embeddings.vector`, `learner_profiles.profile_vector`, `career_vector`), đã chuẩn hóa L2.
- **Truy hồi vector chạy trong PostgreSQL** ([`app/db/vector_store.py`](backend/app/db/vector_store.py)): `similarity = 1 − (vector <=> q)`. Ba nơi dùng:
  - Semantic Search;
  - nearest courses của User Profile;
  - Similar Courses.
- Tìm kiếm là exact (178 vector), Top-K trùng `E · q` của notebook. Hệ thống không dùng chỉ mục HNSW, vì với 178 dòng chỉ mục không nhanh hơn mà có thể làm lệch Top-K.
- **Ensemble gợi ý vẫn tính bằng numpy** trên artifacts, vì z-score cần điểm của mọi khóa chưa học.
  - Test `test_pgvector_vectors_and_search_match_numpy` kiểm tra hai điều: ma trận `E` của engine trùng cột `course_embeddings.vector` (max |Δ| = 0), và Top-K của pgvector trùng numpy.
  - Admin → System cũng hiển thị dòng *Vector check*.
- Tất cả các bước đều được đo thời gian (`scoring_ms`, `ensemble_ms`, `rerank_ms`, `explain_ms`, `total_ms`) và trả về cho giao diện.

### 5.9 Giải thích

Tầng giải thích rule-based + AI (RAG, Gemini) đã gỡ ngày 07/12/2026. Lời giải thích hiện là bằng chứng do engine lai tính trực tiếp – xem [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md).

---

## 6. Cơ sở dữ liệu

### 6.1 Thông tin chung

| Hạng mục | Giá trị |
|---|---|
| Hệ quản trị | PostgreSQL 17.10 (service `postgresql-x64-17`, port 5432) + extension **pgvector 0.8.7** |
| Database | `courserec` (UTF-8), tạo bởi `init_db` |
| Kết nối | SQLAlchemy 2 + **psycopg 3** (`postgresql+psycopg://`), kiểu `Vector` từ gói `pgvector`; cấu hình `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD` trong `.env` |
| Định nghĩa bảng | [backend/app/db/models.py](backend/app/db/models.py). DDL sinh tự động ra [database/schema.sql](database/schema.sql) |
| Kiểu dữ liệu | Văn bản dùng `VARCHAR(n)` / `TEXT` (UTF-8, hỗ trợ tiếng Việt), thời gian dùng `TIMESTAMP` UTC, **vector dùng `vector(1024)`** |

### 6.2 Sơ đồ quan hệ

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "edgeLabelBackground": "#FFFFFF"}}}%%
erDiagram
  users ||--o| learner_profiles : ""
  users ||--o{ profile_skills : ""
  users ||--o{ interactions : ""
  users ||--o{ saved_courses : ""
  users ||--o{ activity_logs : ""
  users ||--o{ search_logs : ""
  users ||--o{ recommendation_runs : ""
  recommendation_runs ||--|{ recommendation_items : ""
  courses ||--o{ interactions : ""
  courses ||--o{ saved_courses : ""
  courses ||--o{ course_skills : ""
  skills  ||--o{ course_skills : ""
  courses ||--o{ course_categories : ""
  courses ||--o{ course_embeddings : ""
  courses ||--o{ recommendation_items : ""
```

### 6.3 Mười lăm bảng, chia theo nhóm

**Nhóm 1: Người dùng và hồ sơ**

| Bảng | Nội dung | Cột đáng chú ý |
|---|---|---|
| `users` | Tài khoản | `email` (unique), `password_hash` (bcrypt), `role` (`user`/`admin`), `is_active`, `is_dataset_user`, `dataset_user_id` (userId gốc trong bộ dữ liệu, dùng để tra NCF) |
| `learner_profiles` | User Profile (1–1 với users) | `field_of_study`, `interests`, `career_goal` (3 trường dùng cho AI); `learning_history_note` (ghi chú tùy chọn); `education_level`, `current_knowledge`, `learning_goals` (**ngừng dùng**, giữ cột, 0 dòng có dữ liệu); **`profile_text`, `profile_vector`, `career_vector`, `vector_model`, `vector_dim`, `vector_updated_at`** (biểu diễn ngữ nghĩa); `onboarding_completed` |
| `profile_skills` | **Ngừng dùng** (giữ bảng, 0 dòng) | Trước đây lưu kỹ năng tự khai báo (`current`) và Skills to Develop (`desired`); cả hai đã bỏ. API/UI không còn đọc/ghi |

**Nhóm 2: Danh mục khóa học**

| Bảng | Nội dung | Cột đáng chú ý |
|---|---|---|
| `courses` | 178 khóa học từ `khoa_hoc.csv` | `course_key` (courseId gốc); **`vector_index`** (số hàng trong ma trận embedding, là cầu nối giữa DB và AI); `title`, `description`, `content`, `learning_objectives`; **`skills_text` = `ky_nang_dat_duoc`**; `level`, `domain`, `subdomain`; `series`, `series_order`, `prerequisite_source`; `rating`, `enrollment_count`, `learners_in_data`; `embedding_text`; `is_active` (admin ẩn / hiện) |
| `skills` | 1.001 kỹ năng | `name` (unique) |
| `course_skills` | 3.325 liên kết khóa – kỹ năng | `kind` (`gained` = đạt được, `required` = yêu cầu đầu vào) |
| `course_categories` | Lĩnh vực / lĩnh vực con của khóa | Có index để lọc nhanh |
| `course_embeddings` | Embedding của khóa | `vector` (**`vector(1024)`**, pgvector), `norm`, `model_name`, `artifact_sha256` (liên kết với `manifest.json`) |

**Nhóm 3: Hành vi người học**

| Bảng | Nội dung | Cột đáng chú ý |
|---|---|---|
| `interactions` | **Lịch sử học, đầu vào chính của gợi ý** | `status` (`in_progress` / `completed` = đã học; `not_learned` = giữ bản ghi nhưng xem như chưa học), `rating`, `interaction_date` (dùng để tính trọng số gần đây), `source` (`dataset`/`web`), `dataset_split` (`train`/`val`/`test`). 76.381 lượt từ bộ dữ liệu. Unique (user, course) |
| `saved_courses` | Khóa đã lưu | Không ảnh hưởng điểm gợi ý (giống notebook) |
| `activity_logs` | Nhật ký mọi hành động | `event_type`, `course_id`, `detail` |
| `search_logs` | Nhật ký tìm kiếm | `query`, `mode`, `top_k`, `n_results`, `top_course_ids`, `latency_ms` |

**Nhóm 4: Truy vết AI**

| Bảng | Nội dung | Cột đáng chú ý |
|---|---|---|
| `recommendation_runs` | Mỗi lần gợi ý | `preset`, `weights` (JSON), `n_history`, `n_candidates`, `has_profile_vector`, `ncf_available`, `latency_ms`, `artifact_version` |
| `recommendation_items` | Từng khóa trong một lần gợi ý | `rank`, `score`, **`components`** (JSON chứa `raw`, `z` và đóng góp của từng thành phần), dùng để phân tích lại |
| `model_registry` | Phiên bản artifacts | `name`, `version`, `file_name`, `sha256` |

### 6.4 Index

| Index | Phục vụ |
|---|---|
| `ix_users_dataset_user_id`, `ix_users_role` | Đăng nhập demo, quản trị người dùng |
| `uq_interaction_user_course`, `ix_interactions_course` | Lấy lịch sử của một người, thống kê theo khóa |
| `ix_courses_level`, `ix_courses_series` | Lọc theo cấp độ, tra khóa liền trước trong chuỗi |
| `ix_course_skills_skill`, `ix_course_categories_name` | Lọc theo kỹ năng / lĩnh vực |
| `ix_activity_user_time`, `ix_activity_type_time`, `ix_search_user_time`, `ix_recruns_user_time` | Truy vấn nhật ký theo thời gian |

### 6.5 Mối liên hệ giữa DB và AI Engine

```
courses.vector_index  ──►  hàng thứ vector_index trong E, G_bm25, P, pop
courses.course_key    ──►  course_ids.json[vector_index]  (engine kiểm tra khớp khi khởi tạo)
users.dataset_user_id ──►  ncf_users.json  →  hàng embedding người dùng trong NeuMF
interactions          ──►  UserContext.history  →  vector trọng số W   (chỉ status in_progress / completed)
courses.skills_text   ──►  Knowledge & Skills  →  UserContext.current_skills
learner_profiles      ──►  UserContext.profile_vec / career_vec   (cột vector(1024))
course_embeddings     ──►  pgvector <=> (Semantic Search, Similar Courses); trùng ma trận E của engine
```

Khi khởi tạo, engine kiểm tra rằng số khóa trong DB bằng số hàng của artifacts, và mỗi `course_key` khớp với `course_ids.json`. Nếu lệch, engine từ chối chạy và API trả `503 engine_unavailable`. Nhờ vậy không thể xảy ra trường hợp gợi ý nhầm khóa.

---

## 7. Backend (FastAPI)

### 7.1 Phân lớp

```
HTTP request
  │
  ▼
middleware (main.py)        đo thời gian → header X-Response-Time-ms, ghi log
  │
  ▼
routes/*.py                 validate bằng Pydantic (schemas.py), phân quyền bằng deps.py
  │
  ▼
services/*.py               nghiệp vụ: đọc/ghi DB, dựng UserContext, gọi engine, ghi log
  │            │
  ▼            ▼
SQLAlchemy    AIRuntime ──► RecommenderEngine + TextEncoder (recsys/)
  │
  ▼
PostgreSQL + pgvector   (vector_store.py: truy hồi cosine <=>)
```

### 7.2 Nhóm API

Danh sách đầy đủ ở [docs/API.md](docs/API.md). Swagger tương tác ở `http://127.0.0.1:8000/docs`.

| Router | Prefix | Quyền | Nội dung |
|---|---|---|---|
| [auth.py](backend/app/api/routes/auth.py) | `/api/auth` | Công khai / đăng nhập | register, login, demo-accounts, demo-login, me, đổi mật khẩu, logout |
| [learner.py](backend/app/api/routes/learner.py) | `/api/me` | Người dùng đăng nhập | profile, representation, courses (lịch sử học), saved, activity, searches, dashboard |
| [catalog.py](backend/app/api/routes/catalog.py) | `/api` | Công khai (cá nhân hóa nếu đã đăng nhập) | courses, facets, chi tiết, profile-options, **search**, **recommendations**, insights, presets, **benchmark**, runs |
| [admin.py](backend/app/api/routes/admin.py) | `/api/admin` | Chỉ admin | stats, users, courses, activity, system, reload-engine, **manual-test** |
| [main.py](backend/app/main.py) | `/api/health` | Công khai | Trạng thái DB, engine, encoder |

### 7.3 Xác thực và bảo mật

| Hạng mục | Cách làm | File |
|---|---|---|
| Mật khẩu | bcrypt (12 rounds), có kiểm tra độ mạnh | [security.py](backend/app/core/security.py) |
| Phiên đăng nhập | JWT HS256, hết hạn sau 8 giờ. Client gửi header `Authorization: Bearer …` | security.py, [deps.py](backend/app/api/deps.py) |
| Phân quyền | `current_user` (bắt buộc đăng nhập), `optional_user` (không bắt buộc), `admin_user` (chỉ admin) | deps.py |
| Tài khoản bị khóa | `is_active = 0` thì trả `403 inactive_user` | deps.py |
| Đăng nhập demo | Chỉ bật khi `ENV=development` | auth.py |
| Bảo vệ dữ liệu gốc | Không cho xóa lượt học có `source = dataset` (trả `409 dataset_history`); muốn bỏ khỏi lịch sử thì chuyển sang `not_learned` | interaction_service.py |
| CORS | Chỉ cho phép các origin trong `CORS_ORIGINS` | main.py |

### 7.4 Xử lý lỗi thống nhất

Mọi lỗi được trả về theo cùng một định dạng ([errors.py](backend/app/core/errors.py)):

```json
{ "error": { "code": "validation_error", "message": "Dữ liệu không hợp lệ", "details": { ... } } }
```

| HTTP | Mã lỗi | Khi nào |
|---|---|---|
| 401 | `not_authenticated`, `invalid_token`, `token_expired`, `bad_credentials` | Chưa đăng nhập, token sai hoặc hết hạn, sai mật khẩu |
| 403 | `forbidden`, `inactive_user`, `demo_disabled` | Không đủ quyền |
| 404 | `not_found` | Không có tài nguyên, hoặc khóa học đang bị ẩn |
| 409 | `email_taken`, `dataset_history` | Xung đột dữ liệu |
| 422 | `validation_error`, `weak_password` | Dữ liệu vào sai |
| 500 | `database_error`, `internal_error` | Lỗi câu lệnh SQL hoặc lỗi không lường trước (có ghi stacktrace) |
| 503 | `database_unavailable`, `model_unavailable`, `engine_unavailable` | Mất kết nối DB, không nạp được BGE-M3, artifacts chưa sẵn sàng |

Hệ thống **suy giảm có kiểm soát**: khi mô hình BGE-M3 chưa tải được, chỉ các chức năng cần mã hóa văn bản bị ảnh hưởng. Các chức năng còn lại vẫn chạy bình thường, gồm tìm kiếm từ khóa, danh mục khóa học, lịch sử học và gợi ý cho người đã có vector hồ sơ.

### 7.5 Vòng đời server

1. Lifespan trong [main.py](backend/app/main.py) chạy khi server khởi động.
2. Nó mở một **luồng nền** để nạp BGE-M3 (`runtime.preload()`). Server nhận request ngay, không phải chờ.
3. Request đầu tiên cần engine sẽ dựng `RecommenderEngine` (lazy, có lock):
   - `artifacts.load()` đọc các file `.npy` và `.pt`, kiểm tra sha256 với `manifest.json` và kiểm tra kích thước.
   - Engine đọc 178 khóa từ DB để tạo `CourseMeta`.
   - Engine dựng bảng khóa liền trước cho các khóa `spec_prev`, rồi dựng bộ chỉ mục BM25 cho tìm kiếm.
4. `/api/health` cho biết DB, engine và encoder đã sẵn sàng chưa. `run.bat` dựa vào endpoint này để biết khi nào mở trình duyệt. Thanh trạng thái "AI engine sẵn sàng" trên giao diện cũng đọc endpoint này.
5. Admin có thể gọi `POST /api/admin/system/reload-engine` để nạp lại artifacts mà không cần khởi động lại server.

### 7.6 Logging

- Log được ghi ra stdout và `backend/logs/app.log` (UTF-8).
- Mỗi request được ghi kèm method, path, mã trạng thái và thời gian xử lý.
- Mỗi lần tìm kiếm và gợi ý còn được ghi vào DB (`search_logs`, `recommendation_runs`) để admin thống kê.

---

## 8. Frontend (React)

### 8.1 Công nghệ và tổ chức

| Thành phần | Vai trò |
|---|---|
| **Vite 5** | Dev server ở cổng 5173. Proxy `/api` sang `127.0.0.1:8000` nên frontend và backend dùng chung origin, không bị CORS |
| **React Router** | Định tuyến trong [App.tsx](frontend/src/App.tsx). `RequireAuth` chặn trang cần đăng nhập. `RequireAuth admin` chặn trang Quản trị |
| **React Query** | Gọi API, cache, tự làm mới. Sau khi người dùng hoàn thành hoặc lưu khóa, các truy vấn liên quan (gợi ý, dashboard, lịch sử) được làm mới để giao diện cập nhật ngay |
| **axios** ([client.ts](frontend/src/api/client.ts)) | Tự gắn JWT (lưu trong `localStorage`), chuẩn hóa lỗi từ `{error: {...}}` thành thông báo tiếng Việt. Khi token hết hạn, sai hoặc tài khoản bị khóa (401) thì xóa token và chuyển về trang đăng nhập |
| **endpoints.ts** | Mỗi API là một hàm có kiểu rõ ràng, dùng kiểu trong [types/index.ts](frontend/src/types/index.ts) |
| **Tailwind CSS** | Giao diện responsive |
| **Recharts** | Biểu đồ ở Dashboard, Technical Demo, Quản trị |

### 8.2 Hooks và component dùng chung

| File | Vai trò |
|---|---|
| [useAuth.tsx](frontend/src/hooks/useAuth.tsx) | Context đăng nhập: lưu token trong `localStorage`, cung cấp `user`, `login`, `logout` |
| [useToast.tsx](frontend/src/hooks/useToast.tsx) | Thông báo nổi (thành công / lỗi) |
| [useCourseActions.ts](frontend/src/hooks/useCourseActions.ts) | Các thao tác bắt đầu học, hoàn thành, lưu, bỏ lưu, kèm làm mới cache |
| [ui.tsx](frontend/src/components/ui.tsx) | Bộ UI dùng chung: Button, Card, Badge, Tabs, Pagination, Spinner, ErrorState, Stat, PageHeader… |
| [CourseCard.tsx](frontend/src/components/CourseCard.tsx) | Thẻ khóa học dùng ở mọi danh sách |
| [Recommendation.tsx](frontend/src/components/Recommendation.tsx) | Thẻ gợi ý: điểm phù hợp, lý do, kỹ năng, cảnh báo, panel "Vì sao khóa học này được gợi ý?" với thanh đóng góp từng thành phần |
| [TagInput.tsx](frontend/src/components/TagInput.tsx) | Nhập nhiều giá trị (sở thích, kỹ năng), có gợi ý lấy từ dữ liệu thật |
| [AppLayout.tsx](frontend/src/layouts/AppLayout.tsx) | Sidebar điều hướng, thông tin tài khoản, chỉ báo trạng thái AI engine |

---

## 9. Các luồng hoạt động từ đầu đến cuối

### 9.1 Người dùng mới: từ cold-start đến gợi ý cá nhân hóa

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#475569", "signalTextColor": "#0F172A", "labelBoxBkgColor": "#EDE9FE", "labelBoxBorderColor": "#7C3AED", "labelTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A"}}}%%
sequenceDiagram
  participant U as Learner
  participant FE as Frontend
  participant API as FastAPI
  participant PS as profile_service
  participant ENC as BGE-M3
  participant E as Engine
  participant DB as PostgreSQL
  rect rgb(248, 250, 252)
  U->>FE: Register
  FE->>API: POST /api/auth/register
  API->>DB: INSERT users (bcrypt) + activity_logs
  API-->>FE: JWT
  U->>FE: Open "Recommended Courses" (chưa có hồ sơ)
  FE->>API: GET /api/recommendations
  API->>E: recommend(ctx rỗng)
  E-->>API: chỉ MostPop hoạt động, cold_start = true
  API-->>FE: Top-K + banner cold start
  U->>FE: Khai báo User Profile
  FE->>API: PUT /api/me/profile
  API->>PS: lưu Field of Study, Interests, Career Goal
  PS->>ENC: encode("Field of study: … Interests: … Career goal: …")
  ENC-->>PS: vector 1.024 chiều
  PS->>DB: UPDATE learner_profiles.profile_vector
  U->>FE: Open "Recommended Courses"
  FE->>API: GET /api/recommendations
  API->>PS: build_context: User Profile, vector, Knowledge & Skills, lịch sử
  API->>E: recommend(ctx)
  E-->>API: User Profile (BGE) + MostPop hoạt động, kèm giải thích
  API->>DB: recommendation_runs + recommendation_items
  API-->>FE: Top-K + lý do + timings
  end
```

### 9.2 Hoàn thành một khóa: gợi ý thay đổi ngay

1. Người học nhấn **Completed** ở trang chi tiết khóa. Frontend gọi `POST /api/me/courses` với `{course_id, status: "completed", rating}`.
2. `interaction_service.enroll` ghi vào `interactions` (`source = web`, ngày hôm nay) và ghi log `complete`.
3. React Query làm mới các truy vấn gợi ý, dashboard, lịch sử và User Profile. **Knowledge & Skills** có thêm kỹ năng của khóa này.
4. Ở lần gợi ý tiếp theo, lịch sử có thêm khóa mới:
   - Khóa vừa học bị loại khỏi danh sách.
   - Khóa vừa học có trọng số gần đây = 1.
   - Các model **BM25, BGE và Markov Order-1** bắt đầu có tín hiệu.
   - Xuất hiện lý do mới dạng *"x% người học khóa A học tiếp ngay khóa này"*.
   - Nếu khóa vừa học là khóa *n* trong một chuỗi, khóa *n+1* không còn bị loại vì thiếu khóa trước.

### 9.3 Tìm kiếm ngữ nghĩa

1. Người học nhập *"tôi muốn học phân tích dữ liệu bằng Python"*, chọn chế độ **Compare**. Frontend gọi `POST /api/search`.
2. `search_service` dựng `mask` theo các bộ lọc. Nếu người dùng đã đăng nhập, mask có thể loại khóa đã học.
3. Nhánh ngữ nghĩa: BGE-M3 mã hóa truy vấn; `vector_store.nearest_courses` truy vấn pgvector (`ORDER BY vector <=> q`) chọn Top-K theo cosine.
4. Nhánh từ khóa: `engine.keyword_search` chọn Top-K theo BM25. Truy vấn tiếng Việt thường ít hoặc không khớp từ khóa nào, điều này cho thấy rõ lợi thế của biểu diễn ngữ nghĩa.
5. Hệ thống ghi `search_logs` (kèm thời gian xử lý) và `activity_logs`, rồi trả kết quả kèm thời gian mã hóa và truy hồi.

### 9.4 Admin ẩn một khóa học

1. Admin gọi `PATCH /api/admin/courses/{id}` với `{is_active: false}`.
2. Khóa bị ẩn ngay ở mọi nơi: danh mục, chi tiết (trả 404), tìm kiếm (bị loại bởi `mask`) và gợi ý (bị loại ở bước tái xếp hạng với lý do "Khóa học đang tạm ẩn").
3. Test `test_hidden_course_excluded_everywhere` kiểm tra hành vi này.

### 9.5 Người học của bộ dữ liệu

1. Đăng nhập nhanh bằng một tài khoản demo, ví dụ `learner<userId>@dataset.local`.
2. Người học này đã có lịch sử thật trong `interactions` (`source = dataset`) và có `dataset_user_id` nằm trong `ncf_users.json`.
3. Vì vậy **đủ 6 model** hoạt động, kể cả NCF.
4. Test `test_dataset_user_reproduces_notebook_scoring` kiểm tra rằng điểm của người này khớp với cách chấm của notebook.

### 9.6 Manual test: gợi ý lại khóa học cuối cùng

1. `python -m scripts.manual_rec_test apply` chọn 3 người học thật theo quy tắc xác định (không dựa vào kết quả gợi ý), rồi:
   - ghi backup trạng thái gốc;
   - chuyển **khóa học cuối cùng** của mỗi người sang `not_learned`;
   - ghi `TEST_USER_n_ID` / `TEST_USER_n_COURSE_ID` vào `backend/.env`.
2. Lịch sử của 3 người này giảm 1 khóa. Khóa đó quay lại tập ứng viên và Knowledge & Skills được tính lại.
3. `report` (hoặc Admin → System → Manual Recommendation Test) chạy engine với cấu hình mặc định và trả về hạng của khóa. **Kết quả: hạng 4, 1 và 1 trong Top-10.**
4. Phân tích đóng góp từng model, lưu ý data leakage (artifacts được build trên toàn bộ dữ liệu) và cách rollback: [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md).

---

## 10. Dữ liệu, artifacts và kiểm chứng với notebook

### 10.1 Dữ liệu nguồn

Thư mục `D:\DATN\data_Final` chỉ được đọc. Nó chứa các file CSV đã dùng trong notebook:

- Bảng khóa học (`khoa_hoc.csv`, 178 khóa).
- Bảng hồ sơ người học (14.237 người).
- Bảng lượt học đã chia train / val / test (76.381 lượt).

### 10.2 Artifacts

Artifacts được tạo bởi [build_artifacts.py](backend/scripts/build_artifacts.py). Bước mã hóa khóa học mất khoảng 8 phút, bước huấn luyện NCF mất khoảng 3 phút, đều trên CPU.

| File | Nội dung | Kích thước |
|---|---|---|
| `course_ids.json` | Thứ tự 178 courseId, quy định hàng của mọi ma trận | 4,6 KB |
| `course_emb_bge-m3_firstp.npy` | Ma trận E (178 × 1.024, float32, chuẩn hóa L2) | 0,7 MB |
| `G_bm25.npy` | Ma trận BM25 khóa × khóa (178 × 178) | 124 KB |
| `transition.npy` | Ma trận Markov Order-1 P (178 × 178) | 124 KB |
| `popularity.npy` | log(1 + số lượt học), 178 giá trị | < 1 KB |
| `ncf_neumf.pt` | Trọng số mạng NeuMF (f = 64, 24 epoch, 4 mẫu âm cho mỗi mẫu dương) | 11 MB |
| `ncf_users.json` | Ánh xạ userId → chỉ số người dùng trong NeuMF | 0,26 MB |
| `manifest.json` | sha256, kích thước và cấu hình của từng file | – |
| `parity_report.json` | Kết quả kiểm chứng so với notebook | – |

Cả 4 bước đều giữ nguyên notebook. Riêng **Markov Order-1, MostPop và NCF** khác ở **dữ liệu dùng để học**:

- Trong notebook, ba thành phần này được tính lại **theo từng quý**, để khi đánh giá không nhìn thấy dữ liệu tương lai.
- Ở production, hệ thống dùng **toàn bộ** lượt học đã quan sát, với cùng công thức và cùng siêu tham số.

### 10.3 Kiểm chứng tái lập

[verify_notebook_parity.py](backend/scripts/verify_notebook_parity.py) chạy lại đúng giao thức đánh giá của notebook (tách val/test, xếp hạng toàn bộ khóa chưa học, tính nDCG@10, HR@10, MRR) bằng chính code của `recsys/`:

| Thành phần | Tập | nDCG@10 của hệ thống | nDCG@10 của notebook | Chênh lệch |
|---|---|---|---|---|
| BM25 | val | 0.5029 | 0.5029 | **0** |
| Markov Order-1 | test | 0.6225 | 0.6225 | **0** |
| BGE | val | 0.4355 | 0.4360 | 0.0005 |
| User Profile (BGE) | val | 0.1415 | 0.1410 | 0.0005 |

- Chênh lệch 0.0005 của BGE và User Profile (BGE) là do mã hóa bằng fp32 trên CPU, trong khi notebook mã hóa bằng fp16 trên GPU (Colab).
- Nếu dùng lại file embedding cache từ Colab (`build_artifacts --emb-from <file>`), kết quả sẽ khớp 100%.
- Cấu hình hybrid cuối cùng có kết quả notebook: **test nDCG@10 = 0.6258, HR@10 = 0.7804, MRR = 0.5837**.

### 10.4 Import vào PostgreSQL

1. [init_db.py](backend/scripts/init_db.py) tạo database `courserec` nếu chưa có, chạy `CREATE EXTENSION vector`, tạo 15 bảng và xuất `schema.sql`. Tùy chọn `--reset` tạo lại toàn bộ bảng.
2. [import_data.py](backend/scripts/import_data.py) bulk insert bằng `fast_executemany`, mất khoảng 10 giây. Script:
   - Kiểm tra thứ tự `khoa_hoc.csv` khớp với `course_ids.json` trước khi ghi.
   - Giải mã thực thể HTML (`&amp;` thành `&`) và chuẩn hóa chuỗi rỗng thành NULL.
   - Nhập 178 khóa, 1.001 kỹ năng, 14.237 người học (kèm hồ sơ và vector) và 76.381 lượt học.
   - Tạo tài khoản admin từ `.env`.
   - Dùng chung một hash bcrypt của `DEMO_PASSWORD` cho các tài khoản demo, vì băm riêng 14.237 lần sẽ mất khoảng 1 giờ.

---

## 11. Cấu hình và vận hành

### 11.1 Biến môi trường (`backend/.env`)

| Nhóm | Biến | Ý nghĩa |
|---|---|---|
| Ứng dụng | `ENV`, `LOG_LEVEL`, `CORS_ORIGINS` | `ENV=development` bật đăng nhập demo |
| PostgreSQL | `DB_HOST`, `DB_PORT`, `DB_NAME` | Mặc định `localhost`, `5432`, `courserec` |
| | `DB_USER`, `DB_PASSWORD` | Tài khoản PostgreSQL (mặc định `postgres`) |
| | `DATABASE_URL` | Nếu đặt (`postgresql+psycopg://...`), ghi đè toàn bộ các biến `DB_*` ở trên |
| Bảo mật | `JWT_SECRET`, `JWT_EXPIRE_MINUTES` | Secret ký token (bắt buộc đổi), thời hạn token |
| AI | `ARTIFACTS_DIR`, `DATA_DIR`, `PRELOAD_MODEL`, `HF_OFFLINE` | Đường dẫn artifacts và dữ liệu; nạp mô hình khi khởi động; chạy offline với cache HuggingFace |
| Tài khoản | `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `DEMO_PASSWORD` | Tài khoản admin và mật khẩu chung của tài khoản demo |
| Manual test | `RECOMMENDATION_TEST_ENABLED`, `RECOMMENDATION_TEST_TOP_N`, `TEST_USER_n_ID`, `TEST_USER_n_COURSE_ID` (n = 1..3) | Do `manual_rec_test apply` ghi vào; chỉ chứa `users.id` / `courses.id`, không chứa secret |

### 11.2 Chạy hệ thống

| Cách | Mô tả |
|---|---|
| **[run.bat](run.bat)** (khuyên dùng) | Nhấp đúp. Script lần lượt: kiểm tra venv, `.env`, npm, service PostgreSQL (tự khởi động nếu có quyền admin) và extension pgvector; kiểm tra cổng 8000 và 5173 còn trống; chạy `npm install` lần đầu; mở 2 cửa sổ **CourseRec Backend** và **CourseRec Frontend**; chờ `/api/health` báo BGE-M3 sẵn sàng; mở trình duyệt ở `http://localhost:5173` |
| **[stop.bat](stop.bat)** | Dừng các tiến trình đang chiếm cổng 8000/5173 và đóng hai cửa sổ trên |
| Thủ công | Xem [README.md](README.md) mục 5 (`uvicorn` và `npm run dev`) |

| Địa chỉ | Nội dung |
|---|---|
| `http://localhost:5173` | Giao diện web |
| `http://127.0.0.1:8000/docs` | Swagger UI |
| `http://127.0.0.1:8000/api/health` | Trạng thái hệ thống |

### 11.3 Cài đặt từ đầu trên máy mới

Chi tiết từng lệnh có trong [README.md](README.md).

1. Tạo venv và cài thư viện Python.
2. Chạy `npm install` cho frontend.
3. Tạo `backend/.env` từ `.env.example`.
4. Chạy `python -m scripts.init_db`.
5. Chạy `python -m scripts.build_artifacts`. Bước này có thể bỏ qua nếu đã có sẵn thư mục `artifacts/`.
6. Chạy `python -m scripts.verify_notebook_parity --profile` (không bắt buộc).
7. Chạy `python -m scripts.import_data`.
8. Chạy `run.bat`.
9. (Tùy chọn) Chạy `python -m scripts.manual_rec_test apply` để thiết lập manual test.

---

## 12. Kiểm thử

```powershell
cd backend;  .venv\Scripts\python -m pytest -q      # 42 test
cd frontend; npm run typecheck; npm run build
```

| File | Nhóm | Ví dụ test |
|---|---|---|
| [test_recsys.py](backend/tests/test_recsys.py) (19 test) | **Engine và công thức** | Trọng số gần đây khớp notebook; z-score bỏ qua khóa đã học và xử lý thành phần hằng số; ensemble là tổng có trọng số; hạng giữa khi bằng điểm; định dạng văn bản hồ sơ; trọng số đúng cấu hình notebook; kiểm tra sha256 và phát hiện file bị sửa; cold start chỉ còn MostPop; loại khóa đã học; lọc khóa thiếu khóa trước trong chuỗi; học hết khóa thì trả rỗng; tổng đóng góp bằng điểm lai; người học của bộ dữ liệu tái lập điểm notebook; báo cáo parity nằm trong ngưỡng; **tên hiển thị / nhóm của model đúng chuẩn và trọng số không đổi; chuẩn hóa nhãn kỹ năng (null, rỗng, HTML)** |
| [test_api.py](backend/tests/test_api.py) (23 test) | **Tích hợp API ↔ PostgreSQL/pgvector ↔ engine** | Validate đăng ký; email trùng, sai mật khẩu; thiếu hoặc sai token; user thường không vào được admin; luồng đầy đủ của người dùng mới; xóa hồ sơ thì xóa vector; người học dataset có NCF; không xóa được lịch sử gốc; preset sai; tìm kiếm tiếng Việt; tìm từ khóa không khớp trả rỗng; lọc và phân trang; lưu / bỏ lưu; các endpoint admin; khóa ẩn bị loại ở mọi nơi; mất DB trả 503; mô hình lỗi trả 503; **User Profile không còn trường đã bỏ; Knowledge & Skills đúng bằng hợp `ky_nang_dat_duoc` của khóa đã học và đổi theo khi chuyển Not Learned; khóa `not_learned` quay lại tập ứng viên và bộ lọc tìm kiếm; endpoint benchmark và tên model; endpoint manual-test (quyền admin)** |

Test tích hợp chạy trên database thật. Các tài khoản tạm có tiền tố `pytest_` và được [conftest.py](backend/tests/conftest.py) dọn sạch sau khi chạy.

---

## 13. Giới hạn đã biết

| Giới hạn | Giải thích / hướng mở rộng |
|---|---|
| NCF chỉ có điểm cho 14.237 người học của bộ dữ liệu | Người dùng web mới có z(NCF) = 0, các thành phần khác vẫn hoạt động. Có thể chạy lại `build_artifacts` định kỳ để huấn luyện lại với dữ liệu mới |
| Markov Order-1, MostPop và NCF không tự cập nhật theo lượt học mới hoặc trạng thái `not_learned` | Chúng là artifacts offline. Lịch sử của từng người thì được dùng ngay, nhưng thống kê cộng đồng chỉ đổi khi build lại artifacts |
| Lọc tiên quyết cứng chỉ áp dụng cho nguồn `spec_prev` | Một số khóa có nguồn tiên quyết `text` (mô tả tự do) vẫn có thể được gợi ý cho người mới. Với các khóa này, hệ thống chỉ hiển thị cảnh báo "Prerequisite skills" |
| Manual test có data leakage | NCF / Markov đã thấy chính lượt học bị chuyển `not_learned` khi build artifacts, nên hạng trong manual test là lạc quan. Thước đo khái quát hóa đúng nghĩa là kết quả notebook (HR@10 = 0.7804). Xem [RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md) |
| Truy hồi pgvector là exact, chưa dùng chỉ mục ANN | Phù hợp với 178 khóa. Khi số khóa lên hàng chục nghìn, thêm `CREATE INDEX ... USING hnsw (vector vector_cosine_ops)` và chỉnh `hnsw.ef_search`; chỉ cần sửa trong `vector_store.py` |
| pgvector phải cài thủ công trên Windows | PostgreSQL 17 bản EDB không kèm pgvector; chạy `install-pgvector.ps1` một lần với quyền Administrator |
| BGE-M3 chạy trên CPU | Mã hóa một truy vấn mất khoảng vài trăm ms. Có thể chạy trên GPU nếu có |

---

## 14. Tra cứu nhanh: muốn sửa X thì mở file nào

| Muốn… | Mở file |
|---|---|
| Xem hoặc đối chiếu tham số với notebook | [backend/recsys/config.py](backend/recsys/config.py) |
| Hiểu công thức một thành phần | [backend/recsys/components.py](backend/recsys/components.py) |
| Sửa luật tái xếp hạng hoặc câu giải thích | [backend/recsys/engine.py](backend/recsys/engine.py) (`recommend`, `_explain`) |
| Thêm cấu hình so sánh trên trang Technical Demo | [backend/recsys/presets.py](backend/recsys/presets.py) (chỉ dùng cấu hình có trong notebook) |
| Thêm hoặc sửa bảng | [backend/app/db/models.py](backend/app/db/models.py), rồi chạy `python -m scripts.init_db` |
| Thêm API | `backend/app/api/routes/*.py` (route) + `backend/app/services/*.py` (nghiệp vụ) + [schemas.py](backend/app/schemas.py) |
| Đổi cách dựng ngữ cảnh người học / Knowledge & Skills | [backend/app/services/profile_service.py](backend/app/services/profile_service.py) (`build_context`, `knowledge_skills`) |
| Đổi tên hiển thị của model | [backend/recsys/config.py](backend/recsys/config.py) (`COMPONENT_LABELS`, `COMPONENT_GROUP`) và `COMP_SHORT` trong [Recommendation.tsx](frontend/src/components/Recommendation.tsx) |
| Định nghĩa "đã học" | `LEARNED_STATUSES` trong [backend/app/db/models.py](backend/app/db/models.py) |
| Manual test | [backend/scripts/manual_rec_test.py](backend/scripts/manual_rec_test.py), [manual_test_service.py](backend/app/services/manual_test_service.py) |
| Đổi cấu hình kết nối DB / JWT | `backend/.env` (mẫu ở [.env.example](backend/.env.example)) và [core/config.py](backend/app/core/config.py) |
| Thêm trang giao diện | `frontend/src/pages/` + khai báo route trong [App.tsx](frontend/src/App.tsx) + mục menu trong [AppLayout.tsx](frontend/src/layouts/AppLayout.tsx) |
| Gọi API mới từ frontend | [frontend/src/api/endpoints.ts](frontend/src/api/endpoints.ts) + kiểu trong [types/index.ts](frontend/src/types/index.ts) |
| Sửa giao diện thẻ gợi ý | [frontend/src/components/Recommendation.tsx](frontend/src/components/Recommendation.tsx) |

---

*Tài liệu liên quan:*

- [README.md](README.md): cài đặt và chạy.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): quyết định kiến trúc.
- [docs/DATABASE.md](docs/DATABASE.md): chi tiết lược đồ.
- [docs/API.md](docs/API.md): danh sách endpoint.
- [docs/DEMO.md](docs/DEMO.md): kịch bản trình diễn trước hội đồng.
- [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md): manual test 3 tài khoản.
