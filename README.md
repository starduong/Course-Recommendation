# CourseRec AI – Hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa

Ứng dụng web hoàn chỉnh cho đồ án tốt nghiệp *"Nghiên cứu và xây dựng hệ thống gợi ý khóa học cá nhân hóa dựa trên biểu diễn ngữ nghĩa"*.
Gợi ý dùng **công thức λ · Markov + BGE-M3 + BM25** theo mục 3b của `BaoCao54_Final_can_bang.ipynb`; **NCF** là chế độ CF
riêng. Phương pháp và kết quả: [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md).

> **Dữ liệu:** catalog **4.114 khóa** (278 khóa của notebook, gồm 100 khóa Udemy, + 3.836 khóa tiếng Anh). DB có **78.512
> người học dataset, 359.642 lượt học thật** – đủ bộ `data_cf_4114` (review Coursera, người học ≥ 3 khóa), phủ 4.095/4.114
> khóa: 20.544 người của tập đánh giá (train/val/test trên 278 khóa giữ nguyên) + 57.968 người bổ sung chỉ có lịch sử (hồ
> sơ trống). **NCF và DB dùng cùng lịch sử** (không gợi ý lại khóa đã học). Chi tiết: [docs/CATALOG_4K.md](docs/CATALOG_4K.md),
> [docs/DEMO.md](docs/DEMO.md).
> Ngành / nghề chỉ nhận giá trị trong danh mục CIP 2020 / O*NET; chunk ngành = định nghĩa CIP, chunk nghề = mô tả O*NET; gợi ý có luật chuỗi, kỹ năng đầu
> vào (luật chỉ loại khóa, thứ tự = điểm giảm dần): [docs/RECOMMENDATION_RULES.md](docs/RECOMMENDATION_RULES.md).

```mermaid
flowchart LR
  UP["User Profile<br/>3 chunk: ngành · sở thích · mục tiêu nghề (mô tả O*NET)"] --> LEX & SEM
  LH["Learning History<br/>Completed"] --> MK & LEX & SEM & NC
  MK["Markov bậc 1<br/>đếm từ bảng interactions"]
  LEX["BM25<br/>54 ô chunk → XGBoost"]
  SEM["BGE-M3<br/>54 ô chunk → XGBoost"]
  MK --> F["Công thức λ<br/>λ·Markov + (1−λ)·[β·BGE-M3 + (1−β)·BM25]"]
  LEX --> F
  SEM --> F
  NC["NCF (NeuMF)<br/>chế độ CF riêng"] -.-> RR
  F --> RR["Lọc (chỉ loại khóa)<br/>chuỗi · kỹ năng đầu vào"] --> TOP["Top-K + bằng chứng (SHAP)"]
```

| Thành phần | Cách tính | Vai trò |
|---|---|---|
| Markov bậc 1 | Xác suất chuyển khóa → khóa, đếm từ `interactions`, trọng số gần đây 0,5^k | λ_u = λmax·n_u/(n_u+μ), μ = 50, λmax = 0,4 |
| BM25 · 54 ô | 6 chunk khóa: 36 ô lịch sử + 18 ô hồ sơ, ghép bằng XGBoost LambdaMART | (1−λ_u)·(1−β), β = 0,5 (chọn trên val, trùng notebook) |
| BGE‑M3 · 54 ô | `BAAI/bge-m3` (1.024 chiều) trên cùng 54 ô, XGBoost | (1−λ_u)·β |
| NCF (NeuMF) | sampled softmax, f = 128, huấn luyện trên Kaggle cho 4.114 khóa; người mới: fold-in | chế độ `cf` |

- Kết quả test (20.544 người, 278 khóa): **hybrid λ nDCG@10 = 0,5507**, HR@10 = 0,7004, MRR = 0,5130. Hybrid hơn Markov
  (+0,011), trọng số cố định (+0,005), BM25 (+0,050) và BGE‑M3 (+0,050); cả bốn so sánh có KTC 95% không chứa 0.
- Đã kiểm chứng build ↔ phục vụ ↔ DB: [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md) §5.
- Vector lưu theo chunk trong PostgreSQL + pgvector: [docs/VECTOR_DB.md](docs/VECTOR_DB.md).
- 5 chế độ trên giao diện: Hybrid · CF · Markov · Lexical · Semantic, kèm so sánh các danh sách cạnh nhau.

**User Profile:**

- Field of Study, Interests (hiển thị dạng nhãn), Career Goal.
- **Knowledge & Skills** chỉ đọc, được tổng hợp từ `ky_nang_dat_duoc` của các khóa đã học.
- Đã bỏ Current Education Level, Learning Goals và Skills to Develop.

```
app/
├── run.bat / stop.bat  Chạy / dừng cả backend + frontend
├── backend/            FastAPI + SQLAlchemy + AI engine
│   ├── app/            core (config, security, logging, errors) · db (models) · api/routes · services
│   ├── recsys/         hybrid/ = công thức λ (Markov, BM25/BGE-M3 54 ô + XGBoost, NCF); encoder.py = bge-m3 dùng chung (tra cứu ngành / nghề)
│   ├── scripts/        init_db · import_data · migrate_* · build_hybrid · extend_hybrid_catalog · publish_cf_kaggle · …
│   ├── artifacts/      taxonomy_*.npy · hybrid/<phiên bản>/ xgb_*.json + ncf.pt + manifest (sha256) · cache/
│   ├── backups/        backup của các script migrate (git-ignored)
│   └── tests/          pytest: unit (engine) + integration (API ↔ PostgreSQL/pgvector ↔ engine)
├── frontend/           React 18 + TypeScript + Tailwind + React Query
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

## 4. Import dữ liệu và xây mô hình lai (tái lập được)

Các lệnh chạy trong `backend/`, theo thứ tự:

```powershell
.venv\Scripts\python -m scripts.import_data                     # courses / users / interactions; --force để import lại
.venv\Scripts\python -m scripts.migrate_taxonomy apply          # danh mục CIP 2020 / O*NET + gán mã hồ sơ (docs/TAXONOMY.md)
.venv\Scripts\python -m scripts.migrate_hybrid apply            # bảng vector theo chunk (docs/VECTOR_DB.md)
.venv\Scripts\python -m scripts.migrate_cf_history apply        # nhập lượt CF của data_cf_4114 cho 20.544 người cũ
.venv\Scripts\python -m scripts.migrate_cf_users apply          # nạp 57.968 người học + 240.508 lượt còn lại của data_cf_4114 (~15 giây)
.venv\Scripts\python -m scripts.encode_bge_m3_chunks            # vector BGE-M3 cho mọi chunk (bộ đệm; CPU ~6 giờ, chạy tiếp được)
.venv\Scripts\python -m scripts.build_hybrid                    # học BM25/XGBoost/μ/β trên 278 khóa + đánh giá (~8 phút)
.venv\Scripts\python -m scripts.extend_hybrid_catalog --from-build logs\hybrid_eval_<ts>.pkl   # xuất bản lên 4.114 khóa + kích hoạt
.venv\Scripts\python -m scripts.backfill_profile_chunks         # chunk hồ sơ + vector BGE-M3 của mọi người học
.venv\Scripts\python -m scripts.publish_cf_kaggle --src D:\DATN\data_cf_4114\ket_qua_kaggle   # thay NCF bằng bản Kaggle mới
```

- `extend_hybrid_catalog` và `publish_cf_kaggle` đều có `--dry-run`; cả hai tạo phiên bản mới trong `rec_model_versions`,
  phiên bản cũ vẫn còn để quay lại.
- Dữ liệu nguồn nằm ở `DATA_DIR`; các thư mục này chỉ được đọc, không bị sửa.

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
| Người học từ bộ dữ liệu (20.544 người) | `learner<userId>@dataset.local` / `DEMO_PASSWORD`. Khi `ENV=development`, trang đăng nhập có nút đăng nhập nhanh |
| 3 tài khoản manual test | Xem `TEST_USER_n_ID` trong `backend/.env` và [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md) |
| Người dùng mới | Tự đăng ký để demo luồng cold start → User Profile → gợi ý |

## 6. Manual Recommendation Test

Kịch bản kiểm thử:

1. Lấy 3 người học thật.
2. Chuyển khóa học cuối cùng của mỗi người từ Learned sang **Not Learned** (`interactions.status = not_learned`; bản ghi được giữ, có backup).
3. Kiểm tra khóa đó có được gợi ý lại không.

**Kết quả với công thức λ** (13/12/2026, phiên bản `hybrid-lambda-20261213-125022`):

| Case | Khóa bị ẩn | Hạng trước tái xếp hạng | Top-10 | Lý do |
|---|---|---:|---|---|
| 1 | Foundations: Data, Data, Everywhere | 43 | Không | Ngoài Top-10, và bị luật kỹ năng đầu vào chặn (thiếu *Curiosity*) |
| 2 | Make the Sale: Build, Launch, and Manage E-commerce Stores | 1 | **Hạng 1** | – |
| 3 | Data Analysis with Python | **1** | Không | Mô hình xếp hạng 1, nhưng luật kỹ năng đầu vào chặn (thiếu *Jupyter*) |

Mô hình xếp khóa đúng lên hạng 1 ở 2/3 case. Chỉ 1/3 case vào Top-10 sau tái xếp hạng, vì luật kỹ năng đầu vào yêu cầu
phủ đủ 100% kỹ năng (`PREREQ_MIN_COVERAGE = 1.0`). Kết quả trước đây (hạng 4, 1, 1) là của phương pháp CombSUM cũ.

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
| `RECOMMENDATION_TEST_ENABLED` | Bật lệnh `python -m scripts.manual_rec_test report` |
| `RECOMMENDATION_TEST_TOP_N` | N của Top-N (mặc định 10) |
| `TEST_USER_n_ID`, `TEST_USER_n_COURSE_ID` (n = 1..3) | `users.id` và `courses.id` của từng case |

Phân tích đầy đủ, gồm cả lưu ý về data leakage: [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md).

## 7. Kiểm thử

```powershell
cd backend; .venv\Scripts\python -m pytest -q      # 82 test: công thức λ, Why this course, Markov, BM25/BGE-M3 54 ô, NCF fold-in, API, PostgreSQL + pgvector, User Profile, CIP/O*NET, not_learned
cd frontend; npm run typecheck; npm run build
```

## 8. Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc, pipeline, tên model, User Profile, trạng thái học |
| [docs/DATABASE.md](docs/DATABASE.md) | Sơ đồ quan hệ, mô tả bảng, cột ngừng dùng, index |
| [docs/API.md](docs/API.md) | Danh sách endpoint, định dạng lỗi. Swagger tương tác tại `/docs` |
| [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md) | Công thức λ · Markov + BGE-M3 + BM25, chế độ NCF: luồng, bằng chứng giải thích, kết quả đánh giá |
| [docs/WHY_THIS_COURSE.md](docs/WHY_THIS_COURSE.md) | Panel "Why this course": từng con số tính ở đâu, ví dụ thật |
| [docs/VECTOR_DB.md](docs/VECTOR_DB.md) | Lưu trữ vector theo chunk (dense BGE-M3 + sparsevec BM25), độ quan trọng 54 ô, phiên bản mô hình |
| [docs/TAXONOMY.md](docs/TAXONOMY.md) | Ngành → CIP 2020, mục tiêu nghề → O*NET-SOC 2019 |
| [docs/DEMO.md](docs/DEMO.md) | Kịch bản trình diễn trước hội đồng |
| [docs/RECOMMENDATION_MANUAL_TEST.md](docs/RECOMMENDATION_MANUAL_TEST.md) | Manual test 3 tài khoản: kết quả, phân tích, hướng dẫn, rollback |
