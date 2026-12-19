# Luồng gợi ý: công thức λ · Markov + BGE-M3 + BM25, và chế độ CF (NCF)

> **Phương pháp:** `D:\DATN\BaoCao54_Final_can_bang.ipynb`, mục 3b (công thức λ). Ô 17: XGBoost ghép 54 ô; ô 21: lọc
> cộng tác; ô 25: công thức λ.
> **Mã nguồn:**
> - Phương pháp: `backend/recsys/hybrid/`, gồm `config.py`, `core.py` (z-score), `markov.py`, `content.py` (54 ô +
>   XGBoost), `cf.py` (NeuMF + fold-in), `encoder.py` (BGE-M3), `diversity.py` (vector nội dung khóa cho câu giải thích), `engine.py`.
> - Phía app: `backend/app/services/hybrid_service.py` và `recommendation_service.py`.
> - Huấn luyện / xuất bản: `scripts/build_hybrid.py` → `scripts/extend_hybrid_catalog.py` →
>   `scripts/backfill_profile_chunks.py`; NCF: `scripts/publish_cf_kaggle.py`.
> - Giao diện: `frontend/src/pages/Recommendations.tsx` (tab Compare có bảng λ formula · z-score blend).
> **Lưu trữ vector:** xem [VECTOR_DB.md](VECTOR_DB.md).

## 1. Công thức

```
điểm(u, i) = λ_u · z_Markov(u, i) + (1 − λ_u) · [ β · z_BGE-M3(u, i) + (1 − β) · z_BM25(u, i) ]

λ_u = n_u / (n_u + μ)        n_u = Σ_j w_j · t_j        w_j = 0,5^k  (k = 0 cho khóa học gần nhất)
```

- `t_j` là tổng số lượt chuyển đi từ khóa `j` trong ma trận Markov. `n_u` đo **lượng bằng chứng chuỗi** đứng sau lịch
  sử của người học. Lịch sử toàn khóa ít người đi tiếp, hoặc người mới chưa học gì, cho n_u nhỏ, nên λ_u → 0 và điểm dựa
  vào nội dung. Lịch sử có nhiều lượt chuyển cho λ_u → 1, nên Markov chiếm ưu thế.
- **μ = 50, β = 0,5**, chọn trên 5.000 người val (`uw`), lấy trung bình qua 6 mức thưa dữ liệu Markov – **trùng
  notebook** (μ = 50, β = 0,5). Ở μ = 50, mặt lưới val gần như phẳng theo β: 0,5351 (β = 0,3), 0,5359 (0,4), 0,5363 (0,5),
  0,5358 (0,6). App học lại theo đúng quy trình, không chép số. (Các bản trước: `080320` chọn β = 0,3, `102246` chọn 0,4.)
- `z` dùng `ztk`: z-score trên các khóa chưa học, không kẹp, nên thang đo của ba thành phần so được với nhau.

### Ba thành phần

| Thành phần | Cách tính |
|---|---|
| **Markov bậc 1** | `M[j, i]` = số lần một người học khóa `j` rồi học tiếp khóa `i`. Ma trận được đếm từ **bảng `interactions` trong DB** và tự tính lại khi có lượt học mới. `P = M / tổng hàng`, điểm = `Σ_j w_j · P[j, i]` |
| **BM25 · 54 ô · XGBoost** | 6 chunk khóa (tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, chương trình). 36 ô lịch sử (6×6, gộp tổng hoặc max theo `w`) và 18 ô hồ sơ (3 chunk hồ sơ × 6 chunk khóa). Ghép bằng **XGBoost LambdaMART** (`rank:ndcg`) |
| **BGE‑M3 · 54 ô · XGBoost** | Cùng 54 ô, nhưng điểm của ô là cosine của vector `BAAI/bge-m3` (CLS, chuẩn hóa L2, max_len 2048, 1.024 chiều, không tiền tố) |

- 3 chunk hồ sơ gồm: ngành (**định nghĩa CIP 2020** của mã đã chọn), sở thích, và mục tiêu nghề. Văn bản của chunk mục tiêu nghề là **mô tả nghề
  O\*NET**, xem [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) §1.
- Khóa thiếu một chunk thì ô đó nhận giá trị trung bình của hàng (`trung_tinh`), nên khóa không bị phạt vì thiếu dữ liệu.
- XGBoost học trên 5.000 người val (`uv`), tách biệt hoàn toàn với 5.000 người dùng để chọn μ/β (`uw`).

## 2. Năm chế độ phục vụ

Mỗi chế độ là một tab trên trang *Recommended for you*. Tab *Compare* đặt các danh sách cạnh nhau.

| `mode` | Nhãn | Thành phần |
|---|---|---|
| **`hybrid`** (mặc định) | Hybrid λ · Markov + BGE-M3 + BM25 | công thức λ ở mục 1 |
| `cf` | Collaborative Filtering · NCF (NeuMF, sampled softmax) | NCF, **chế độ riêng, không nằm trong công thức λ** |
| `markov` | Markov · order-1 transitions | Markov |
| `lexical` | Lexical · BM25 54 cells (XGBoost) | BM25 · 54 ô |
| `semantic` | Semantic · BGE-M3 54 cells (XGBoost) | BGE‑M3 · 54 ô |

**NCF** (NeuMF, sampled softmax, f = 128) được huấn luyện trên Kaggle với 281.124 lượt của 78.510 người trên cả 4.114
khóa ([KET_QUA_KAGGLE.md](../../data_cf_4114/KET_QUA_KAGGLE.md)). Người có trong dữ liệu huấn luyện dùng vector đã học.
Người đăng ký mới dùng **fold-in**: mô hình giữ nguyên, chỉ tối ưu vector của người đó theo đúng hàm mất mát, trong
200 bước.

## 3. Các bước cho một người học

1. **Lịch sử:** các khóa "đã học" (in_progress, completed), sắp theo thời gian, với trọng số wⱼ = 0,5^k.
2. **Hồ sơ:** 3 chunk. Vector BGE‑M3 của mỗi chunk được lưu cache trong `learner_profile_chunk_embeddings`.
3. **Điểm thành phần:** gồm Markov, 54 ô BM25 và 54 ô BGE‑M3. Mỗi họ được XGBoost cho ra một điểm, rồi tính `ztk` trên
   các khóa chưa học. Ở chế độ `cf` thì tính điểm NCF.
4. **Công thức λ:** tính `n_u`, `λ_u`, rồi điểm hybrid. Nếu hòa điểm, khóa phổ biến hơn đứng trước.
5. **Lọc** (chi tiết ở [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md)) — luật chỉ loại khóa, khóa còn lại giữ đúng thứ tự
   điểm, nên #1 luôn có điểm cao nhất ở mọi chế độ:
   - loại khóa đã học, khóa đang ẩn, khóa trùng tên;
   - **chuỗi:** khóa thứ n > 1 của một chuỗi chỉ được gợi ý khi người học đã học khóa liền trước;
   - **kỹ năng đầu vào:** kỹ năng hiện có phải phủ đủ `yeu_cau_dau_vao` (cả với khóa trong chuỗi); chưa đủ thì loại;
   - tài khoản trống (không lịch sử, không hồ sơ): mọi điểm = 0, xếp theo số lượt học giảm dần;
   - đã bỏ (13/12/2026): khóa thay thế, đa dạng hóa MMR, ưu tiên cấp độ.
6. **Giải thích:** xem mục 4.

## 4. Giải thích: mọi con số lấy từ chính phép tính xếp hạng

- Đóng góp của mỗi thành phần vào điểm hybrid là **trọng số × z**: Markov có trọng số λ_u, BGE‑M3 có (1−λ_u)·β, BM25 có
  (1−λ_u)·(1−β). **Tổng các thanh đúng bằng điểm cuối.**
- Trong một họ nội dung, đóng góp của từng ô là **TreeSHAP** của mô hình XGBoost (`pred_contribs`).

| Thành phần | Bằng chứng đưa ra |
|---|---|
| Markov | Khóa nguồn trong lịch sử, xác suất chuyển, và số lượt chuyển: *“4% lượt học tiếp sau “Capstone: …” là khóa này (24/604 lượt chuyển của người học trước)”* (ví dụ thật: [WHY_THIS_COURSE.md](WHY_THIS_COURSE.md) §8) |
| BM25 | Ô có SHAP lớn nhất, khóa nguồn, và các **thuật ngữ chung** xếp theo trọng số BM25 |
| BGE‑M3 | Ô có SHAP lớn nhất, cosine, và top % của khóa trong danh mục |
| NCF (chế độ `cf`) | Mức z so với trung bình, có ghi chú nếu là fold-in |

- Tầng giải thích rule-based và AI/Gemini đã **gỡ ngày 07/12/2026**. Lời giải thích nay chỉ là bằng chứng do engine tính
  trực tiếp, không gọi LLM.
- Trang *Pipeline Insights* đã gỡ (13/12/2026). Tab **Compare** của trang Recommendations hiển thị trọng số của từng thành phần cho
  người đang xem và bảng z – cùng phép tính với danh sách Hybrid và panel Why: mọi khóa chưa học theo thứ tự điểm, đến
  khóa cuối của Top-K, khóa được chọn mang đúng hạng #r, khóa bị loại mang lý do.

## 5. Kết quả đánh giá

**Thiết lập** (`build_hybrid.py`, phiên bản `hybrid-lambda-20261213-125022`):
- Dữ liệu `data_Final_can_bang`: 20.544 người học, 278 khóa (178 Coursera + 100 Udemy), 97.719 lượt.
- Khóa cuối của mỗi người là đáp án test, khóa kế cuối là đáp án val. Xếp hạng mọi khóa chưa học.
- Test gồm **toàn bộ 20.544 người**. Markov và độ phổ biến được tính sạch theo thời gian, chia theo 46 quý.

| Phương pháp | val nDCG@10 (uw) | **test nDCG@10** | HR@10 | MRR | Notebook test nDCG@10 |
|---|---:|---:|---:|---:|---:|
| **Hybrid λ** (μ = 50, β = 0,5) | 0,5512 | **0,5507** | 0,7004 | 0,5130 | – |
| Trọng số cố định (nội dung 0,9, β = 0,5) | 0,5501 | 0,5457 | 0,6765 | 0,5136 | – |
| Markov bậc 1 | 0,5321 | 0,5392 | 0,6877 | 0,5012 | – |
| BM25 · 54 ô · XGBoost | 0,5223 | 0,5007 | 0,6319 | 0,4692 | 0,4980 |
| BGE‑M3 · 54 ô · XGBoost | 0,5209 | 0,5010 | 0,6368 | 0,4683 | 0,5052 |
| MostPop | 0,0967 | 0,0875 | 0,1703 | 0,0815 | – |

**So cặp trên cùng người** (test, khoảng tin cậy 95% bootstrap):

| So sánh | Chênh | KTC 95% |
|---|---:|---|
| Hybrid λ − Markov | +0,0114 | [+0,0102; +0,0128] |
| Hybrid λ − trọng số cố định | +0,0050 | [+0,0027; +0,0074] |
| Hybrid λ − BGE‑M3 | +0,0497 | [+0,0460; +0,0533] |
| Hybrid λ − BM25 | +0,0500 | [+0,0462; +0,0535] |
| BGE‑M3 − BM25 | +0,0003 | [−0,0026; +0,0033] |

**Theo mức thưa dữ liệu Markov** (chỉ giữ một phần lượt chuyển; n_u là trung vị):

| Tỉ lệ giữ lại | n_u | Markov | Cố định | **λ** | λ − cố định [KTC 95%] |
|---:|---:|---:|---:|---:|---|
| 0 | 0 | 0,0000 | 0,5135 | 0,5135 | 0,0000 (cùng thứ hạng: Markov bằng 0) |
| 0,1% | 0 | 0,1210 | 0,5111 | **0,5144** | +0,0033 [+0,0023; +0,0042] |
| 1% | 3,5 | 0,3321 | 0,5134 | **0,5172** | +0,0038 [+0,0028; +0,0048] |
| 5% | 21 | 0,4604 | **0,5329** | 0,5300 | −0,0029 [−0,0045; −0,0015] |
| 25% | 121 | 0,5148 | 0,5412 | 0,5403 | −0,0009 [−0,0029; +0,0011] |
| 100% | 488 | 0,5392 | 0,5457 | **0,5507** | +0,0050 [+0,0027; +0,0074] |

**Đọc kết quả:**
- Trên dữ liệu đầy đủ (cấu hình đang phục vụ), hybrid λ hơn mọi thành phần và hơn trọng số cố định, đều có ý nghĩa
  thống kê.
- λ **không thắng ở mọi mức thưa**. Trọng số cố định tốt hơn có ý nghĩa ở mức 5%; ở 25% chênh không có ý nghĩa; ở 0%
  hai cách cho cùng thứ hạng. λ tốt hơn có ý nghĩa ở 0,1%, 1% và 100%.
- BM25 và BGE‑M3 **ngang nhau** (chênh +0,0003, KTC chứa 0). Ở các bản trước, khi mục tiêu nghề còn dùng bảng tra
  Kaggle, BM25 nhỉnh hơn có ý nghĩa (+0,005).
- Theo nhóm (test, hybrid): người có khóa kế tiếp trong chuỗi đạt 0,825, người không có đạt 0,292. Người có hồ sơ đạt
  0,622, người không có hồ sơ đạt 0,390.
- **Lịch sử ngày 13/12/2026** (test nDCG@10, hybrid / BM25 / BGE‑M3):
  - `080320` (ngành ISCED, mục tiêu theo bảng Kaggle): 0,5509 / 0,5056 / 0,5003;
  - `102246` (ngành CIP 2020): 0,5507 / 0,5050 / 0,5000;
  - `125022` (mục tiêu = 1 trong 1.016 nghề theo bảng tra notebook `mo_ta_nghe.json`, bỏ "chỉ nhóm nghề"): 0,5507 /
    0,5007 / 0,5010. Hybrid không đổi; BM25 giảm 0,004, BGE‑M3 tăng 0,001.

**Lỗi A (gợi ý lại khóa đã học)** đã được đo lại sau khi đồng bộ lượt học CF vào DB (`migrate_cf_history`). Trên 200
người dataset × 5 chế độ, có **0/2.000** gợi ý trùng khóa đã học, trước đây ở chế độ CF là 14,7%.

### Kiểm chứng build ↔ phục vụ ↔ DB (13/12/2026)

Build (`Experiment`, vector hóa) và phục vụ (`HybridEngine`, từng người) là hai bộ mã khác nhau. Ba bước kiểm tra độc
lập đã được chạy:

1. **Build ↔ phục vụ.** Dựng `HybridEngine` trên đúng 278 khóa và dữ liệu của bản build, rồi so điểm XGBoost từng khóa
   với mã của build trên 3.000 người test.
   - Lần đầu phát hiện **2 lỗi**, đã sửa (mục 6).
   - Sau khi sửa: nDCG@10 của phục vụ = build (BM25 0,5025 = 0,5025; BGE‑M3 0,4956 = 0,4956).
   - z của các ô lệch tối đa 4·10⁻⁵ (BM25) và 3,5·10⁻⁴ (BGE‑M3), là sai số float32 do thứ tự cộng khác nhau.
   - Top‑10 trùng đúng thứ tự ở 99,3% (BM25) và 98,1% (BGE‑M3) số người.
2. **DB ↔ nguồn**, 30/30 kiểm tra. Mỗi mục được tính lại độc lập rồi so với DB: chunk từ `khoa_hoc.csv`, vector
   BGE‑M3 so với bộ đệm, trọng số BM25 (lệch ≤ 5·10⁻⁷), 54 ô, chunk và vector hồ sơ, lượt học, ma trận Markov so với SQL
   `LEAD` (98.587 lượt chuyển khớp tuyệt đối), ánh xạ NCF.
3. **Engine + luồng API**, 28/28 kiểm tra:
   - Markov, n_u, z và công thức λ khớp bản viết lại theo notebook (lệch ≤ 6·10⁻⁶); tổng đóng góp = điểm.
   - NCF trong engine = `NeuMF.forward`. Khóa đã học nằm ở phân vị 0,999 của điểm NCF (so với 0,709 khi gán người
     ngẫu nhiên), nên ánh xạ người → vector là đúng.
   - Luồng người mới (λ = 0), lưu hồ sơ CIP/O\*NET (3 chunk + 3 vector), học thêm khóa (Markov +1 lượt chuyển trực
     tuyến), NCF fold-in, `not_learned`, ẩn khóa, cùng 5 chế độ và 4 endpoint phụ.

## 6. Khác biệt so với notebook (ghi rõ để không hiểu nhầm)

| Điểm | Notebook | Ứng dụng |
|---|---|---|
| Tham số học được | Học trên Colab (GPU) | **Học lại** bằng cùng quy trình trên CPU (không chép số). μ và β trùng (50; 0,5); BM25 cao hơn 0,0027, BGE‑M3 thấp hơn 0,0042 |
| `zt` (z từng ô) | Hàng hằng số khi sd ≤ 1e‑6 (ngưỡng tuyệt đối) | Ngưỡng **tương đối** sd ≤ 1e‑6·max(1, \|mean\|). Hàng mà mọi ứng viên cùng giá trị fill (vd. mọi khóa đã học thiếu chunk `learn`, điểm ≈ 11,4) lệch 1–2 ulp float32, nên ngưỡng tuyệt đối biến nhiễu làm tròn thành z = ±1 |
| Thứ tự lịch sử cùng ngày | Thứ tự dòng dữ liệu (`ord`) | (ngày, id lượt học), trùng thứ tự dòng của build cho cả 20.544 người. **Đã sửa 13/12/2026:** trước đó engine phá hòa theo mã khóa, làm lệch trọng số 0,5^k của 26% người (5.254 người có khóa cùng ngày) |
| Catalog phục vụ | 278 khóa | XGBoost học trên 278 khóa, rồi **phục vụ 4.114 khóa**: BM25/BGE‑M3 và giá trị fill được tính lại, tham số giữ nguyên ([CATALOG_4K.md](CATALOG_4K.md)) |
| Markov | Đếm trên lượt train | Đếm từ **mọi lượt trong DB**, gồm 21.413 lượt CF nhập từ `data_cf_4114`, và tự cập nhật khi người dùng web học |
| NCF | Huấn luyện trong notebook | Bản Kaggle trên 4.114 khóa, **chế độ riêng**, không xếp chung bảng benchmark vì giao thức khác |
| Ngành | Định nghĩa CIP 2020 qua bảng tra `nganh_cip.json` (69 tên ngành); tên ngoài bảng tra giữ chữ gốc | Định nghĩa CIP 2020 tra theo **mã** `field_cip_code` ([TAXONOMY.md](TAXONOMY.md)). Chữ chưa có mã không thành chunk |
| Chunk nghề | Mô tả nghề O\*NET qua bảng tra `mo_ta_nghe.json` (67 mục tiêu, 2.212 người, biến thể *"mô tả thay tên"*); 72 người ngoài bảng tra giữ chữ gốc | Mô tả O\*NET tra theo **mã** nghề (cùng nghề với notebook cho 2.212/2.212 người); 72 người chưa có mã không có chunk |
| Người mới | Không có | Fold-in cho NCF; λ_u = 0 nên điểm dựa vào hồ sơ và nội dung |

**Quay lại phương pháp cũ:** engine hiện tại không nạp được các phiên bản CombSUM. Mã cũ còn trong git (commit `439d898`),
bản sao DB đầy đủ trước khi dọn nằm ở
`D:\DATN\_archive\app_backups_20261212\pre_cleanup_20261213\courserec_full.dump`.

## 7. API

| Đường dẫn | Ghi chú |
|---|---|
| `GET /api/recommendations?k=10&mode=hybrid\|cf\|markov\|lexical\|semantic` | `preset=lai_tat_ca` cũ vẫn chạy, tương ứng `hybrid` |
| `GET /api/recommendations/compare?k=10` | Các danh sách cạnh nhau, số khóa trùng với hybrid, `ranking` (bảng z trước re-ranking) và `formula` |
| `GET /api/recommendations/presets` | 5 chế độ, kết quả val/test của phiên bản đang chạy, số tham chiếu của notebook |

Mục *khóa tương tự* (bảng `course_embeddings`, vector bge-m3 toàn văn) đã gỡ ngày 17/12/2026: giao diện không hiển thị ([DATABASE.md](DATABASE.md), mục 6).
