# Kiểm thử

Hệ thống được kiểm tra ở bốn mức:

| Mức | Công cụ | Kiểm tra gì |
|---|---|---|
| Test tự động backend | pytest (`backend/tests`) | Thuật toán, engine, API, lược đồ DB, danh mục ngành / nghề |
| Kiểm tra frontend | `tsc`, `vite build` | Kiểu dữ liệu khớp API, bản build không lỗi |
| Kiểm thử thủ công | `scripts/manual_rec_test.py` | Một khóa đã học bị chuyển sang *Not Learned* có quay lại danh sách gợi ý không |
| Đánh giá offline | `scripts/build_hybrid.py`, `scripts/eval_catalog.py` | Chất lượng xếp hạng (nDCG@10, HR@10, MRR) trên tập test |

## 1. Test tự động backend

### 1.1 Cách chạy

Cần PostgreSQL đang chạy, DB đã nạp dữ liệu và có phiên bản mô hình đang hoạt động.

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

- Thời gian khoảng 2–3 phút (phần lớn để nạp engine và BGE-M3 một lần).
- Test tạo tài khoản có email `pytest_*@example.com`; `conftest.py` xóa các tài khoản này khi kết thúc phiên (các bảng con cascade theo).
- Test của engine được đánh dấu `needs_db` và tự bỏ qua khi DB chưa có phiên bản mô hình đang hoạt động.

**Kết quả lần chạy gần nhất (26/12/2026, nhánh `catalog-278`, phiên bản `hybrid-lambda-20261225-141451`, lược đồ 19 bảng): 146 passed.**

### 1.2 Các nhóm test

| File | Số test | Nội dung |
|---|---:|---|
| `test_hybrid.py` | 47 | Công thức và engine: z-score (`zt`, `ztk`), λ_u có trần, gộp tổng / max, giá trị fill, BM25, Markov, chunk khóa / hồ sơ, tính toàn vẹn bundle (sha256), tổng đóng góp = điểm, SHAP cộng lại = đầu ra XGBoost, tài khoản trống xếp theo độ phổ biến, câu *Why this course*, luật chuỗi / kỹ năng, bằng chứng có nguồn, vector sai số chiều bị DB từ chối (`embedding vector(1024)`, trigger BM25 theo `vocab_size`), một phiên bản `is_active`, con số trên thẻ giảm dần ở cả 4 chế độ, z chuẩn hóa về (−1; 1) giữ nguyên thứ hạng, BM25 cho khóa mới khớp công thức của catalog, Markov + độ phổ biến dựng bằng truy vấn đơn + NumPy giống hệt cách dựng cũ bằng pandas, trigger `data_versions` chỉ tăng khi giao dịch commit (không đổi khi chưa commit hoặc rollback) |
| `test_api.py` | 50 | Luồng API: đăng ký / đăng nhập / token, quyền admin, luồng người dùng mới đầy đủ (hồ sơ → gợi ý → học khóa → Markov có tác dụng), tài khoản demo và tab Compare khớp danh sách Hybrid, không xóa được lịch sử gốc, chế độ không hợp lệ, lọc và phân trang khóa học, lưu khóa, khóa ẩn biến mất khỏi mọi nơi, DB / mô hình lỗi trả 503, `not_learned` đưa khóa về danh sách ứng viên và loại lượt học khỏi bộ đếm Markov / độ phổ biến (Mark completed khôi phục đúng), 3 tài khoản demo: bỏ khóa cuối về đúng hạng trong DEMO.md và bỏ 2 khóa liền kề thì khóa gần nhất vào top 3, người học 2 đi đúng thứ tự chuỗi Google UX (học 1 → 5 thì #1 là khóa 6, học thêm khóa 6 thì #1 là khóa 7), Knowledge & Skills, lược đồ DB gọn và đủ ràng buộc, admin thêm người dùng, admin thêm khóa học (đánh chỉ mục, vào engine, được gợi ý, dọn sạch sau test), trang Performance (thời gian từng bước được lưu, `rank_ms` < `latency_ms`, benchmark chạy được) |
| `test_taxonomy.py` | 46 | Danh mục CIP 2020 / O\*NET: kích thước, tra cứu khớp notebook, ô tìm chỉ khớp chữ (gõ bừa → danh sách trống, mọi ứng viên chứa từ đã gõ; không còn gợi ý gần nghĩa), hồ sơ chỉ nhận mã trong danh mục, chunk hồ sơ dùng văn bản mô tả |
| `test_recsys.py` | 3 | Hàm tiện ích: tách danh sách, câu tóm tắt hồ sơ, chuẩn hóa kỹ năng; các module đã gỡ không còn |

Một số test tiêu biểu:

| Test | Bảo đảm |
|---|---|
| `test_lambda_formula` | λ_u = λmax · n/(n + μ), không vượt λmax |
| `test_formula_and_contributions_consistency` | Điểm Hybrid = Σ trọng số × z, khớp `formula` trả về |
| `test_z_normalized_to_open_unit_interval_keeps_order` | max\|z\| = 0,998 < 1, \|điểm\| < 1; z hiển thị = z gốc × `scale`; thứ tự top‑20 không đổi so với z gốc |
| `test_pair_rows_equal_full_filled_matrix` | Tính theo hàng lịch sử (cách phục vụ catalog lớn của nhánh `main`) cho kết quả bằng ma trận đầy đủ |
| `test_rerank_rules_hold` | Mọi khóa trong Top-10 đủ điều kiện chuỗi và kỹ năng; điểm giảm dần theo hạng |
| `test_demo_ux_learner_follows_series_order` | Người học demo 2 học khóa 1 → 5 chuỗi Google UX theo ngày tăng dần; #1 là khóa 6, khóa 7 bị luật chuỗi giữ lại; bấm *Completed* khóa 6 thì #1 là khóa 7; xóa bản ghi web thì trở lại như cũ |
| `test_not_learned_course_returns_to_candidates` | Đánh dấu *Not Learned* thì khóa trở lại danh sách ứng viên |
| `test_hidden_course_excluded_everywhere` | Khóa bị admin ẩn không xuất hiện trong danh sách, chi tiết và gợi ý |
| `test_schema_is_lean_and_constrained` | Đúng 19 bảng, trùng `models.py`; không còn 9 bảng đã gộp; một phiên bản mô hình; không có chỉ mục HNSW; đủ CHECK (kể cả `ck_course_tag_kind`, `ck_rec_model_vocab_size`, `ck_rec_model_embedding_dim`, `ck_course_chunk_bm25`) và JSONB; hai cột `embedding` là `vector(1024)` |

## 2. Kiểm tra frontend

```powershell
cd frontend
npm run typecheck     # tsc --noEmit
npm run build         # tsc --noEmit && vite build
```

## 3. Kiểm thử thủ công: gợi ý lại khóa cuối đã học

### 3.1 Mục tiêu

Kiểm tra hệ thống có gợi ý lại một khóa mà người học thật đã học, khi khóa đó được chuyển từ *Completed* sang *Not Learned*. Phép thử dùng đúng cơ chế lưu trữ của ứng dụng (`interactions.status = not_learned`), không sửa thuật toán và không tạo dữ liệu giả.

### 3.2 Cách chọn người học

Quy tắc cài trong `select_cases()`, không dựa vào kết quả gợi ý:

1. Người học thật của bộ dữ liệu, tài khoản đang hoạt động, hồ sơ có đủ ngành, sở thích, mục tiêu nghề.
2. Toàn bộ lịch sử là dữ liệu gốc (`source = dataset`).
3. Không thuộc 3 tài khoản demo, để không dùng chung dữ liệu với test tự động.
4. **Khóa cuối** = lượt học có `interaction_date` lớn nhất; chỉ nhận người có **duy nhất** một khóa ở ngày đó.
5. Đa dạng: 3 nhóm độ dài lịch sử (3–4, 6–8, ≥ 10 khóa), khóa cuối thuộc 3 lĩnh vực khác nhau.

### 3.3 Các bước

```powershell
cd backend
.venv\Scripts\python -m scripts.manual_rec_test select     # in 3 người được chọn, không ghi gì
.venv\Scripts\python -m scripts.manual_rec_test apply      # sao lưu → đổi 3 lượt học sang not_learned → ghi khối TEST_USER_* vào .env
.venv\Scripts\python -m scripts.manual_rec_test report     # chạy gợi ý cho 3 người trong .env, in kết quả (--json FILE để lưu)
.venv\Scripts\python -m scripts.manual_rec_test rollback --backup backups\manual_rec_test_<ts>.json
```

- `apply` ghi file sao lưu (trạng thái gốc và `updated_at` của đúng 3 bản ghi) trước khi sửa, và chỉ UPDATE cột `status` theo khóa chính.
- `report` đọc `RECOMMENDATION_TEST_ENABLED=true` và `TEST_USER_n_ID` / `TEST_USER_n_COURSE_ID` trong `backend/.env`.

### 3.4 Kết quả hiện tại

Ba lượt học sau đang ở trạng thái `not_learned` trong DB. Kết quả đo lại ngày 21/12/2026 với phiên bản `hybrid-lambda-20261220-213451`, chế độ Hybrid, Top-10:

| Ca | Người học | Khóa kiểm thử | Số khóa đã học | Vị trí theo điểm | Kết quả |
|---|---|---|---:|---:|---|
| 1 | `users.id` 1068 (`learner7970114@dataset.local`) | 16 · *Foundations: Data, Data, Everywhere* | 4 | 23 | **Bị loại**: thiếu 1/2 kỹ năng đầu vào (*Curiosity*) |
| 2 | `users.id` 10246 (`learner217903823@dataset.local`) | 71 · *Make the Sale: Build, Launch, and Manage E-commerce Stores* | 6 | 1 | **Được gợi ý, hạng #1** (điểm 27,45) |
| 3 | `users.id` 10346 (`learner217903923@dataset.local`) | 108 · *Data Analysis with Python* | 28 | 1 | **Bị loại**: thiếu 1/2 kỹ năng đầu vào (*Jupyter*) |

**Đọc kết quả:**

- Về **điểm**, mô hình xếp khóa kiểm thử ở vị trí 1 cho ca 2 và ca 3, vị trí 23 / 4.110 cho ca 1: mô hình nhận ra khóa người học thực sự học tiếp.
- Ca 1 và ca 3 bị **luật kỹ năng đầu vào** loại ([RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) §3.3): người học chưa học khóa nào trong hệ thống dạy *Curiosity* / *Jupyter*. Đây là hành vi đúng theo thiết kế, không phải lỗi của mô hình. Đặt `PREREQ_MIN_COVERAGE = 0.5` thì cả hai khóa đủ điều kiện.

### 3.5 Hoàn tác

File sao lưu của lần `apply` không còn trong `backend/backups/`. Muốn đưa 3 lượt học về `completed`, dùng nút *Mark as Completed* trên giao diện khi đăng nhập bằng tài khoản tương ứng, hoặc `PATCH /api/me/courses/{course_id}` với `{"status": "completed"}`.

## 4. Đánh giá offline

| Lệnh | Mục đích | Kết quả |
|---|---|---|
| `python -m scripts.build_hybrid` | Học lại và đánh giá theo giao thức leave-last-out trên 20.544 người, 278 khóa. Chọn tham số trên val, báo cáo trên test, so cặp bằng bootstrap | `logs/hybrid_eval_<ts>.json` và `rec_model_versions.metrics` |
| `python -m scripts.eval_catalog --tag <tên> [--rules]` | So sánh trước / sau khi đổi danh mục hoặc luật trên 2.000 người test | In bảng nDCG@10, HR@10 |

Kết quả của phiên bản đang phục vụ (nhánh `catalog-278`: test nDCG@10 = 0,5548, λmax = 0,55, μ = 100; không trần μ = 150: 0,5533; lưới gốc μ = 50: 0,5507; nhánh `main`: 0,5548) và các so sánh: [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §5.
