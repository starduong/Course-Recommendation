# Tầng xếp hạng thứ hai (Learning-to-Rank) và đa dạng hóa MMR: thí nghiệm và quyết định (08/12/2026)

> Mã nguồn:
> - `backend/recsys/hybrid/ranker.py`: đặc trưng, GBDT đơn điệu, MMR;
> - `backend/scripts/build_ranker.py`: học, chọn, đánh giá;
> - `backend/recsys/hybrid/engine.py`: `final_score`, `recommend`;
> - `backend/scripts/extend_hybrid_catalog.py`: tùy chọn `--ranker`, `--mmr`.
>
> Nhật ký đầy đủ: `backend/logs/ranker_20261208_220004.json`.

## 1. Tóm tắt quyết định

| Kỹ thuật | Trên 178 khóa (giao thức build_hybrid) | Trên catalog 4.014 khóa | Đang phục vụ? |
|---|---|---|---|
| Tầng xếp hạng 2: GBDT ràng buộc đơn điệu, học kiểu DropoutNet | **+0,019** nDCG@10 (đủ CF), **+0,075** (khóa lạnh) | **−0,09 đến −0,11** (xem §4) | **Không** |
| Đa dạng hóa MMR (λ = 0,5, 30 khóa đầu) | −0,0006 nDCG@10, ILS 0,884 → 0,879 | nDCG không đổi; **−17% cặp khóa gần trùng** | **Có** |

Phiên bản đang hoạt động là `hybrid-combsum-20261208-231512`: CombSUM tầng 1, các luật của [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md), và MMR.

## 2. Tầng xếp hạng 2: thiết kế

Tầng 1 (5 thành phần CF / từ vựng / ngữ nghĩa) chấm điểm mọi khóa. Tầng 2 ghép 5 điểm z với **ngữ cảnh người học × khóa** mà CombSUM (cộng đều) không thấy:

| Đặc trưng | Ý nghĩa | Ràng buộc đơn điệu |
|---|---|---|
| `z_itemknn`, `z_bpr`, `z_ncf`, `z_lexical`, `z_semantic` | điểm z tầng 1 | ↑ |
| `pop_prior` | z(log(1 + số lượt đánh giá Coursera)), có cho mọi khóa | ↑ |
| `rating_prior` | z(điểm sao trung bình Bayes) | ↑ |
| `novelty`, `n_new_skills` | tỉ lệ / số kỹ năng của khóa mà người học **chưa có** | ↑ |
| `prereq_cov` | tỉ lệ kỹ năng đầu vào đã có | ↑ |
| `level_above` / `level_below` | số bậc cấp độ vượt / thấp hơn trình độ hiện tại | ↓ / tự do |
| `next_in_series` / `series_blocked` | bước kế tiếp của chuỗi / khóa giữa chuỗi chưa học khóa trước | ↑ / ↓ |
| `domain_overlap` | trùng lĩnh vực con với các khóa đã học | ↑ |
| `cf_known` | khóa có dữ liệu CF hay không | tự do |

**Các điểm làm chặt:**

- **Ràng buộc đơn điệu.** Ví dụ: khóa liên quan hơn, hoặc đáp ứng tiên quyết tốt hơn, **không bao giờ** bị chấm thấp hơn vì cây khớp nhiễu. Test `test_ranker_is_monotone` kiểm tra điều này.
- **Giao thức không nhìn test khi chọn.**
  - Người val chia đôi theo mã băm: nửa A học, nửa B chọn. Test chỉ đo một lần.
  - Ứng viên gồm logistic và GBDT, mỗi loại có và không có `pop_prior`.
- **Hằng số chuẩn hóa của lúc học được lưu vào mô hình.** `pop_prior` và `rating_prior` không được tính lại trên catalog phục vụ; nếu tính lại, cùng một khóa sẽ có giá trị khác.
- **Khóa lạnh (DropoutNet, Volkovs et al. 2017).**
  - Bản đầu tiên học thẳng trên 178 khóa (khóa nào cũng có CF). Khi phục vụ, nó chỉ đưa **0,02%** khóa mới vào Top-10, so với 35% của CombSUM: khóa chưa có lượt học gần như không bao giờ được gợi ý.
  - Bản sau: khi học, xóa CF của ngẫu nhiên một nửa số khóa và thêm cờ `cf_known`. Cấu hình được chọn theo trung bình hai kịch bản (đủ CF và khóa lạnh giả lập).
- **Hòa điểm.** GBDT chia đặc trưng thành bin nên nhiều khóa có cùng điểm; phá hòa bằng thứ tự tầng 1.
- **Người chưa có lịch sử không dùng tầng 2.** Mọi người dùng để học tầng 2 đều có lịch sử. Thử với người mới, khóa ngôn ngữ phổ biến (Korean, Chinese) lọt vào Top-10 của một hồ sơ AI.

## 3. Kết quả trên 178 khóa (data_Final, 14.237 người test, đo một lần)

| Kịch bản | CombSUM | Tầng 2 (GBDT đơn điệu, 300 cây, 15 lá) | Δ nDCG@10 [KTC95%] |
|---|---|---|---|
| Đủ CF | 0,5895 | 0,6087 | +0,0192 [+0,0169; +0,0215] |
| Khóa lạnh (50% khóa mất CF) | 0,5174 | 0,5923 | +0,0748 [+0,0710; +0,0788] |

Tầng 2 cải thiện ở cả 3 nhóm độ dài lịch sử. GBDT thắng logistic (nửa B: 0,6140 so với 0,5987 trung bình hai kịch bản).

## 4. Vì sao không phục vụ tầng 2 trên catalog 4.014 khóa

Đo trên 400 người test của catalog 4.014 khóa:

| | CombSUM | Tầng 2 |
|---|---|---|
| nDCG@10 (mọi khóa chưa học) | **0,646** | 0,540 |
| nDCG@10 **chỉ xếp giữa 178 khóa cũ** (loại thiên lệch "đáp án luôn là khóa cũ") | **0,675** | 0,583 |
| Khóa mới trong Top-10 | 35,5% | 55,7% |

- Ngay cả khi chỉ so giữa các khóa cũ, tầng 2 vẫn kém 0,09.
- **Nguyên nhân:** điểm z của từng thành phần được chuẩn hóa **theo catalog đang xếp hạng**. Với 4.014 khóa, phân phối z của cùng một khóa liên quan khác hẳn lúc 178 khóa, nên ngưỡng cây học trên 178 khóa không còn đúng. CombSUM (cộng z với trọng số bằng nhau) không có ngưỡng nên ít bị ảnh hưởng.
- **Kết luận:** muốn dùng tầng 2 cho 4.014 khóa, phải có **lượt học trên chính catalog đó** để học lại. Cách làm là dựng lại người học / lượt học từ `reviews.jsonl` cho 4.014 khóa, rồi chạy `build_hybrid` → `build_ranker` trên dữ liệu mới. Khi đó chỉ cần `extend_hybrid_catalog --from-build … --ranker …`; engine đã sẵn sàng.
- Các phiên bản thử nghiệm có tầng 2 vẫn nằm trong `rec_model_versions` (không hoạt động), **không nên kích hoạt lại**:
  - `…-220536`: thiếu hằng số chuẩn hóa, engine tự tắt tầng 2;
  - `…-221644`: tầng 2 bỏ quên khóa mới;
  - `…-225511`: tầng 2 DropoutNet.

## 5. Đa dạng hóa MMR (đang phục vụ)

- **Công thức** (Carbonell & Goldstein 1998). Trên 30 khóa **hợp lệ** đầu (sau luật chuỗi / kỹ năng), chọn tham lam:

  `argmax λ·độ liên quan − (1 − λ)·max cos(khóa, các khóa đã chọn)`

  Vector nội dung là trung bình e5 của chunk tên, kỹ năng và mục tiêu học. Sau đó mới áp bước cấp độ.
- **Chọn λ.** Lấy λ nhỏ nhất (đa dạng nhất) mà nDCG@10 trên nửa B **không giảm có ý nghĩa** so với λ = 1, được **λ = 0,5**.
- **Trên 4.014 khóa** (800 người, CombSUM):

| λ | nDCG@10 | Δ [KTC95%] | ILS@10 | Cặp gần trùng (cos > 0,95) / danh sách |
|---|---|---|---|---|
| 1,0 | 0,5355 | — | 0,9003 | 2,07 |
| 0,5 | 0,5374 | [−0,003; +0,006] | 0,8978 | **1,72** |

- API trả thêm `diversity` gồm λ, kích thước vùng và ILS của danh sách. Giao diện hiện chip *Diversified*.
- Chỉ áp cho chế độ lai. Muốn tắt: xuất bản phiên bản không có `--mmr`.
