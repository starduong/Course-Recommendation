# CourseRec AI

Hệ thống gợi ý khóa học cá nhân hóa, kết hợp hành vi học tập (Markov), biểu diễn ngữ nghĩa (BGE-M3) và so khớp từ khóa
(BM25) trên hồ sơ người học và lịch sử học.

> **Nhánh `catalog-278`:** danh mục, dữ liệu, công thức và giao thức chọn tham số đúng notebook
> `BaoCao54_Final_can_bang.ipynb` (278 khóa, 20.544 người học). Công thức λ thêm trần λmax = 0,55; μ = 100, β = 0,5 chọn trên val theo giao thức của
> notebook. Điểm hiển thị là z chuẩn hóa về (−1; 1). Bản 4.114 khóa nằm ở nhánh `main`. Cách chuyển qua lại:
> [docs/CATALOG_278.md](docs/CATALOG_278.md).

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)

## Mục lục

1. [Tính năng](#tính-năng)
2. [Phương pháp gợi ý](#phương-pháp-gợi-ý)
3. [Kết quả đánh giá](#kết-quả-đánh-giá)
4. [Dữ liệu](#dữ-liệu)
5. [Công nghệ](#công-nghệ)
6. [Cấu trúc thư mục](#cấu-trúc-thư-mục)
7. [Cài đặt](#cài-đặt)
8. [Xây dựng dữ liệu và mô hình](#xây-dựng-dữ-liệu-và-mô-hình)
9. [Chạy hệ thống](#chạy-hệ-thống)
10. [Kiểm thử](#kiểm-thử)
11. [Tài liệu](#tài-liệu)

## Tính năng

| Trang | Chức năng |
|---|---|
| **Recommendations** | Top-K khóa học theo 4 chế độ: Hybrid, Markov, Lexical (BM25), Semantic (BGE-M3); tab **Compare** đặt các danh sách cạnh nhau, kèm bảng phân rã điểm z của từng thành phần |
| **Why this course** | Mỗi gợi ý có các câu giải thích sinh từ chính phép tính xếp hạng: điểm và vị trí, mức khớp với ngành / nghề / sở thích, khóa đã học liên quan, số lượt học tiếp, kỹ năng tiên quyết, vị trí trong chuỗi khóa |
| **User Profile** | Ngành (CIP 2020), mục tiêu nghề (O\*NET-SOC), sở thích; *Knowledge & Skills* tự tổng hợp từ các khóa đã học |
| **Courses** | Tìm kiếm, lọc theo lĩnh vực / cấp độ / chuỗi / kỹ năng; trang chi tiết khóa, đánh dấu *Completed* |
| **Learning History** | Lịch sử học; *Not Learned* loại khóa khỏi tính toán mà vẫn giữ bản ghi |
| **Administration** | Quản lý người dùng, ẩn / hiện khóa học, nhật ký tìm kiếm và gợi ý |

Gợi ý chỉ chứa khóa người học đủ điều kiện: khóa đã học, khóa chưa học khóa trước trong chuỗi và khóa thiếu kỹ năng đầu
vào bị loại; các khóa còn lại giữ nguyên thứ tự điểm.

## Phương pháp gợi ý

```
điểm(u, i) = λ_u · z_Markov + (1 − λ_u) · [ β · z_BGE-M3 + (1 − β) · z_BM25 ]

λ_u = λmax · n_u / (n_u + μ)          λmax = 0,55, μ = 100, β = 0,5
```

- `z` là z-score theo từng người học, tính trên các khóa chưa học. Khi hiển thị, cả ba cột z được chia cho cùng một số
  D = max|z| của người đó rồi nhân 0,998, nên mọi giá trị nằm trong (−1; 1); thứ hạng, λ và β không đổi. Khi hiển thị, cả ba cột z được chia cho cùng một số
  D = max|z| của người đó rồi nhân 0,998, nên mọi giá trị nằm trong (−1; 1); thứ hạng, λ và β không đổi.
- `n_u` là số lượt học tiếp (có trọng số gần đây 0,5^k) xuất phát từ các khóa người học đã học.
- Người mới (n_u = 0) được gợi ý hoàn toàn theo nội dung. Khi lịch sử nhiều, trọng số Markov tăng dần nhưng
  không vượt 0,55, nên nội dung luôn giữ ít nhất 45% (trên tập test λ trung vị 0,46).
- μ, β được chọn trên tập validation theo đúng giao thức ô 25 của notebook (TB 6 mức dữ liệu Markov, β ∈ {0; 0,1; …; 1}).
  Trần λmax = 0,55 do nhóm chọn; với trần đó lưới μ ∈ {1 … 1.000} cho μ = 100
  ([docs/CATALOG_278.md §1.1](docs/CATALOG_278.md#11-chọn-μ-β-và-trần-λmax)).

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG1[" "]
    direction LR
    UP["Hồ sơ<br/>ngành · nghề · sở thích"] --> LEX & SEM
    LH["Lịch sử học"] --> MK & LEX & SEM
    MK["Markov bậc 1<br/>đếm từ bảng interactions"] --> F
    LEX["BM25 · 54 ô<br/>XGBoost LambdaMART"] --> F
    SEM["BGE-M3 · 54 ô<br/>XGBoost LambdaMART"] --> F
    F["Công thức λ"] --> RR["Lọc điều kiện<br/>chuỗi · kỹ năng đầu vào"] --> TOP["Top-K + giải thích"]
  end
  style BG1 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

| Thành phần | Cách tính |
|---|---|
| Markov bậc 1 | Xác suất học khóa *i* ngay sau khóa *j*, đếm trực tiếp từ bảng `interactions` và cập nhật khi có lượt học mới |
| BM25 · 54 ô | 6 phần nội dung của khóa × (6 phần của khóa đã học + 3 phần hồ sơ) = 54 ô tương đồng, gộp bằng XGBoost LambdaMART |
| BGE-M3 · 54 ô | Cùng 54 ô, độ tương đồng là cosine của vector `BAAI/bge-m3` (1.024 chiều) |

Chi tiết: [docs/HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md).

## Kết quả đánh giá

Giao thức leave-last-out trên 20.544 người học, 278 khóa: khóa cuối của mỗi người là đáp án test, khóa kế cuối là đáp án
validation; xếp hạng trên mọi khóa chưa học.

| Phương pháp | nDCG@10 | HR@10 | MRR |
|---|---:|---:|---:|
| **Hybrid λ** (λmax = 0,55, μ = 100, β = 0,5) | **0,5548** | 0,6973 | **0,5191** |
| Hybrid λ không trần (μ = 150) | 0,5533 | **0,7022** | 0,5158 |
| Hybrid λ, lưới gốc notebook (μ = 50, không trần) | 0,5507 | 0,7004 | 0,5130 |
| Trọng số cố định (nội dung 0,9) | 0,5457 | 0,6765 | 0,5136 |
| Markov bậc 1 | 0,5392 | 0,6877 | 0,5012 |
| BGE-M3 · 54 ô · XGBoost | 0,5010 | 0,6368 | 0,4683 |
| BM25 · 54 ô · XGBoost | 0,5007 | 0,6319 | 0,4692 |
| MostPop | 0,0875 | 0,1703 | 0,0815 |

Hybrid λ có nDCG@10 cao hơn mọi phương pháp còn lại, và mọi chênh lệch có khoảng tin cậy bootstrap 95% không chứa 0
(hơn Markov +0,0156 [+0,0135; +0,0178], hơn trọng số cố định +0,0092 [+0,0075; +0,0108], hơn lưới gốc μ = 50
+0,0041 [+0,0027; +0,0055], hơn bản không trần μ = 150 +0,0015 [+0,0004; +0,0025]). Đổi lại HR@10 thấp hơn bản không
trần 0,0049: trần giữ nội dung nhiều hơn, khóa đúng lên hạng cao hơn nhưng ít người có khóa đúng trong top-10 hơn.
Chi tiết bản 278 khóa: [docs/CATALOG_278.md §2](docs/CATALOG_278.md#2-kết-quả-test-20544-người-xếp-hạng-mọi-khóa-chưa-học);
phân tích theo nhóm và mức thưa dữ liệu: [docs/HYBRID_RECOMMENDER.md §5](docs/HYBRID_RECOMMENDER.md).

## Dữ liệu

| | Số lượng |
|---|---:|
| Khóa học trong danh mục | 278 (178 Coursera + 100 Udemy), đúng `data_Final_can_bang` |
| Người học trong bộ dữ liệu | 20.544 (14.215 có hồ sơ) |
| Lượt học | 97.719 (train / val / test), phủ đủ 278 khóa |
| Danh mục ngành / nghề | 2.143 mã CIP 2020 · 1.016 nghề O\*NET-SOC 2019 |

Nguồn dữ liệu và cách nạp: [docs/DATABASE.md §7](docs/DATABASE.md#7-nguồn-dữ-liệu-và-luồng-nạp). Danh mục ngành / nghề: [docs/TAXONOMY.md](docs/TAXONOMY.md).

## Công nghệ

| Lớp | Công nghệ |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query |
| Backend | FastAPI, SQLAlchemy 2, Pydantic 2, JWT |
| Cơ sở dữ liệu | PostgreSQL 17, pgvector 0.8.7 (vector dense BGE-M3, sparsevec BM25) |
| Mô hình | BAAI/bge-m3 (sentence-transformers), XGBoost, scikit-learn, NumPy / SciPy |

Phiên bản và vai trò của từng thư viện: [docs/TECH_STACK.md](docs/TECH_STACK.md).

## Cấu trúc thư mục

```
app/
├── backend/
│   ├── app/            API (FastAPI): core, db/models, api/routes, services
│   ├── recsys/hybrid/  Engine gợi ý: Markov, BM25 / BGE-M3 54 ô, XGBoost, công thức λ, giải thích
│   ├── scripts/        Khởi tạo DB, nạp dữ liệu, migration, huấn luyện và xuất bản mô hình
│   ├── artifacts/      Mô hình theo phiên bản (XGBoost, manifest sha256), bộ đệm vector
│   └── tests/          pytest: unit (engine) và integration (API ↔ PostgreSQL ↔ engine)
├── frontend/           Giao diện React + TypeScript
├── database/
│   └── schema.sql      DDL PostgreSQL + pgvector (sinh từ models)
├── docs/               Tài liệu kỹ thuật, OpenAPI
├── run.bat / stop.bat  Chạy / dừng backend và frontend
└── install-pgvector.ps1
```

## Cài đặt

### Yêu cầu

| Thành phần | Phiên bản |
|---|---|
| Hệ điều hành | Windows 11 |
| Python | 3.11 |
| Node.js | 20 |
| PostgreSQL | 17 + pgvector 0.8.7 |
| RAM | ≥ 8 GB (BGE-M3 trên CPU dùng khoảng 2,3 GB) |
| Mô hình | `BAAI/bge-m3` trong cache HuggingFace (khoảng 4,3 GB; đặt `HF_OFFLINE=false` để tải lần đầu) |

### Backend và frontend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env          # điền JWT_SECRET, thông tin DB, mật khẩu admin / demo

cd ..\frontend
npm install
```

### Cơ sở dữ liệu

1. Cài pgvector (một lần, quyền Administrator). Script build pgvector v0.8.7 từ mã nguồn chính thức và cài vào
   PostgreSQL 17:

   ```powershell
   powershell -ExecutionPolicy Bypass -File install-pgvector.ps1
   ```

2. Khai báo kết nối trong `backend/.env`: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
   (hoặc `DATABASE_URL=postgresql+psycopg://...`).
3. Tạo database, bật extension `vector` và tạo bảng:

   ```powershell
   cd backend
   .venv\Scripts\python -m scripts.init_db
   ```

## Xây dựng dữ liệu và mô hình

Chạy trong `backend/`, theo thứ tự. Dữ liệu nguồn đọc từ `DATA_DIR` và không bị sửa.

| # | Lệnh `.venv\Scripts\python -m …` | Việc thực hiện |
|---:|---|---|
| 1 | `scripts.import_data` | Khóa học, người học, lượt học của bộ đánh giá |
| 2 | `scripts.migrate_taxonomy apply` | Danh mục CIP 2020 / O\*NET, gán mã cho hồ sơ |
| 3 | `scripts.migrate_schema_compact apply` | Chỉ khi nâng DB cũ (27 bảng): gộp còn 19 bảng. DB tạo mới bằng `init_db` đã đúng 19 bảng |
| 4 | `scripts.migrate_cf_history apply` | Lượt học bổ sung của 20.544 người học |
| 5 | `scripts.migrate_cf_users apply` | 57.968 người học và 240.508 lượt học còn lại |
| 6 | `scripts.encode_bge_m3_chunks` | Vector BGE-M3 của mọi chunk (có bộ đệm, chạy tiếp được; CPU khoảng 6 giờ) |
| 8 | `scripts.build_hybrid --lambda-max 0.55` | Học BM25, XGBoost; cố định trần λmax = 0,55, chọn μ / β theo giao thức ô 25 của notebook (lưới μ 1–1.000) và xuất báo cáo (khoảng 10 phút). `--no-cap` = không trần; `--notebook-grid` = đúng lưới gốc μ ≤ 50 |
| 8b | `scripts.migrate_catalog_278 apply` | Thu CSDL về 278 khóa / 20.544 người / 97.719 lượt của notebook (tự sao lưu `pg_dump` trước, backend phải tắt); sau đó đặt `DATA_DIR=../../data_Final_can_bang` |
| 9 | `scripts.extend_hybrid_catalog --from-build logs\hybrid_eval_<ts>.pkl` | Xuất bản lên danh mục trong CSDL (278 khóa), kích hoạt và xóa phiên bản cũ trong cùng giao dịch |
| 10 | `scripts.backfill_profile_chunks` | Chunk hồ sơ và vector của mọi người học |

`extend_hybrid_catalog` hỗ trợ `--dry-run`. Bước 8b chạy trên DB 4.114 khóa của nhánh `main` (lược đồ cũ), nên sau nó chạy bước 3 rồi mới tới bước 9.

## Chạy hệ thống

```powershell
run.bat      # kiểm tra PostgreSQL + pgvector, mở backend :8000 và frontend :5173
stop.bat     # dừng cả hai
```

| Địa chỉ | |
|---|---|
| `http://localhost:5173` | Giao diện web |
| `http://127.0.0.1:8000/docs` | Swagger UI |

**Tài khoản**

| Loại | Đăng nhập |
|---|---|
| Quản trị | `ADMIN_EMAIL` / `ADMIN_PASSWORD` trong `backend/.env` |
| Người học trong bộ dữ liệu | `learner<userId>@dataset.local` / `DEMO_PASSWORD`; khi `ENV=development`, trang đăng nhập có 3 tài khoản demo |
| Người dùng mới | Tự đăng ký |

Kịch bản trình diễn: [docs/DEMO.md](docs/DEMO.md).

## Kiểm thử

```powershell
cd backend
.venv\Scripts\python -m pytest -q

cd ..\frontend
npm run typecheck
npm run build
```

Kết quả gần nhất (nhánh `catalog-278`, 24/12/2026): 111/111 test backend đạt. Nội dung từng nhóm test, kiểm thử thủ công trên người học thật và đánh giá
offline: [docs/TESTING.md](docs/TESTING.md).

## Tài liệu

Thứ tự đọc từ tổng quát đến chi tiết:

| # | Tài liệu | Nội dung |
|---:|---|---|
| 1 | [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc tổng thể: thành phần, các lớp, vòng đời mô hình, bảo mật |
| 2 | [TECH_STACK.md](docs/TECH_STACK.md) | Công nghệ, phiên bản và vai trò của từng thư viện |
| 3 | [FUNCTIONAL_FLOWS.md](docs/FUNCTIONAL_FLOWS.md) | Luồng hoạt động của từng chức năng, từ giao diện tới cơ sở dữ liệu |
| 4 | [DATABASE.md](docs/DATABASE.md) | Lược đồ, ràng buộc, chỉ mục, lưu trữ vector, nguồn dữ liệu, bảo trì |
| 5 | [API.md](docs/API.md) | Endpoint, định dạng lỗi, ví dụ response (OpenAPI: [openapi.json](docs/openapi.json)) |
| 6 | [HYBRID_RECOMMENDER.md](docs/HYBRID_RECOMMENDER.md) | Công thức λ, quy trình đánh giá, kết quả, khác biệt so với notebook |
| 7 | [RECOMMENDATION_RULES.md](docs/RECOMMENDATION_RULES.md) | Luật lọc theo chuỗi khóa và kỹ năng đầu vào |
| 8 | [WHY_THIS_COURSE.md](docs/WHY_THIS_COURSE.md) | Cách sinh từng câu giải thích, có ví dụ tính tay |
| 9 | [TAXONOMY.md](docs/TAXONOMY.md) | Chuẩn hóa ngành (CIP 2020) và nghề (O\*NET-SOC) |
| 10 | [TESTING.md](docs/TESTING.md) | Test tự động, kiểm thử thủ công, đánh giá offline |
| 11 | [DEMO.md](docs/DEMO.md) | Kịch bản trình diễn |
| 12 | [THUYET_TRINH.md](docs/report/THUYET_TRINH.md) | Bài thuyết trình 10 phút: lời nói, slide, demo |
| 13 | [PERFORMANCE.md](docs/PERFORMANCE.md) | Tốc độ xử lý đo thật: khởi động, BGE-M3, BM25, gợi ý, pgvector, API, tải đồng thời |
| 14 | [CATALOG_278.md](docs/CATALOG_278.md) | Bản 278 khóa theo notebook (nhánh `catalog-278`): số liệu, cách chọn μ, β và trần λmax, z chuẩn hóa, kết quả, cách quay lại 4.114 khóa |

