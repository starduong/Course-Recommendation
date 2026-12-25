# Mô hình gợi ý: công thức λ · Markov + BGE-M3 + BM25

> **Phương pháp:** `D:\DATN\BaoCao54_Final_can_bang.ipynb`, mục 3b (công thức λ). Ô 17: XGBoost ghép 54 ô; ô 25:
> công thức λ.
> **Mã nguồn:**
> - Phương pháp: `backend/recsys/hybrid/`, gồm `config.py`, `core.py` (z-score), `markov.py`, `content.py` (54 ô +
>   XGBoost), `encoder.py` (BGE-M3), `diversity.py` (vector nội dung khóa cho câu giải thích), `engine.py`.
> - Phía app: `backend/app/services/hybrid_service.py` và `recommendation_service.py`.
> - Huấn luyện / xuất bản: `scripts/build_hybrid.py` → `scripts/extend_hybrid_catalog.py` →
>   `scripts/backfill_profile_chunks.py`.
> - Giao diện: `frontend/src/pages/Recommendations.tsx` (tab Compare có bảng λ formula · z-score blend).
> > **Nhánh `catalog-278` (25/12/2026):** bản phục vụ dùng **λ_u = 0,55 · n_u/(n_u + μ), μ = 100, β = 0,5**, trên đúng
> 278 khóa / 20.544 người của `data_Final_can_bang` (phiên bản `hybrid-lambda-20261225-141451`, test nDCG@10 0,5548).
> Trần λmax = 0,55 do nhóm chọn; μ, β chọn theo đúng giao thức ô 25 trên lưới μ 1–1.000. Lưới gốc của notebook
> (μ ≤ 50, không trần) cho test 0,5507; không trần lưới rộng (μ = 150) cho 0,5533. Điểm hiển thị là z chuẩn hóa về
> (−1; 1) (mục 1). Trần λmax = 0,4 ở mục 5.1 là của nhánh `main` (4.114 khóa), giữ lại làm tham chiếu.
> Chi tiết và cách chuyển bản: [CATALOG_278.md](CATALOG_278.md).
> **Lưu trữ chunk, vector, BM25 và phiên bản mô hình:** [DATABASE.md](DATABASE.md) §5 (ví dụ cụ thể) và §6 (chi tiết từng bảng). Luồng một request: [FUNCTIONAL_FLOWS.md](FUNCTIONAL_FLOWS.md) §5.

## 1. Công thức

```
điểm(u, i) = λ_u · z_Markov(u, i) + (1 − λ_u) · [ β · z_BGE-M3(u, i) + (1 − β) · z_BM25(u, i) ]

λ_u = λmax · n_u / (n_u + μ)        n_u = Σ_j w_j · t_j        (nhánh catalog-278: λmax = 0,55)        w_j = 0,5^k  (k = 0 cho khóa học gần nhất)
```

- `t_j` là tổng số lượt chuyển đi từ khóa `j` trong ma trận Markov. `n_u` đo **lượng bằng chứng chuỗi** đứng sau lịch
  sử của người học. Lịch sử toàn khóa ít người đi tiếp, hoặc người mới chưa học gì, cho n_u nhỏ, nên λ_u → 0 và điểm dựa
  vào nội dung. Lịch sử có nhiều lượt chuyển cho λ_u tăng dần nhưng **không vượt λmax**, nên nội dung (BGE‑M3 + BM25)
  luôn giữ ít nhất 1 − λmax của điểm.
- **Nhánh `catalog-278`: λmax = 0,55, μ = 100, β = 0,5.** λmax do nhóm cố định (Markov không quá 55% trọng số); μ, β chọn
  trên 5.000 người val (`uw`), lấy trung bình qua 6 mức thưa dữ liệu Markov như ô 25 của notebook, trên lưới
  μ ∈ {1, 2, 5, 10, 20, 50, 100, 150, 200, 300, 500, 1000} × β ∈ {0 … 1} (`build_hybrid --lambda-max 0.55`). Val theo μ
  (β = 0,5) phẳng quanh đỉnh: μ 50 0,5383, **μ 100 0,5384**, μ 150 0,5382. Không trần (`--no-cap`) thì val chọn μ = 150;
  lưới gốc của notebook (μ ≤ 50, `--notebook-grid`) chọn μ = 50 ở biên – [CATALOG_278.md](CATALOG_278.md) §1.1.
- Nhánh `main`: μ = 50, β = 0,5, λmax = 0,4, trên lưới mở rộng μ ∈ {1 … 1000} × β × λmax ∈ {0,2 … 1}; lý do thêm trần ở
  mục 5.1.
  App học lại theo đúng quy trình, không chép số.
- `z` dùng `ztk`: z-score trên các khóa chưa học, không kẹp, nên thang đo của ba thành phần so được với nhau.
- **z chuẩn hóa về (−1; 1)** (nhánh `catalog-278`, `engine.py`, `Z_DISPLAY_MAX = 0,998` trong `config.py`): sau `ztk`, cả
  ba cột z của một người được nhân cùng một hệ số `0,998 / D`, với D = max|z| trên các khóa chưa học của cả ba thành
  phần. Vì cùng một hệ số dương cho mọi khóa và mọi thành phần, thứ hạng, λ, β và tỉ lệ đóng góp giữ nguyên; giá trị
  lớn nhất là ±0,998 (không bao giờ đúng ±1), điểm hybrid cũng nằm trong (−1; 1). API trả `z_norm` = {max, z_unit = D,
  scale}. Đã kiểm tra các phép bị chặn khác trong công thức: min‑max tương đương (−0,0004, KTC chứa 0), percentile kém
  hẳn (−0,0159), tanh phụ thuộc thêm một hệ số – nên chỉ chia chung một số.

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

## 2. Bốn chế độ phục vụ

Mỗi chế độ là một tab trên trang *Recommended for you*. Tab *Compare* đặt các danh sách cạnh nhau.

| `mode` | Nhãn | Thành phần |
|---|---|---|
| **`hybrid`** (mặc định) | Hybrid λ · Markov + BGE-M3 + BM25 | công thức λ ở mục 1 |
| `markov` | Markov · order-1 transitions | Markov |
| `lexical` | Lexical · BM25 54 cells (XGBoost) | BM25 · 54 ô |
| `semantic` | Semantic · BGE-M3 54 cells (XGBoost) | BGE‑M3 · 54 ô |

Chế độ CF (NCF, NeuMF huấn luyện trên Kaggle) đã gỡ khỏi ứng dụng ngày 18/12/2026: NCF không thuộc công thức λ, và
bảng đánh giá của nó dùng giao thức khác nên không so sánh chung được. File `ncf.pt` vẫn nằm trong thư mục artifact của
phiên bản (có kiểm sha256) để tham chiếu, nhưng engine không nạp.

## 3. Các bước cho một người học

1. **Lịch sử:** các khóa "đã học" (completed), sắp theo thời gian, với trọng số wⱼ = 0,5^k.
2. **Hồ sơ:** 3 chunk. Vector BGE‑M3 của mỗi chunk được lưu cache trong cột `learner_profile_chunks.embedding`.
3. **Điểm thành phần:** gồm Markov, 54 ô BM25 và 54 ô BGE‑M3. Mỗi họ được XGBoost cho ra một điểm, rồi tính `ztk` trên
   các khóa chưa học.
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

- Tầng giải thích rule-based và AI/Gemini đã **gỡ ngày 07/12/2026**. Lời giải thích nay chỉ là bằng chứng do engine tính
  trực tiếp, không gọi LLM.
- Trang *Pipeline Insights* đã gỡ (13/12/2026). Tab **Compare** của trang Recommendations hiển thị trọng số của từng thành phần cho
  người đang xem và bảng z – cùng phép tính với danh sách Hybrid và panel Why: mọi khóa chưa học theo thứ tự điểm, đến
  khóa cuối của Top-K, khóa được chọn mang đúng hạng #r, khóa bị loại mang lý do.

## 5. Kết quả đánh giá

**Thiết lập** (`build_hybrid.py`). Nhánh `catalog-278`: `build_hybrid --lambda-max 0.55`, báo cáo `logs/hybrid_eval_20261225_141435.json`, phiên bản `hybrid-lambda-20261225-141451`; dòng không trần μ = 150 từ cùng báo cáo; dòng μ = 50 từ `logs/hybrid_eval_20261224_234504.json` (`--notebook-grid`). Các dòng có trần / μ = 200 lấy từ báo cáo `logs/hybrid_eval_20261220_213352.json` của nhánh `main` (cùng dữ liệu, cùng giao thức):
- Dữ liệu `data_Final_can_bang`: 20.544 người học, 278 khóa (178 Coursera + 100 Udemy), 97.719 lượt.
- Khóa cuối của mỗi người là đáp án test, khóa kế cuối là đáp án val. Xếp hạng mọi khóa chưa học.
- Test gồm **toàn bộ 20.544 người**. Markov và độ phổ biến được tính sạch theo thời gian, chia theo 46 quý.

| Phương pháp | val nDCG@10 (uw) | **test nDCG@10** | HR@10 | MRR | Notebook test nDCG@10 |
|---|---:|---:|---:|---:|---:|
| **Hybrid λ, bản phục vụ nhánh `catalog-278`** (λmax = 0,55, μ = 100, β = 0,5) | 0,5540 | **0,5548** | 0,6973 | 0,5191 | – |
| Hybrid λ không trần, lưới rộng (μ = 150, β = 0,5) | 0,5538 | 0,5533 | **0,7022** | 0,5158 | – |
| Hybrid λ, lưới gốc notebook (μ = 50, β = 0,5, không trần) | 0,5512 | 0,5507 | 0,7004 | 0,5130 | 0,5507 |
| Hybrid λ có trần, nhánh `main` (μ = 50, β = 0,5, λmax = 0,4) | 0,5556 | 0,5548 | 0,6942 | 0,5200 | – |
| Hybrid λ không trần, lưới mở rộng (μ = 200, β = 0,5) | 0,5530 | 0,5534 | 0,7017 | 0,5159 | – |
| Trọng số cố định (nội dung 0,9, β = 0,5) | 0,5501 | 0,5457 | 0,6765 | 0,5136 | – |
| Markov bậc 1 | 0,5321 | 0,5392 | 0,6877 | 0,5012 | – |
| BM25 · 54 ô · XGBoost | 0,5223 | 0,5007 | 0,6319 | 0,4692 | 0,4980 |
| BGE‑M3 · 54 ô · XGBoost | 0,5209 | 0,5010 | 0,6368 | 0,4683 | 0,5052 |
| MostPop | 0,0967 | 0,0875 | 0,1703 | 0,0815 | – |

**So cặp trên cùng người, bản phục vụ nhánh `catalog-278`** (test, KTC 95% bootstrap):

| So sánh | Chênh | KTC 95% |
|---|---:|---|
| Hybrid λ (λmax 0,55) − Markov | +0,0156 | [+0,0135; +0,0178] |
| Hybrid λ (λmax 0,55) − trọng số cố định | +0,0092 | [+0,0075; +0,0108] |
| Hybrid λ (λmax 0,55) − không trần (μ 150) | +0,0015 | [+0,0004; +0,0025] |
| Hybrid λ (λmax 0,55) − lưới gốc notebook (μ 50) | +0,0041 | [+0,0027; +0,0055] |
| Hybrid λ (λmax 0,55) − BGE‑M3 | +0,0538 | [+0,0505; +0,0569] |
| Hybrid λ (λmax 0,55) − BM25 | +0,0541 | [+0,0508; +0,0572] |
| BGE‑M3 − BM25 | +0,0003 | [−0,0026; +0,0033] |

Theo mức thưa dữ liệu Markov (0 / 0,1 / 1 / 5 / 25 / 100%), bản phục vụ (λmax 0,55, μ = 100) đạt 0,5135 / 0,5141 / 0,5167 /
0,5304 / 0,5454 / 0,5548; so với trọng số cố định: bằng ở 0%, hơn ở 0,1%, 1%, 25%, 100%, kém ở 5% (−0,0025 [−0,0038; −0,0012]).
So với không trần μ = 150 (0,5135 / 0,5142 / 0,5167 / 0,5314 / 0,5442 / 0,5533): hơn ở 25% (+0,0012) và 100% (+0,0015),
kém ở 5% (−0,0010 [−0,0017; −0,0004]), ngang ở các mức còn lại. Lưới gốc (μ = 50) đạt 0,5135 / 0,5144 / 0,5172 / 0,5300 /
0,5403 / 0,5507. λ test của bản phục vụ: p10 0,24, trung vị 0,46, p90 0,51 (không trần μ = 150: 0,34 / 0,76 / 0,91).

**So cặp, phiên bản có trần của nhánh `main`** (tham chiếu, test, KTC 95% bootstrap):

| So sánh | Chênh | KTC 95% |
|---|---:|---|
| Hybrid λ − Markov | +0,0155 | [+0,0134; +0,0177] |
| Hybrid λ − trọng số cố định | +0,0091 | [+0,0076; +0,0106] |
| Hybrid λ − λ không trần (μ = 200) | +0,0014 | [+0,0004; +0,0025] |
| Hybrid λ − λ không trần bản cũ (μ = 50) | +0,0041 | [+0,0026; +0,0056] |
| Hybrid λ − BGE‑M3 | +0,0538 | [+0,0505; +0,0568] |
| Hybrid λ − BM25 | +0,0541 | [+0,0509; +0,0570] |
| BGE‑M3 − BM25 | +0,0003 | [−0,0026; +0,0033] |

**Theo mức thưa dữ liệu Markov** (chỉ giữ một phần lượt chuyển; n_u là trung vị):

| Tỉ lệ giữ lại | n_u | Markov | Cố định | λ không trần (μ 200) | **λ có trần** | λ − cố định [KTC 95%] | λ − không trần [KTC 95%] |
|---:|---:|---:|---:|---:|---:|---|---|
| 0 | 0 | 0,0000 | 0,5135 | 0,5135 | 0,5135 | 0,0000 (cùng thứ hạng: Markov bằng 0) | 0,0000 |
| 0,1% | 0 | 0,1210 | 0,5111 | 0,5141 | **0,5144** | +0,0033 [+0,0022; +0,0043] | +0,0003 [+0,0001; +0,0006] |
| 1% | 3,5 | 0,3321 | 0,5134 | 0,5166 | **0,5170** | +0,0036 [+0,0022; +0,0049] | +0,0004 [−0,0001; +0,0009] |
| 5% | 21 | 0,4604 | **0,5329** | 0,5302 | 0,5318 | −0,0011 [−0,0023; 0,0000] | +0,0016 [+0,0010; +0,0022] |
| 25% | 121 | 0,5148 | 0,5412 | 0,5441 | **0,5458** | +0,0046 [+0,0033; +0,0058] | +0,0017 [+0,0010; +0,0024] |
| 100% | 488 | 0,5392 | 0,5457 | 0,5534 | **0,5548** | +0,0091 [+0,0076; +0,0106] | +0,0014 [+0,0004; +0,0025] |

**Đọc kết quả:**
- Trên dữ liệu đầy đủ (cấu hình đang phục vụ), hybrid λ có trần hơn mọi thành phần, hơn trọng số cố định và hơn λ
  không trần, đều có ý nghĩa thống kê. Đổi lại HR@10 giảm nhẹ (0,7004 → 0,6942) trong khi MRR tăng (0,5130 → 0,5200):
  đáp án lên hạng cao hơn ở phần lớn người, một phần nhỏ người rơi khỏi top-10.
- So với trọng số cố định, λ có trần **thắng ở 4/5 mức có Markov**; ở mức 5% chênh −0,0011, KTC chạm 0 (trước khi có
  trần, mức này thua có ý nghĩa −0,0029). Ở 0% hai cách cho cùng thứ hạng.
- So với λ không trần, trần **không làm kém đi ở mức nào** và tốt hơn có ý nghĩa ở 0,1%, 5%, 25%, 100%.
- BM25 và BGE‑M3 **ngang nhau** (chênh +0,0003, KTC chứa 0). Ở các bản trước, khi mục tiêu nghề còn dùng bảng tra
  Kaggle, BM25 nhỉnh hơn có ý nghĩa (+0,005).
- Theo nhóm (test, hybrid có trần / bản cũ): khóa kế tiếp trong chuỗi 0,835 / 0,824; không trong chuỗi 0,290 / 0,292;
  có hồ sơ 0,627 / 0,622; không hồ sơ 0,392 / 0,390; Udemy 0,384 / 0,382.
- **Lịch sử ngày 13/12/2026** (test nDCG@10, hybrid / BM25 / BGE‑M3):
  - `080320` (ngành ISCED, mục tiêu theo bảng Kaggle): 0,5509 / 0,5056 / 0,5003;
  - `102246` (ngành CIP 2020): 0,5507 / 0,5050 / 0,5000;
  - `125022` (mục tiêu = 1 trong 1.016 nghề theo bảng tra notebook `mo_ta_nghe.json`, bỏ "chỉ nhóm nghề"): 0,5507 /
    0,5007 / 0,5010. Hybrid không đổi; BM25 giảm 0,004, BGE‑M3 tăng 0,001.

### 5.1. Vì sao thêm trần λmax (20/12/2026)

**Vấn đề của dạng gốc λ = n/(n+μ), μ = 50:**
- n_u thường rất lớn (test: trung vị 488; trên web sau khi nạp đủ 359.642 lượt: trung vị 549, p90 2.290), nên λ trung
  vị 0,907 (test) / 0,917 (web, 55% người có λ > 0,9). Nội dung gần như không còn tác dụng.
- z_Markov không kẹp, có thể lên tới ~59 trong khi z nội dung thường 3–6. Ở top‑10, Markov chiếm **77%** độ lớn điểm.
- Trên val, nDCG@10 tăng đều theo μ tới tận biên lưới μ = 50 của notebook: lưới chưa đủ rộng.

**Thực nghiệm** (cùng bộ điểm thành phần, chọn trên val `uw` theo trung bình 6 mức, báo cáo test 20.544 người):

| Họ công thức | Tham số chọn trên val | val | test nDCG@10 | − bản cũ [KTC 95%] |
|---|---|---:|---:|---|
| Bản cũ: λ, μ ≤ 50 | μ 50, β 0,5 | 0,5363 | 0,5507 | – |
| A. λ, mở rộng μ tới 20.000 | μ 200, β 0,5 | 0,5378 | 0,5534 | +0,0027 [+0,0016; +0,0038] |
| **B. λ có trần** | **μ 50, β 0,5, λmax 0,4** | 0,5390 | **0,5548** | **+0,0041 [+0,0026; +0,0056]** |
| C. trọng số cố định | nội dung 0,95, β 0,5 | 0,5360 | 0,5341 | −0,0166 [−0,0194; −0,0137] |
| D. λ + kẹp z_Markov | μ 100, β 0,5, kẹp ±5 | 0,5397 | 0,5531 | +0,0024 [+0,0008; +0,0043] |
| E. trần + kẹp (bao B, D) | μ 10, β 0,5, λmax 0,4, kẹp ±5 | 0,5399 | 0,5499 | −0,0008 [−0,0029; +0,0012] |

(Số val của bảng này là TB 6 mức; số val trong bảng mục 5 là ở mức 100%.)

**Đọc kết quả và lý do chọn B:**
- B, D, E cách nhau ≤ 0,0009 trên val, cỡ 1–1,5 sai số chuẩn của chênh cặp (SE ≈ 0,0003–0,0006): về thống kê là ngang
  nhau. Cả ba đều hơn bản cũ ~4,5 SE. E đứng đầu val nhưng **không** hơn bản cũ trên test. Như vậy chọn "điểm val cao
  nhất" ở mức chênh này chỉ là chọn nhiễu, nên cần một tiêu chí khác ngoài con số val.
- B được chọn vì ba lý do có trước khi xem test:
  1. Chỉ thêm 1 tham số vào công thức notebook và giữ nguyên dạng z‑score.
  2. Trần giữ cho tỉ trọng không tăng theo quy mô dữ liệu. Web có n_u lớn hơn tập đánh giá, mà với λ không trần thì
     tỉ trọng Markov trên web còn cao hơn mức đã đo.
  3. Đúng ý thiết kế: hành vi đi tiếp quan trọng, nhưng nội dung và hồ sơ luôn được tính.
- Khi thêm λmax vào lưới của chính `build_hybrid.py` (không đổi tiêu chí chọn), giao thức tự chọn đúng μ 50, β 0,5,
  λmax 0,4, nên tham số không phải do nhìn test mà ra.

**Tỉ trọng sau khi đổi:**

| | λ trung vị (test) | λ p10–p90 (test) | λ trung vị (web) | Tỉ phần Markov trong độ lớn điểm top‑10 |
|---|---:|---|---:|---:|
| Bản cũ (μ 50, không trần) | 0,907 | – | 0,917 | 77% |
| **Bản mới (μ 50, λmax 0,4)** | **0,363** | 0,241–0,387 | **0,367** | **27%** |

### Kiểm chứng build ↔ phục vụ ↔ DB (13/12/2026)

Build (`Experiment`, vector hóa) và phục vụ (`HybridEngine`, từng người) là hai bộ mã khác nhau. Ba bước kiểm tra độc
lập đã được chạy (khi đó ứng dụng còn chế độ CF, nên có các mục kiểm tra NCF):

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
| Tham số học được | Học trên Colab (GPU) | **Học lại** bằng cùng quy trình trên CPU (không chép số). Với lưới gốc, μ và β trùng notebook (50; 0,5). Nhánh `catalog-278`: cùng giao thức, trần λmax = 0,55, lưới μ rộng hơn → μ = 100, β = 0,5; nhánh `main` thêm trần λmax = 0,4 (mục 5.1). BM25 cao hơn 0,0027, BGE‑M3 thấp hơn 0,0042 |
| `zt` (z từng ô) | Hàng hằng số khi sd ≤ 1e‑6 (ngưỡng tuyệt đối) | Ngưỡng **tương đối** sd ≤ 1e‑6·max(1, \|mean\|). Hàng mà mọi ứng viên cùng giá trị fill (vd. mọi khóa đã học thiếu chunk `learn`, điểm ≈ 11,4) lệch 1–2 ulp float32, nên ngưỡng tuyệt đối biến nhiễu làm tròn thành z = ±1 |
| Thứ tự lịch sử cùng ngày | Thứ tự dòng dữ liệu (`ord`) | (ngày, id lượt học), trùng thứ tự dòng của build cho cả 20.544 người. **Đã sửa 13/12/2026:** trước đó engine phá hòa theo mã khóa, làm lệch trọng số 0,5^k của 26% người (5.254 người có khóa cùng ngày) |
| Catalog phục vụ | 278 khóa | Nhánh `catalog-278`: **đúng 278 khóa**, từ điển BM25 trùng lúc build (17.041 thuật ngữ). Nhánh `main`: XGBoost học trên 278 khóa, rồi **phục vụ 4.114 khóa**: từ điển BM25, vector BGE‑M3 và giá trị fill (`config.pair_fill`) được tính lại, tham số giữ nguyên. Mỗi request chỉ tính các hàng của khóa trong lịch sử (`HybridBundle.pair_rows`) thay vì ma trận 4.114 × 4.114 ([DATABASE.md](DATABASE.md) §7) |
| Markov | Đếm trên lượt train | Đếm từ **mọi lượt trong DB** và tự cập nhật khi người dùng web học. Nhánh `catalog-278`: 97.722 lượt, 77.174 lượt chuyển tiếp. Nhánh `main`: 359.642 lượt của 78.512 người (đủ `data_cf_4114`), 281.126 lượt chuyển tiếp |
| NCF | Huấn luyện trong notebook | Không phục vụ (gỡ 18/12/2026). Nhánh `main` giữ bản Kaggle 4.114 khóa làm artifact tham chiếu; nhánh `catalog-278` ghi `config.cf = null` vì NCF không áp được cho 278 khóa |
| Ngành | Định nghĩa CIP 2020 qua bảng tra `nganh_cip.json` (69 tên ngành); tên ngoài bảng tra giữ chữ gốc | Định nghĩa CIP 2020 tra theo **mã** `field_cip_code` ([TAXONOMY.md](TAXONOMY.md)). Chữ chưa có mã không thành chunk |
| Chunk nghề | Mô tả nghề O\*NET qua bảng tra `mo_ta_nghe.json` (67 mục tiêu, 2.212 người, biến thể *"mô tả thay tên"*); 72 người ngoài bảng tra giữ chữ gốc | Mô tả O\*NET tra theo **mã** nghề (cùng nghề với notebook cho 2.212/2.212 người); 72 người chưa có mã không có chunk |
| Người mới | Không có | λ_u = 0 nên điểm dựa vào 18 ô hồ sơ; chưa có hồ sơ thì xếp theo số lượt học |
| Nhiều ngành / nghề (từ 23/12/2026) | Mỗi người 1 ngành, 1 nghề | Người dùng web chọn tối đa 5 ngành và 5 nghề. Mỗi lựa chọn là một chunk riêng (`field`, `field_2`…; `career`, `career_2`…). Ô hồ sơ `field → b` (và `career → b`) = **MAX theo từng khóa** của điểm thô (BM25 hoặc cosine) trên các lựa chọn, rồi mới điền trung tính (`trung_tinh`) và tính z như cũ. Lý do: XGBoost học với đúng một ngành / một nghề, nên mỗi ô vẫn mang ý nghĩa "mức khớp với ngành (nghề) phù hợp nhất", cùng thang giá trị lúc học; khóa hợp với bất kỳ lựa chọn nào đều được điểm của lựa chọn đó, không bị pha loãng như khi lấy trung bình. Chỉ một lựa chọn → đúng phép tính cũ, nên mọi số đo val/test không đổi. Câu *Why this course* nêu lựa chọn khớp nhất với khóa (cùng phép MAX). Kiểm thử: `test_multi_choice_profile_cell_is_max_over_choices` |

**Quay lại phương pháp cũ:** engine hiện tại không nạp được các phiên bản CombSUM. Mã cũ còn trong git (commit `439d898`),
bản sao DB đầy đủ trước khi dọn nằm ở
`D:\DATN\_archive\app_backups_20261212\pre_cleanup_20261213\courserec_full.dump`.

## 7. API

| Đường dẫn | Ghi chú |
|---|---|
| `GET /api/recommendations?k=10&mode=hybrid\|markov\|lexical\|semantic` | `preset=lai_tat_ca` cũ vẫn chạy, tương ứng `hybrid` |
| `GET /api/recommendations/compare?k=10` | Các danh sách cạnh nhau, số khóa trùng với hybrid, `ranking` (bảng z trước re-ranking) và `formula` |
| `GET /api/recommendations/presets` | 4 chế độ, kết quả val/test của phiên bản đang chạy, số tham chiếu của notebook |

Định dạng response đầy đủ: [API.md](API.md) §3.
