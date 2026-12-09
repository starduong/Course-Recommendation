# CourseRec AI – Hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa

Ứng dụng web hoàn chỉnh cho đồ án tốt nghiệp *"Nghiên cứu và xây dựng hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa"*.
Gợi ý dùng **Lai CombSUM · CF + từ vựng + ngữ nghĩa** (theo `DaiDien_MoHinh.ipynb`, **đã bỏ Markov** theo yêu cầu 07/12/2026).
Tài liệu giới thiệu toàn bộ hệ thống: [INTRO.md](INTRO.md) · phương pháp: [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md).

> **Catalog 4.014 khóa (08/12/2026):** 178 khóa của `data_Final` + 3.836 khóa tiếng Anh phổ biến nhất (theo số review đã
> crawl). `DATA_DIR=../../data_app_4k`. Lượt học vẫn chỉ có trên 178 khóa cũ → khóa mới được gợi ý nhờ từ vựng / ngữ nghĩa /
> hồ sơ, điểm BPR/NCF trung lập. Cách làm, kết quả đo, ảnh hưởng lưu trữ: [docs/CATALOG_4K.md](docs/CATALOG_4K.md).
> **08/12/2026:** tầng xếp hạng 2 (Learning-to-Rank) đã thử nhưng **không phục vụ** trên 4.014 khóa, MMR đang bật – [docs/RANKER.md](docs/RANKER.md). Ngành / nghề chỉ nhận giá trị trong danh mục; chunk nghề = mô tả O*NET; gợi ý có luật chuỗi, kỹ năng đầu vào, cấp độ – [docs/RECOMMENDATION_RULES.md](docs/RECOMMENDATION_RULES.md).

```mermaid
flowchart LR
  UP["User Profile<br/>3 chunk: ngành · mục tiêu nghề (mô tả O*NET) · sở thích"] --> LEX & SEM
  LH["Learning History<br/>Completed / In Progress"] --> CF & LEX & SEM
  subgraph CF["Collaborative Filtering"]
    IK["ItemKNN"]
    BP["BPR-MF"]
    NC["NCF (NeuMF)"]
  end
  LEX["Từ vựng<br/>BM25 · 36 cặp chunk + hồ sơ"]
  SEM["Ngữ nghĩa<br/>e5-base-v2 · 36 cặp chunk + hồ sơ"]
  CF --> CS["CombSUM<br/>Σ z-score, trọng số bằng nhau"]
  LEX --> CS
  SEM --> CS
  CS --> RR["Re-ranking<br/>chuỗi · kỹ năng đầu vào · cấp độ"] --> TOP["Top-K + bằng chứng"]
```

| Thành phần | Họ | Cách tính | Trọng số |
|---|---|---|---|
| ItemKNN | CF | cosine đồng xuất hiện giữa khóa, theo lịch sử (0,5^k) | 1 |
| BPR-MF | CF | f = 64, chọn trên val; người mới: fold-in | 1 |
| NCF (NeuMF) | CF | f = 64, chọn trên val; người mới: fold-in | 1 |
| Từ vựng | CBF | BM25 trên 6 chunk khóa: 36 cặp + 24 cặp hồ sơ, ghép bằng hồi quy logistic | 1 |
| Ngữ nghĩa | CBF | e5-base-v2 trên cùng các cặp chunk, hồi quy logistic | 1 |

- Kết quả trên dữ liệu ứng dụng (test, 14.237 người): **nDCG@10 = 0,5902, HR@10 = 0,7704, MRR = 0,5399**; hơn CF
  (+0,012) và từng mô hình riêng (khoảng tin cậy 95%). Bỏ Markov làm nDCG@10 giảm 0,031 so với bản có Markov.
- Vector lưu theo chunk trong PostgreSQL + pgvector: [docs/VECTOR_DB.md](docs/VECTOR_DB.md).
- 4 chế độ trên giao diện: Hybrid · CF · Lexical · Semantic + so sánh 4 danh sách cạnh nhau.
- Chức năng Semantic Search (trang `/search`) đã gỡ ngày 07/12/2026; thanh tìm kiếm trên header lọc danh mục khóa học.

**User Profile:**

- Field of Study, Interests (hiển thị dạng nhãn), Career Goal.
- **Knowledge & Skills** chỉ đọc, được tổng hợp từ `ky_nang_dat_duoc` của các khóa đã học.
- Đã bỏ Current Education Level, Learning Goals và Skills to Develop.

```
app/
├── run.bat / stop.bat  Chạy / dừng cả backend + frontend
├── backend/            FastAPI + SQLAlchemy + AI engine
│   ├── app/            core (config, security, logging, errors) · db (models) · api/routes · services
│   ├── recsys/         hybrid/ = mô hình lai (CF, BM25 chunk, e5 chunk, CombSUM); engine.py = chỉ mục tìm kiếm
│   ├── scripts/        init_db · import_data · build_artifacts · build_hybrid · migrate_* · manual_rec_test
│   ├── artifacts/      embedding bge-m3 (tìm kiếm) · hybrid/<phiên bản>/ BPR-MF + NCF · manifest (sha256)
│   ├── backups/        backup của manual test (git-ignored)
│   └── tests/          pytest: unit (engine) + integration (API ↔ PostgreSQL/pgvector ↔ engine)
├── frontend/           React 18 + TypeScript + Tailwind + React Query + Recharts
├── database/schema.sql DDL PostgreSQL + pgvector (sinh từ models)
└── docs/               ARCHITECTURE · DATABASE · API · VECTOR_DB · HYBRID_RECOMMENDER · TAXONOMY · DEMO · RECOMMENDATION_MANUAL_TEST · openapi.json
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
.venv\Scripts\python -m scripts.build_artifacts            # embedding bge-m3 cho tìm kiếm (~8 phút CPU lần đầu)
.venv\Scripts\python -m scripts.import_data                # khoảng 10 giây; --force để import lại
.venv\Scripts\python -m scripts.migrate_taxonomy apply     # danh mục ISCED / O*NET + gán mã hồ sơ (docs/TAXONOMY.md)
.venv\Scripts\python -m scripts.migrate_hybrid apply       # bảng vector theo chunk (docs/VECTOR_DB.md)
.venv\Scripts\python -m scripts.build_hybrid               # mô hình lai: huấn luyện + đánh giá + ghi vector (~20 phút CPU)
```

Dữ liệu nguồn nằm ở `DATA_DIR` (hiện là `D:\DATN\data_app_4k`, 4.014 khóa; trước đó `D:\DATN\data_Final`); các thư mục này
chỉ được đọc, không bị sửa. Mở rộng catalog trên DB đang chạy (không import lại): `migrate_catalog apply` +
`extend_hybrid_catalog` – xem [docs/CATALOG_4K.md](docs/CATALOG_4K.md).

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
cd backend; .venv\Scripts\python -m pytest -q      # 83 test: engine lai, CF, BM25/e5 chunk, API, PostgreSQL + pgvector, User Profile, danh mục ISCED/O*NET, not_learned
cd frontend; npm run typecheck; npm run build
```

## 8. Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [INTRO.md](INTRO.md) | Giới thiệu toàn bộ hệ thống |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc, pipeline, tên model, User Profile, trạng thái học |
| [docs/DATABASE.md](docs/DATABASE.md) | Sơ đồ quan hệ, mô tả bảng, cột ngừng dùng, index |
| [docs/API.md](docs/API.md) | Danh sách endpoint, định dạng lỗi. Swagger tương tác tại `/docs` |
| [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md) | Lai CombSUM · CF + từ vựng + ngữ nghĩa và 3 mô hình đi kèm: luồng, bằng chứng giải thích, kết quả đánh giá |
| [docs/VECTOR_DB.md](docs/VECTOR_DB.md) | Lưu trữ vector theo chunk (dense e5 + sparsevec BM25), hệ số ghép, phiên bản mô hình |
| [docs/TAXONOMY.md](docs/TAXONOMY.md) | Ngành → ISCED-F 2013, mục tiêu nghề → O*NET-SOC 2019 |
| [docs/DEMO.md](docs/DEMO.md) | Kịch bản trình diễn trước hội đồng |
| [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md) | Manual test 3 tài khoản: kết quả, phân tích, hướng dẫn, rollback |
