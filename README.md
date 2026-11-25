# CourseRec AI – Hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa

Ứng dụng web hoàn chỉnh cho đồ án tốt nghiệp *"Nghiên cứu và xây dựng hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa"*.
Hệ thống tái sử dụng **nguyên vẹn** pipeline và cấu hình đã được chọn trong `Baseline_Final.ipynb`.
Tài liệu giới thiệu toàn bộ hệ thống: [INTRO.md](INTRO.md).

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "primaryColor": "#EEF2FF", "primaryTextColor": "#0F172A", "primaryBorderColor": "#64748B", "lineColor": "#64748B", "textColor": "#0F172A", "clusterBkg": "#F8FAFC", "clusterBorder": "#94A3B8", "edgeLabelBackground": "#FFFFFF"}}}%%
flowchart LR
  UP["User Profile<br/>Field of Study · Interests · Career Goal"] --> CBF
  LH["Learning History<br/>Completed / In Progress"] --> CBF
  LH --> CF
  subgraph CBF["Content-Based Filtering"]
    BM["BM25"]
    BG["BGE"]
    PR["User Profile (BGE)"]
  end
  subgraph CF["Collaborative Filtering"]
    MK["Markov Order-1"]
    NC["NCF"]
  end
  subgraph BL["Baseline"]
    MP["MostPop"]
  end
  CBF --> EN
  CF --> EN
  BL --> EN
  EN["Ensemble<br/>z-score · Σ w·z"] --> RR["Re-ranking<br/>loại đã học / thiếu khóa trước"] --> TOP["Top-K Recommended Courses<br/>+ explanation"]

  classDef input fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef cbf fill:#EDE9FE,stroke:#7C3AED,color:#0F172A
  classDef cf fill:#FFEDD5,stroke:#EA580C,color:#0F172A
  classDef base fill:#F1F5F9,stroke:#64748B,color:#0F172A
  classDef out fill:#DCFCE7,stroke:#16A34A,color:#0F172A
  class UP,LH input
  class BM,BG,PR cbf
  class MK,NC cf
  class MP base
  class EN,RR,TOP out
  style CBF fill:#F8FAFC,stroke:#C4B5FD,color:#0F172A
  style CF fill:#F8FAFC,stroke:#FDBA74,color:#0F172A
  style BL fill:#F8FAFC,stroke:#CBD5E1,color:#0F172A
  linkStyle default stroke:#64748B,stroke-width:1.6px
```

| Method | Group | Model / cấu hình | Trọng số ensemble |
|---|---|---|---|
| BM25 | CBF | k1 = 0.9, b = 1.0, từ đơn + đôi, theo lịch sử học | 0.25 |
| BGE | CBF | `BAAI/bge-m3`, 1.024 chiều, 512 token đầu, theo lịch sử học | 0.25 |
| User Profile (BGE) | CBF | Field of Study + Interests + Career Goal → BGE-M3 | 0.25 |
| NCF | CF | NeuMF, f = 64, wd = 0, 24 epoch | 1.0 |
| Markov Order-1 | CF | P(khóa b ngay sau khóa a) | 1.0 |
| MostPop | Baseline | log(1 + số lượt học) | 0.25 |

- CF = Collaborative Filtering, CBF = Content-Based Filtering, Baseline = phương pháp đối chứng.
- TF-IDF, SBERT và Random có trong notebook nhưng không nằm trong hybrid (trọng số 0 hoặc chỉ để đối chứng). Kết quả test của cả 9 phương pháp hiển thị ở trang **Technical Demo**.
- Mỗi model được chuẩn hóa z theo người học (chỉ trên khóa chưa học) rồi cộng có trọng số. Kết quả notebook: **nDCG@10 test = 0.6258, HR@10 = 0.7804, MRR = 0.5837**.
- Script `verify_notebook_parity.py` chạy lại cùng giao thức đánh giá trên artifacts của backend:
  - BM25 và Markov Order-1 khớp **tuyệt đối**.
  - BGE và User Profile (BGE) lệch **0.0005 nDCG@10**, do mã hóa fp32 trên CPU thay vì fp16 trên GPU.

**User Profile:**

- Field of Study, Interests (hiển thị dạng nhãn), Career Goal.
- **Knowledge & Skills** chỉ đọc, được tổng hợp từ `ky_nang_dat_duoc` của các khóa đã học.
- Đã bỏ Current Education Level, Learning Goals và Skills to Develop.

```
app/
├── run.bat / stop.bat  Chạy / dừng cả backend + frontend
├── backend/            FastAPI + SQLAlchemy + AI engine
│   ├── app/            core (config, security, logging, errors) · db (models) · api/routes · services
│   ├── recsys/         AI Recommendation Engine – module độc lập, không phụ thuộc web/DB
│   ├── scripts/        build_artifacts · init_db · import_data · verify_notebook_parity · manual_rec_test
│   ├── artifacts/      embedding, ma trận BM25, Markov, NCF, manifest (sha256)
│   ├── backups/        backup của manual test (git-ignored)
│   └── tests/          pytest: unit (engine) + integration (API ↔ PostgreSQL/pgvector ↔ engine)
├── frontend/           React 18 + TypeScript + Tailwind + React Query + Recharts
├── database/schema.sql DDL PostgreSQL + pgvector (sinh từ models)
└── docs/               ARCHITECTURE · DATABASE · API · DEMO · RECOMMENDATION_MANUAL_TEST · openapi.json
```

## 1. Yêu cầu môi trường

| Thành phần | Phiên bản đã kiểm thử |
|---|---|
| Windows | 11 |
| Python | 3.11 |
| Node.js | 20 |
| PostgreSQL | 17 (service `postgresql-x64-17`, port 5432) + extension **pgvector 0.8.7** |
| Mô hình | `BAAI/bge-m3` trong cache HuggingFace (khoảng 4,3 GB; nếu chưa có, đặt `HF_OFFLINE=false` để tải lần đầu) |
| RAM | ≥ 8 GB (BGE-M3 trên CPU dùng khoảng 2,3 GB) |

## 2. Cài đặt

```powershell
# Backend
cd D:\DATN\app\backend
python -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # rồi sửa JWT_SECRET, mật khẩu admin/demo, thông tin DB

# Frontend
cd D:\DATN\app\frontend
npm install
```

## 3. Cấu hình database

1. **Cài pgvector một lần** (cần quyền Administrator):

   ```powershell
   powershell -ExecutionPolicy Bypass -File D:\DATN\app\install-pgvector.ps1
   ```

   Script cài Visual Studio Build Tools (C++) nếu máy chưa có, build pgvector **v0.8.7** chính thức từ `github.com/pgvector/pgvector`, rồi copy vào `C:\Program Files\PostgreSQL\17`.
2. Khai báo kết nối trong `backend/.env`: `DB_HOST`, `DB_PORT` (5432), `DB_NAME` (`courserec`), `DB_USER`, `DB_PASSWORD`. Có thể đặt `DATABASE_URL=postgresql+psycopg://...` để ghi đè.
3. Tạo database, bật extension `vector` và tạo bảng: `python -m scripts.init_db`.
4. Nếu đang có dữ liệu ở SQL Server cũ, chuyển toàn bộ (giữ nguyên ID) bằng `python -m scripts.migrate_from_mssql --source "<URL SQL Server>"`. Xem [docs/DATABASE.md](docs/DATABASE.md).

## 4. Tạo artifacts AI và import dữ liệu (tái lập được)

Các lệnh chạy trong `backend/`:

```powershell
.venv\Scripts\python -m scripts.build_artifacts            # khoảng 8 phút mã hóa 178 khóa + 3 phút huấn luyện NCF trên CPU
.venv\Scripts\python -m scripts.verify_notebook_parity --profile   # kiểm chứng so với notebook
.venv\Scripts\python -m scripts.import_data                # khoảng 10 giây; --force để import lại
```

Dữ liệu nguồn nằm ở `D:\DATN\data_Final`; thư mục này chỉ được đọc, không bị sửa.

## 5. Chạy hệ thống

- Nhấp đúp **`run.bat`**:
  - Script kiểm tra môi trường, service PostgreSQL và extension pgvector.
  - Mở 2 cửa sổ: backend `:8000` và frontend `:5173`.
  - Chờ BGE-M3 nạp xong rồi mở trình duyệt.
- **`stop.bat`** dừng cả hai.
- Có thể chạy riêng bằng `start-backend.ps1` / `start-frontend.ps1`.
- Swagger UI: `http://127.0.0.1:8000/docs`.

**Tài khoản**

| Loại | Đăng nhập |
|---|---|
| Admin | `ADMIN_EMAIL` / `ADMIN_PASSWORD` trong `.env` |
| Người học từ bộ dữ liệu (14.237 người) | `learner<userId>@dataset.local` / `DEMO_PASSWORD`. Khi `ENV=development`, trang đăng nhập có nút đăng nhập nhanh |
| 3 tài khoản manual test | Xem `TEST_USER_n_ID` trong `backend/.env` và [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md) |
| Người dùng mới | Tự đăng ký để demo luồng cold start → User Profile → gợi ý |

## 6. Manual Recommendation Test

Kịch bản kiểm thử:

1. Lấy 3 người học thật.
2. Chuyển khóa học cuối cùng của mỗi người từ Learned sang **Not Learned** (`interactions.status = not_learned`; bản ghi được giữ, có backup).
3. Kiểm tra khóa đó có được gợi ý lại không.

**Kết quả:** cả 3 khóa đều nằm trong Top-10, ở hạng **4, 1 và 1**.

```powershell
cd backend
.venv\Scripts\python -m scripts.manual_rec_test select     # xem trước 3 tài khoản (không ghi gì)
.venv\Scripts\python -m scripts.manual_rec_test apply      # backup → đổi trạng thái → ghi khối biến vào .env
.venv\Scripts\python -m scripts.manual_rec_test report     # chạy gợi ý cho 3 case
.venv\Scripts\python -m scripts.manual_rec_test rollback --backup backups\<file>.json --disable-env
```

Biến môi trường dùng cho manual test (chỉ chứa ID, không chứa secret):

| Biến | Ý nghĩa |
|---|---|
| `RECOMMENDATION_TEST_ENABLED` | Bật bảng *Manual Recommendation Test* ở Admin → System và lệnh `report` |
| `RECOMMENDATION_TEST_TOP_N` | N của Top-N (mặc định 10) |
| `TEST_USER_n_ID`, `TEST_USER_n_COURSE_ID` (n = 1..3) | `users.id` và `courses.id` của từng case |

Phân tích đầy đủ, gồm cả lưu ý về data leakage: [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md).

## 7. Kiểm thử

```powershell
cd backend; .venv\Scripts\python -m pytest -q      # 42 test: engine, API, PostgreSQL + pgvector, User Profile, not_learned, tên model
cd frontend; npm run typecheck; npm run build
```

## 8. Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [INTRO.md](INTRO.md) | Giới thiệu toàn bộ hệ thống |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc, pipeline, tên model, User Profile, trạng thái học |
| [docs/DATABASE.md](docs/DATABASE.md) | Sơ đồ quan hệ, mô tả bảng, cột ngừng dùng, index |
| [docs/API.md](docs/API.md) | Danh sách endpoint, định dạng lỗi. Swagger tương tác tại `/docs` |
| [docs/DEMO.md](docs/DEMO.md) | Kịch bản trình diễn trước hội đồng |
| [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md) | Manual test 3 tài khoản: kết quả, phân tích, hướng dẫn, rollback |
