# Bản 278 khóa (nhánh `catalog-278`) và cách quay lại 4.114 khóa

> Cập nhật 25/12/2026 · phiên bản mô hình `hybrid-lambda-20261225-141451` · build `logs/hybrid_eval_20261225_141435.json`
> (`build_hybrid --lambda-max 0.55`). Các bản trước trong ngày: μ = 50 theo đúng lưới notebook
> (`logs/hybrid_eval_20261224_234504.json`) và μ = 150 không trần (`logs/hybrid_eval_20261225_005410.json`).

Hệ thống có hai bản, mỗi bản nằm trên một nhánh git:

| | Nhánh `main` | Nhánh `catalog-278` (tài liệu này) |
|---|---|---|
| Danh mục khóa học | 4.114 (278 khóa thực nghiệm + 3.836 khóa Coursera phổ biến) | **278** (178 Coursera + 100 Udemy), đúng `data_Final_can_bang` |
| Người học của bộ dữ liệu | 78.512 (20.544 + 57.968 người chỉ có lịch sử CF) | **20.544** |
| Lượt học trong `interactions` | 359.642 | **97.719** `train` / `val` / `test` (+ lượt `web` của tài khoản đăng ký) |
| Công thức λ | λ = 0,4 · n/(n + 50), β = 0,5 | **λ = 0,55 · n/(n + 100), β = 0,5**: trần λmax = 0,55 do nhóm chọn, μ và β chọn trên val theo giao thức ô 25 (mục 1.1) |
| Điểm hiển thị | z gốc | **z chuẩn hóa về (−1; 1)**, lớn nhất ±0,998 (mục 1.2) |
| Test nDCG@10 (giao thức notebook) | 0,5548 | **0,5548** (lưới gốc của notebook μ = 50, không trần: 0,5507) |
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
| Công thức λ | λ = n/(n + μ), không trần; n = Σ 0,5^k · số lượt chuyển đi từ khóa thứ k (gần nhất k = 0) | Cùng n_u, cùng z (`ztk`), **thêm trần λmax = 0,55**: λ = 0,55 · n/(n + μ) |
| Cách chọn μ, β | Ô 25: TB nDCG@10 trên 5.000 người val (uw) qua 6 mức dữ liệu Markov; MU = (1, 2, 5, 10, 20, 50), β ∈ {0; 0,1; …; 1} | Cùng giao thức, cùng β; MU mở rộng tới 1.000 vì μ = 50 nằm ở biên lưới. Với λmax = 0,55: **μ = 100, β = 0,5** |
| Markov khi phục vụ | (notebook chỉ đánh giá) | Đếm từ bảng `interactions`: 97.722 lượt, **77.174 lượt chuyển tiếp**, phủ cả 278 khóa |

Khác notebook ở các điểm sau:

- **Trần λmax = 0,55** (nhóm chọn ngày 25/12/2026 để Markov không chiếm quá 55% trọng số). Notebook không có trần.
- **Lưới μ rộng hơn** (mục 1.1).
- **z chuẩn hóa về (−1; 1)** khi phục vụ (mục 1.2). Chỉ đổi thang hiển thị, không đổi thứ hạng.
- XGBoost chạy CPU thay cho Colab GPU, học lại bằng cùng quy trình. Kết quả lệch notebook rất ít: BM25 0,5007 so với 0,4980, BGE-M3 0,5010 so với 0,5052.
- Mục tiêu nghề dùng mô tả nghề O\*NET; ngành chưa mã hóa được thì không có chunk ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §7).

### 1.1 Chọn μ, β và trần λmax

**Lưới μ của notebook chưa đủ rộng.** Lưới ô 25 dừng ở μ = 50, và validation chọn đúng giá trị lớn nhất của lưới. Chạy lại đúng giao thức (TB 6 mức dữ liệu Markov, 5.000 người val `uw`, β ∈ {0; 0,1; …; 1}) trên lưới μ rộng hơn:

| μ | 10 | 20 | 50 (notebook) | 100 | 150 | 200 | 300 | 500 | 1.000 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| val, không trần (β = 0,5) | 0,5287 | 0,5325 | 0,5363 | 0,5378 | **0,5380** | 0,5378 | 0,5377 | 0,5371 | 0,5361 |
| val, λmax = 0,55 (β = 0,5) | 0,5355 | 0,5372 | 0,5383 | **0,5384** | 0,5382 | 0,5379 | 0,5372 | 0,5365 | 0,5352 |

- Không trần, val đạt đỉnh ở μ = 150 (+0,0018 [+0,0008; +0,0027] so với μ = 50). Chính notebook ở ô 42 (Bảng L1, lưới μ tới 100) cũng chọn μ = 100.
- Với trần λmax = 0,55, val đạt đỉnh ở **μ = 100**; β tốt nhất vẫn là 0,5.

**Trần λmax = 0,55.** Không trần, λ trên tập test có trung vị 0,76 và p90 0,91, nên Markov gần như quyết định mọi thứ khi người học đã có lịch sử. Nhóm chọn giới hạn Markov ở tối đa 55% trọng số, để BGE-M3 + BM25 luôn giữ ít nhất 45%. Kết quả trên tập test (chỉ dùng để xác nhận):

| Phương án | Tham số | test nDCG@10 | HR@10 | MRR | λ test p10 / trung vị / p90 |
|---|---|---:|---:|---:|---|
| Lưới gốc notebook | μ 50, không trần | 0,5507 | 0,7004 | 0,5130 | 0,60 / 0,91 / 0,97 |
| Lưới rộng, không trần | μ 150 | 0,5533 | **0,7022** | 0,5158 | 0,34 / 0,76 / 0,91 |
| **Bản phục vụ: trần 0,55** | **μ 100, λmax 0,55** | **0,5548** | 0,6973 | 0,5191 | 0,24 / 0,46 / 0,51 |
| Bản `main` (tham chiếu) | μ 50, λmax 0,4 | 0,5548 | 0,6942 | 0,5200 | 0,24 / 0,36 / 0,39 |

- Trần 0,55 hơn lưới gốc notebook **+0,0041 [+0,0027; +0,0055]** và hơn bản không trần μ = 150 **+0,0015 [+0,0004; +0,0025]**.
- Đổi lại HR@10 giảm 0,7022 → 0,6973: đáp án lên hạng cao hơn ở nhiều người (MRR tăng), một phần nhỏ người rơi khỏi Top-10.
- λ vẫn tăng theo lượng dữ liệu (0 khi chưa có lịch sử, 0,24 ở p10, 0,51 ở p90) nhưng không vượt 0,55.

Tái lập: `build_hybrid --lambda-max 0.55`. Các phương án khác: `--no-cap` (μ = 150), `--notebook-grid` (đúng lưới gốc, μ = 50).

### 1.2 z chuẩn hóa về (−1; 1)

Notebook dùng z-score theo từng người (`ztk`): z = 0 là mức trung bình của các khóa chưa học, z = 14 nghĩa là cao hơn trung bình 14 độ lệch chuẩn. Con số này đúng nhưng khó giải thích trên giao diện. Engine chia cả ba điểm z (Markov, BGE-M3, BM25) cho **cùng một số** của từng người:

```
z hiển thị = z gốc × 0,998 / D        D = |z gốc| lớn nhất trên mọi khóa chưa học, xét cả 3 thành phần
```

- Mọi giá trị nằm trong khoảng mở (−1; 1). Giá trị nổi bật nhất là ±0,998, không bao giờ đúng ±1.
- Ba thành phần cùng nhân một hệ số dương, nên **λ, β, thứ tự và Top-K không đổi**. Mọi số đo ở mục 2 giữ nguyên.
- Điểm Hybrid là trung bình có trọng số của ba số trong (−1; 1), nên cũng nằm trong (−1; 1).
- D khác nhau giữa các người học (thường do khóa có z Markov lớn nhất quyết định), nên không so điểm của hai người với nhau.
- Mã: `Z_DISPLAY_MAX = 0.998` trong `recsys/hybrid/config.py`; `HybridEngine.compute` trả `z_unit` (= D) và `z_scale`; API gợi ý và Compare trả `z_norm`. Test: `test_z_normalized_to_open_unit_interval_keeps_order`.

## 2. Kết quả (test, 20.544 người, xếp hạng mọi khóa chưa học)

| Phương pháp | val nDCG@10 | **test nDCG@10** | HR@10 | MRR |
|---|---:|---:|---:|---:|
| **Hybrid λ** (μ = 100, β = 0,5, λmax = 0,55) – bản phục vụ | 0,5540 | **0,5548** | 0,6973 | 0,5191 |
| Hybrid λ không trần (μ = 150, β = 0,5) | 0,5538 | 0,5533 | **0,7022** | 0,5158 |
| Hybrid λ, lưới gốc notebook (μ = 50, β = 0,5, không trần) | 0,5512 | 0,5507 | 0,7004 | 0,5130 |
| Trọng số cố định (nội dung 0,9, β = 0,5) | 0,5501 | 0,5457 | 0,6765 | 0,5136 |
| Markov | 0,5321 | 0,5392 | 0,6877 | 0,5012 |
| BGE-M3 · 54 ô · XGBoost | 0,5209 | 0,5010 | 0,6368 | 0,4683 |
| BM25 · 54 ô · XGBoost | 0,5223 | 0,5007 | 0,6319 | 0,4692 |
| Phổ biến (theo quý) | 0,0967 | 0,0875 | 0,1703 | 0,0815 |

**So sánh ghép cặp** (bootstrap 1.000 lần, KTC 95%):

| So sánh | Chênh nDCG@10 | KTC 95% |
|---|---:|---|
| Hybrid − Markov | +0,0156 | [+0,0135; +0,0178] |
| Hybrid − trọng số cố định | +0,0092 | [+0,0075; +0,0108] |
| Hybrid − không trần (μ = 150) | +0,0015 | [+0,0004; +0,0025] |
| Hybrid − lưới gốc notebook (μ = 50) | +0,0041 | [+0,0027; +0,0055] |
| Hybrid − BGE-M3 | +0,0538 | [+0,0505; +0,0569] |
| Hybrid − BM25 | +0,0541 | [+0,0508; +0,0572] |
| BGE-M3 − BM25 | +0,0003 | [−0,0026; +0,0033] (không có ý nghĩa) |

Theo mức dữ liệu Markov (giữ 0 / 0,1 / 1 / 5 / 25 / 100% lượt chuyển): 0,5135 / 0,5141 / 0,5167 / 0,5304 / 0,5454 / 0,5548.

- Hơn Markov ở mọi mức.
- So với trọng số cố định: bằng ở 0% (chưa có Markov), hơn ở 0,1 / 1 / 25 / 100%, kém ở 5% (−0,0025 [−0,0038; −0,0012]).
- So với không trần: hơn ở 25% và 100%, kém nhẹ ở 5% (−0,0010 [−0,0017; −0,0004]), bằng ở các mức còn lại.

**Kiểm tra phục vụ ↔ build:** engine của web chấm lại 20.544 người (lịch sử = train + val, đáp án = khóa test) và cho nDCG@10 của BM25 / BGE-M3 là 0,5007 / 0,5010, đúng bằng số của build (mục 6).

## 3. Hệ quả khi dùng 278 khóa

- **Danh mục hẹp.** Một số chủ đề chỉ có 1–4 khóa (Patient Care 1, Public Health 1, Finance 3, Law 3, Economics 4). Hồ sơ thuộc các ngành này nhận Top-10 phần lớn là khóa không liên quan, dù mô hình đúng đến đâu.
- **Markov vẫn dẫn đầu khi có bằng chứng chuỗi mạnh, nhưng không quá 55%.** Ví dụ người học 1068: n_u = 1.145,75 nên λ = 0,55 · 1.145,75 / 1.245,75 = 0,506. Khóa #1 (*Excel Skills for Business: Advanced*, z Markov 0,998) đạt 0,651 điểm; từ #3 trở đi điểm chỉ khoảng 0,05–0,11. Ở đuôi danh sách, phần nội dung (49%) quyết định thứ tự. Danh mục hẹp nên đôi khi vẫn có khóa lệch lĩnh vực ([DEMO.md](DEMO.md) Phần 2).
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
.venv\Scripts\python -m scripts.build_hybrid --lambda-max 0.55        # ~10 phút; hoặc dùng lại logs/hybrid_eval_20261225_141435.pkl
.venv\Scripts\python -m scripts.migrate_catalog_278 apply             # backend phải tắt; tự pg_dump trước khi xóa
:: sửa backend/.env: DATA_DIR=../../data_Final_can_bang
.venv\Scripts\python -m scripts.migrate_schema_compact apply          # gộp lược đồ 27 → 19 bảng (DATABASE.md §1.3)
.venv\Scripts\python -m scripts.extend_hybrid_catalog --from-build logs\hybrid_eval_<ts>.pkl   # tự xóa phiên bản cũ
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
| `pytest` (backend) | 112 / 112 qua (sửa 1 test giả định catalog > 400 khóa; thêm 1 test cho z chuẩn hóa) |
| Số dòng sau khi chuyển | 278 khóa, 97.719 lượt train / val / test, 20.544 người học dataset |
| Từ điển BM25 phục vụ = build | 17.041 = 17.041 thuật ngữ |
| Phục vụ ↔ build (BM25, BGE-M3, 20.544 người) | nDCG@10 phục vụ 0,5007 / 0,5010 = build 0,5007 / 0,5010 (mô hình nội dung của build 25/12 giống hệt build 24/12: cùng số cây, cùng điểm test) |
| Chọn μ, β (mục 1.1) | Lưới μ 1–5.000 × β × λmax dò lại trên điểm đã lưu; build `--lambda-max 0.55` chọn μ = 100, β = 0,5, khớp phép dò (test 0,5548) |
| z chuẩn hóa (mục 1.2) | Thứ tự và Top-10 giống hệt khi dùng z gốc; |z| lớn nhất = 0,998; điểm Hybrid trong (−1; 1) |
| Kịch bản demo | Chạy lại toàn bộ ([DEMO.md](DEMO.md)). Bỏ thật khóa cuối (Not Learned, Markov và độ phổ biến dựng lại không còn lượt đó) của 462 người, đo 26/12/2026: #1 cho 230 người, #2 cho 23 người, Top-10 cho 275 người. Bỏ 2 khóa liền kề: khóa gần khóa còn lại nhất trong top 3 cho 263/459 người (phần lớn còn lại bị luật chuỗi / kỹ năng chặn). 3 người học demo: bỏ 1 khóa → 2 người #1, 1 người #2; bỏ 2 khóa → khóa gần nhất #1 cả 3 |
