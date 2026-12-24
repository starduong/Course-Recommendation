# Bản 278 khóa (nhánh `catalog-278`) và cách quay lại 4.114 khóa

> Cập nhật 24/12/2026 · phiên bản mô hình `hybrid-lambda-20261224-234649` · build `logs/hybrid_eval_20261224_234504.json`.

Hệ thống có hai bản, mỗi bản nằm trên một nhánh git:

| | Nhánh `main` | Nhánh `catalog-278` (tài liệu này) |
|---|---|---|
| Danh mục khóa học | 4.114 (278 khóa thực nghiệm + 3.836 khóa Coursera phổ biến) | **278** (178 Coursera + 100 Udemy), đúng `data_Final_can_bang` |
| Người học của bộ dữ liệu | 78.512 (20.544 + 57.968 người chỉ có lịch sử CF) | **20.544** |
| Lượt học trong `interactions` | 359.642 | **97.719** `train` / `val` / `test` (+ lượt `web` của tài khoản đăng ký) |
| Công thức λ | λ = 0,4 · n/(n + 50), β = 0,5 (có trần λmax, chọn trên val) | **λ = n/(n + 50), β = 0,5, không trần**: đúng notebook mục 3b |
| Test nDCG@10 (giao thức notebook) | 0,5548 | **0,5507** |
| `DATA_DIR` trong `backend/.env` | `../../data_app_can_bang` | `../../data_Final_can_bang` |
| Dung lượng CSDL | 441 MB | 184 MB |

Mã nguồn hai nhánh gần như giống nhau. Khác biệt nằm ở **dữ liệu trong CSDL** và **phiên bản mô hình đang hoạt động**. Vì vậy chuyển bản cần cả git lẫn CSDL (mục 4, 5).

## 1. Bản 278 khóa giống notebook ở những điểm nào

| Thành phần | Notebook `BaoCao54_Final_can_bang.ipynb` | Bản 278 khóa |
|---|---|---|
| Khóa học | 278 khóa của `khoa_hoc.csv` | Đúng 278 khóa đó, cùng thứ tự `vector_index` 0–277. `migrate_catalog_278` kiểm tra từng mã khóa |
| Người học, lượt học | 20.544 người, 97.719 lượt (train / val / test) | Đúng như vậy |
| BM25 | Từ điển fit trên chunk của 278 khóa + văn bản hồ sơ; k1, b chọn trên val | k1 = 0,9, b = 0,75; từ điển **17.041** thuật ngữ, đúng bằng từ điển lúc build |
| 54 ô + XGBoost | Học trên 5.000 người val (uv) | Cùng quy trình (`build_hybrid`); số cây tốt nhất: BM25 293, BGE-M3 362 |
| Công thức λ | Ô 25: MU = (1, 2, 5, 10, 20, 50), β ∈ {0; 0,1; …; 1}, không trần | `build_hybrid --notebook-grid`, cùng lưới. Validation chọn **μ = 50, β = 0,5**, đúng như notebook |
| Markov khi phục vụ | (notebook chỉ đánh giá) | Đếm từ bảng `interactions`: 97.722 lượt, **77.174 lượt chuyển tiếp**, phủ cả 278 khóa |

Khác notebook ở hai điểm, đều đã có từ trước và không đổi trong bản này:

- XGBoost chạy CPU thay cho Colab GPU, học lại bằng cùng quy trình. Kết quả lệch notebook rất ít: BM25 0,5007 so với 0,4980, BGE-M3 0,5010 so với 0,5052.
- Mục tiêu nghề dùng mô tả nghề O\*NET; ngành chưa mã hóa được thì không có chunk ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §7).

## 2. Kết quả (test, 20.544 người, xếp hạng mọi khóa chưa học)

| Phương pháp | val nDCG@10 | **test nDCG@10** | HR@10 | MRR |
|---|---:|---:|---:|---:|
| **Hybrid λ** (μ = 50, β = 0,5, không trần) | 0,5512 | **0,5507** | **0,7004** | 0,5130 |
| Trọng số cố định (nội dung 0,9, β = 0,5) | 0,5501 | 0,5457 | 0,6765 | 0,5136 |
| Markov | 0,5321 | 0,5392 | 0,6877 | 0,5012 |
| BGE-M3 · 54 ô · XGBoost | 0,5209 | 0,5010 | 0,6368 | 0,4683 |
| BM25 · 54 ô · XGBoost | 0,5223 | 0,5007 | 0,6319 | 0,4692 |
| Phổ biến (theo quý) | 0,0967 | 0,0875 | 0,1703 | 0,0815 |

**So sánh ghép cặp** (bootstrap 1.000 lần, KTC 95%):

| So sánh | Chênh nDCG@10 | KTC 95% |
|---|---:|---|
| Hybrid − Markov | +0,0114 | [+0,0102; +0,0128] |
| Hybrid − trọng số cố định | +0,0050 | [+0,0027; +0,0074] |
| Hybrid − BGE-M3 | +0,0497 | [+0,0460; +0,0533] |
| Hybrid − BM25 | +0,0500 | [+0,0462; +0,0535] |
| BGE-M3 − BM25 | +0,0003 | [−0,0026; +0,0033] (không có ý nghĩa) |

λ trên tập test: p10 = 0,60, trung vị = **0,91**, p90 = 0,97. Với phần lớn người học, Markov chiếm trên 90% trọng số. Đây là đặc điểm của công thức gốc, không phải lỗi. Bản `main` thêm trần λmax = 0,4 chính vì điểm này ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §5.1).

**Kiểm tra phục vụ ↔ build:** engine của web chấm lại 20.544 người (lịch sử = train + val, đáp án = khóa test) và cho nDCG@10 của BM25 / BGE-M3 là 0,5007 / 0,5010, đúng bằng số của build (mục 6).

## 3. Hệ quả khi dùng 278 khóa

- **Danh mục hẹp.** Một số chủ đề chỉ có 1–4 khóa (Patient Care 1, Public Health 1, Finance 3, Law 3, Economics 4). Hồ sơ thuộc các ngành này nhận Top-10 phần lớn là khóa không liên quan, dù mô hình đúng đến đâu.
- **Markov quyết định gần hết khi đã có lịch sử.** Ví dụ người học 1068 có n_u = 1.145,75 nên λ = 0,958: khóa #1 (*Excel Skills for Business: Advanced*, z Markov 16,18) đạt 15,70 điểm, còn từ #4 trở đi điểm chỉ khoảng 0,2–0,7. Đuôi danh sách có thể lẫn khóa phổ biến ngoài lĩnh vực ([DEMO.md](DEMO.md) Phần 2).
- **Không có chế độ CF (NCF).** Mô hình NCF huấn luyện trên 4.114 khóa không áp được. Phiên bản 278 ghi `config.cf = null`. Công thức λ vốn không dùng NCF nên gợi ý không bị ảnh hưởng.
- **Luật lọc vẫn giữ nguyên:** 14 chuỗi gồm 82 khóa, 175 / 278 khóa có yêu cầu kỹ năng đầu vào ([RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md)).

## 4. Quay lại bản 4.114 khóa

Bản 4.114 gồm **mã nguồn** (nhánh `main` trên GitHub) và **CSDL** (bản sao lưu tạo lúc chuyển sang 278). Bản sao lưu là file trên máy, không có trên GitHub:

```
D:\DATN\_archive\catalog_4114_20261224_234532\
  courserec_4114.dump          pg_dump -Fc toàn bộ CSDL 4.114 khóa (233 MB)
  artifacts\hybrid\hybrid-lambda-20261220-213451\   bản chép artifact của mô hình 4.114
  manifest.json                số liệu CSDL lúc sao lưu
```

Thư mục `backend/artifacts/hybrid/hybrid-lambda-20261220-213451` vẫn còn trên đĩa. Nếu bị xóa, chép lại từ `_archive` (mục `artifacts`).

Các bước (chạy trong `D:\DATN\app`):

1. **Tắt backend** (đóng cửa sổ `run.bat`).
2. Lấy mã nguồn 4.114 khóa:
   ```
   git switch main
   git pull
   ```
3. Khôi phục CSDL. `migrate_catalog_278` có trên nhánh `catalog-278`, nên dùng `pg_restore` trực tiếp, hoặc chạy script từ nhánh `catalog-278` trước khi `git switch` ở bước 2:
   ```
   "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe" -h localhost -U postgres -d courserec --clean --if-exists --no-owner --single-transaction D:\DATN\_archive\catalog_4114_20261224_234532\courserec_4114.dump
   ```
   Hoặc, khi đang ở nhánh `catalog-278`:
   ```
   cd backend
   .venv\Scripts\python -m scripts.migrate_catalog_278 rollback --dump D:\DATN\_archive\catalog_4114_20261224_234532\courserec_4114.dump
   ```
4. Sửa `backend/.env`: `DATA_DIR=../../data_app_can_bang`.
5. Chạy `run.bat`, chờ **AI engine ready**, rồi kiểm tra:
   - trang Courses có 4.114 khóa;
   - phiên bản mô hình `hybrid-lambda-20261220-213451`;
   - `pytest` 111/111.

## 5. Chuyển lại sang 278 khóa (từ bản 4.114)

```
git switch catalog-278
cd backend
.venv\Scripts\python -m scripts.build_hybrid --notebook-grid          # ~10 phút; hoặc dùng lại logs/hybrid_eval_20261224_234504.pkl
.venv\Scripts\python -m scripts.migrate_catalog_278 apply             # backend phải tắt; tự pg_dump trước khi xóa
:: sửa backend/.env: DATA_DIR=../../data_Final_can_bang
.venv\Scripts\python -m scripts.extend_hybrid_catalog --from-build logs\hybrid_eval_<ts>.pkl
.venv\Scripts\python -m scripts.migrate_db_optimize prune --keep 0
```

`migrate_catalog_278 apply` làm các việc sau:

1. Sao lưu toàn bộ CSDL vào `D:\DATN\_archive\catalog_4114_<ts>\` và kiểm tra bản sao lưu bằng `pg_restore --list`.
2. Trong **một giao dịch**:
   - xóa người học dataset không có lượt train / val / test (57.968 người);
   - xóa lượt `cf`;
   - xóa 3.836 khóa ngoài notebook, cùng chunk, vector, BM25, kỹ năng, danh mục của chúng;
   - xóa các lần gợi ý cũ có chứa khóa bị xóa;
   - bỏ liên kết khóa trong nhật ký hoạt động;
   - xóa kỹ năng mồ côi.
3. Kiểm tra phải còn đúng 278 khóa / 97.719 lượt / 20.544 người. Nếu không khớp, toàn bộ giao dịch bị hủy.

Tài khoản không thuộc bộ dữ liệu (admin, tài khoản đăng ký trên web) được giữ nguyên.

Kết quả lần chạy 24/12/2026:

| Bị xóa | Số lượng |
|---|---:|
| Người học chỉ có dữ liệu CF | 57.968 |
| Lượt `cf` của 20.544 người cũ (lượt `cf` của người bị xóa đi theo người) | 21.413 |
| Khóa học | 3.836 |
| Lần gợi ý cũ chứa khóa bị xóa | 283 |
| Kỹ năng không còn khóa nào dạy | 1.345 |
| Dòng nhật ký bỏ liên kết khóa | 19 |

## 6. Kiểm tra đã chạy

| Kiểm tra | Kết quả |
|---|---|
| `pytest` (backend) | 111 / 111 qua (sửa 1 test giả định catalog > 400 khóa) |
| Số dòng sau khi chuyển | 278 khóa, 97.719 lượt train / val / test, 20.544 người học dataset |
| Từ điển BM25 phục vụ = build | 17.041 = 17.041 thuật ngữ |
| Phục vụ ↔ build (BM25, BGE-M3, 20.544 người) | nDCG@10 phục vụ 0,5007 / 0,5010 = build 0,5007 / 0,5010 |
| Kịch bản demo | Chạy lại toàn bộ ([DEMO.md](DEMO.md)); 3 người học demo vẫn được đoán đúng khóa bị ẩn ở #1 |
