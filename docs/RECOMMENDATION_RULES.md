# Hồ sơ nghề nghiệp theo O\*NET và luật tái xếp hạng gợi ý (08/12/2026)

> **Ghi chú 13/12/2026:** tài liệu này ghi lại thay đổi ở thời điểm phương pháp **Lai CombSUM** (e5-base-v2, hồi quy logistic) còn phục vụ; các số liệu bên dưới là của phương pháp đó. Phương pháp hiện tại: **Công thức λ · Markov + BGE-M3 + BM25** (mục 3b, `BaoCao54_Final_can_bang.ipynb`), NCF là chế độ CF riêng (từ 13/12/2026, phiên bản `hybrid-lambda-20261213-125022`), xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md). Luật chuỗi, kỹ năng đầu vào và chunk nghề = mô tả O\*NET vẫn giữ nguyên. **Từ 13/12/2026 luật chỉ LOẠI khóa**: đã bỏ khóa thay thế (bước kế tiếp / khóa bắc cầu), đa dạng hóa MMR và ưu tiên cấp độ, để thứ hạng hiển thị luôn trùng thứ tự điểm (§2.0).

> Mã nguồn:
> - hồ sơ: `backend/recsys/hybrid/core.py` (`profile_chunks`), `backend/app/services/hybrid_service.py` (`_chunks_of`), `backend/app/services/taxonomy_service.py`;
> - luật: `backend/recsys/hybrid/engine.py` (`gate`, `recommend`), cấu hình ở cuối `backend/recsys/hybrid/config.py`;
> - đánh giá: `backend/scripts/eval_catalog.py --rules`.
>
> Ràng buộc danh mục ngành / nghề: xem [TAXONOMY.md](TAXONOMY.md).

## 1. Mục tiêu nghề nghiệp: mô tả nghề O\*NET thay cho tên nghề

**Thay đổi.** Văn bản của chunk hồ sơ `career` đưa vào BM25 và e5-base-v2 nay là **mô tả nghề O\*NET** (`onet_occupations.description`) của mã nghề đã chọn. Tên nghề chỉ còn dùng để hiển thị.

Ví dụ: *Data Scientists* → *"Develop and implement a set of techniques or analytics applications to transform raw data into meaningful information using data-oriented programming languages and visualization software. Apply data mining, data modeling, natural language processing, and machine learning…"*

**Vì sao tốt hơn.** Tên nghề chỉ có 1–3 từ. BM25 gần như không có từ nào để khớp với chunk của khóa học, còn e5 phải đoán nghĩa từ một cụm rất ngắn. Mô tả nghề liệt kê đúng công việc và kỹ năng (data mining, machine learning, visualization…), đây cũng là những từ xuất hiện trong kỹ năng, mục tiêu học tập và mô tả của khóa học.

**Cách làm.**

| Điểm | Trước | Sau |
|---|---|---|
| Chunk hồ sơ | `field`, `career` (tên nghề), `interests`, `career_desc` (mô tả nghề) | `field`, `career` (**mô tả nghề**), `interests` |
| Số ô hồ sơ / họ | 4 × 6 = 24 | 3 × 6 = 18 |
| Ngành / nghề chưa có mã (chữ cũ) | vẫn thành chunk | **không** thành chunk |

- `career_desc` bị bỏ vì sau thay đổi nó trùng nội dung với `career`. Giữ cả hai sẽ đếm một văn bản hai lần.
- Văn bản chunk được dựng ở **một hàm duy nhất** (`hybrid_service._chunks_of` → `core.profile_chunks`), dùng cho cả huấn luyện (`build_hybrid`, `extend_hybrid_catalog`) và phục vụ. Nhờ vậy văn bản lúc học hệ số và lúc gợi ý luôn giống nhau.

**Học lại hệ số, không đặt tay.** Đổi văn bản chunk làm hệ số hồi quy logistic cũ (học với tên nghề) không còn đúng, nên mô hình được học lại theo đúng quy trình cũ:

1. `build_hybrid --data data_Final --no-publish`: học lại trên val của data_Final (178 khóa) gồm k1/b, cách gộp, hệ số hồi quy, BPR-MF / NCF; đo trên test.
2. `extend_hybrid_catalog --from-build <pkl>`: mở rộng sang catalog 4.014 khóa với tham số vừa học (xem [CATALOG_4K.md](CATALOG_4K.md)), rồi kích hoạt phiên bản mới.

Kết quả so với phiên bản trước (cùng giao thức build_hybrid, data_Final 178 khóa; `logs/hybrid_eval_20261208_204500.json`):

| Phương pháp | val nDCG@10 trước → sau | test nDCG@10 trước → sau |
|---|---|---|
| Từ vựng (BM25 36 ô + hồ sơ) | 0,5499 → **0,5533** | 0,5284 → 0,5284 |
| Ngữ nghĩa (e5 36 ô + hồ sơ) | 0,5384 → **0,5394** | 0,5185 → 0,5185 |
| Lai CombSUM | 0,6135 → 0,6136 | 0,5902 → 0,5895 |

- Val tăng nhẹ ở cả từ vựng lẫn ngữ nghĩa. Test gần như không đổi, chênh lệch nằm trong mức dao động huấn luyện lại BPR/NCF.
- Mức thay đổi nhỏ vì chỉ 2.159 / 14.237 người trong dữ liệu (15%) có mục tiêu nghề. Lợi ích chính nằm ở người dùng web, vốn luôn chọn nghề theo mã.
- Trên catalog 4.014 khóa (`eval_catalog`, 2.000 người), lai có nDCG@10 = 0,5160, so với 0,5155 của phiên bản trước.
- Phiên bản đang hoạt động: `hybrid-combsum-20261208-204644`.

## 2. Luật lọc sau mô hình

Mô hình chấm điểm **mọi** khóa chưa học. Sau đó engine duyệt các khóa theo thứ tự điểm giảm dần và áp các luật dưới đây. Đây là luật sư phạm, **không phải tham số học**. Hằng số `PREREQ_MIN_COVERAGE` nằm ở cuối `recsys/hybrid/config.py`.

### 2.0 Nguyên tắc: chỉ loại, không đảo thứ tự (13/12/2026)

- Luật chỉ **loại** khóa không đủ điều kiện; khóa còn lại giữ đúng thứ tự điểm, k khóa đầu là Top-k.
- Vì vậy ở **mọi chế độ**, khóa #1 có điểm cao nhất trong các khóa đủ điều kiện, #2 cao thứ hai, … Câu *Xếp hạng* trong panel Why this course nêu công thức điểm có số thật và so sánh với khóa liền trên / liền dưới; thẻ gợi ý hiện con số đó dưới vòng hạng (xem [WHY_THIS_COURSE.md](WHY_THIS_COURSE.md) §11).
- Đã bỏ ba bước từng làm hạng hiển thị khác thứ tự điểm: **khóa thay thế** (bước kế tiếp của chuỗi / khóa bắc cầu), **đa dạng hóa MMR**, **ưu tiên cấp độ**. Phần mô tả các bước này bên dưới được giữ lại như lịch sử thiết kế, đánh dấu *(đã bỏ)*.

### 2.1 Chuỗi khóa học (yêu cầu 4)

- Có 280 chuỗi với 1.184 khóa. Thứ tự trong mọi chuỗi liên tục từ 1 đến n (đã kiểm tra trong DB).
- **Luật:** khóa thứ n > 1 chỉ được gợi ý khi người học **đã học khóa thứ n − 1** của chuỗi.
  - Trước đây luật chỉ áp cho khóa có nguồn tiên quyết `spec_prev` (587 khóa trong chuỗi).
  - Nay luật áp cho **mọi** khóa giữa chuỗi. Ví dụ: khóa 2–5 của *Deep Learning* có nguồn `text` nên trước đây vẫn được gợi ý khi chưa học khóa 1.
- *(đã bỏ 13/12/2026)* **Thay thế:** khóa bị chặn nhường chỗ cho **bước kế tiếp** của chuỗi, tức khóa có thứ tự nhỏ nhất mà người học chưa học. Mọi khóa trước nó đều đã học, nên bước kế tiếp luôn hợp lệ về chuỗi. Khóa thay thế phải:
  - qua các luật còn lại (ẩn, trùng tên, kỹ năng) và chưa có trong danh sách;
  - nằm trong `SUBSTITUTE_WINDOW` = 200 vị trí đầu theo điểm, để vẫn liên quan tới người học. Lần chạy thử đầu tiên không có giới hạn này đã đưa một khóa ở vị trí 1.148 vào Top-10.
  - Ví dụ: người học quan tâm khóa 3 nhưng chưa học khóa nào của chuỗi → gợi ý khóa 1, kèm ghi chú *"Học trước khóa này: đây là bước kế tiếp của chuỗi chứa …"*.
- **Khóa trong chuỗi phải qua CẢ luật kỹ năng (2.2)** (sửa 13/12/2026). Trước đây, đã học khóa liền trước thì coi như đã đáp ứng tiên quyết và luật kỹ năng không chặn thêm. Kết quả là khóa thiếu kỹ năng đầu vào vẫn lọt vào Top-10, vd. *Teach English Now! Capstone Project 1* thiếu "Computer Literacy": 43/1.240 gợi ý trên 60 người dataset + tài khoản web, cả hybrid và CF. Nay một khóa chỉ được gợi ý khi **vừa** đã học khóa liền trước trong chuỗi, **vừa** đủ kỹ năng đầu vào; quét lại: 0/1.240. Test `test_chain_course_still_needs_entry_skills`.

### 2.2 Kỹ năng đầu vào (yêu cầu 3a)

- **Kỹ năng hiện có** của người học = *Knowledge & Skills* trên hồ sơ, tức hợp các kỹ năng đạt được (`ky_nang_dat_duoc`) của mọi khóa đã học (in_progress, completed). Kỹ năng tự khai báo đã bỏ từ trước (`profile_skills` ngừng dùng).
- **Yêu cầu** của khóa = danh sách `yeu_cau_dau_vao`.
  - 2.132 / 4.014 khóa có yêu cầu, trung bình 8,3 kỹ năng (trung vị 6, tối đa 21).
  - Nhãn kỹ năng cùng bộ từ vựng với kỹ năng đạt được: 2.016 / 2.029 nhãn yêu cầu được ít nhất một khóa trong catalog dạy, chiếm 99,85% số lần xuất hiện.
- **Luật:** khóa chỉ được gợi ý khi kỹ năng hiện có phủ **≥ `PREREQ_MIN_COVERAGE`** số kỹ năng yêu cầu. Mặc định là **1,0 (đủ tất cả)**, đúng yêu cầu "chưa đáp ứng thì bỏ". So khớp không phân biệt hoa thường và khoảng trắng.
- *(đã bỏ 13/12/2026)* **Thay thế bằng khóa bắc cầu:** trong `SUBSTITUTE_WINDOW` = 200 vị trí đầu của thứ tự điểm, chọn khóa hợp lệ có điểm cao nhất **dạy ít nhất một kỹ năng còn thiếu**. Thẻ gợi ý ghi *"Khóa bắc cầu cho “X”: dạy A, B mà khóa đó yêu cầu và bạn chưa có"*. Giới hạn 200 vị trí giữ khóa bắc cầu vẫn liên quan tới người học; không tìm được thì khóa hợp lệ kế tiếp lên thay như bình thường.
- **Người mới chưa học khóa nào** không có kỹ năng, nên chỉ nhận khóa không yêu cầu đầu vào: 1.882 khóa thuộc `beginner_none`, `explicit_none`, `unknown`, và 3 khóa `spec_prev` thiếu danh sách. Đây là hành vi mong muốn: bắt đầu từ khóa nhập môn.

### 2.3 Ưu tiên cấp độ thấp (yêu cầu 3b) — *đã bỏ 13/12/2026*

Đã gỡ khỏi engine (cùng `LEVEL_POOL`, `LEVEL_RANK`) vì làm hạng hiển thị khác thứ tự điểm. Mô tả dưới đây là thiết kế cũ.


- Thứ tự cấp độ: **Beginner (1) → Mixed (2) → Intermediate (3) → Advanced (4)**.
  - *Mixed* là khóa dành cho nhiều trình độ, nên đứng sau Beginner và trước Intermediate.
  - 15 khóa không ghi cấp độ được xếp như Mixed: không ưu tiên, không phạt.
- **Trình độ hiện tại** của người học = cấp độ cao nhất trong các khóa đã học. Người chưa học khóa nào có trình độ 0.
- **Luật:** lấy `LEVEL_POOL × k` khóa **hợp lệ** có điểm cao nhất (mặc định 2 × 10 = 20), rồi xếp:
  - khóa **không vượt** trình độ hiện tại: cùng một bậc, giữ thứ tự điểm;
  - khóa **vượt** trình độ: xếp sau, cấp độ càng cao càng sau;
  - cuối cùng cắt k.
  - Với người có hồ sơ nhưng chưa học khóa nào, luật này đúng là thứ tự **Beginner → Mixed → Intermediate → Advanced**.
  - **Ngoại lệ (13/12/2026):** tài khoản chưa có lịch sử lẫn hồ sơ được xếp thuần theo số lượt học giảm dần. Khi đó không sắp theo cấp độ và không áp dụng MMR; luật chuỗi và kỹ năng tiên quyết vẫn áp dụng. Xem [WHY_THIS_COURSE.md](WHY_THIS_COURSE.md) §9.
- **Vì sao tính theo trình độ hiện tại:** lần chạy thử đầu xếp cấp độ tuyệt đối (Beginner luôn đứng trước). Người đã học Deep Learning 2–4 (Intermediate) khi đó nhận 10 khóa Beginner, còn *Sequence Models* (khóa 5 của chuỗi, điểm cao nhất, đã đủ điều kiện) bị đẩy ra ngoài Top-10. Tính theo trình độ thì *Sequence Models* đứng #1, và chỉ khóa **khó hơn** trình độ hiện tại mới bị đẩy lùi. Đó là ý nghĩa "học level thấp trước rồi mới lên level cao".
- **Vì sao không sắp cả catalog theo cấp độ:** làm vậy thì Top-10 luôn là 10 khóa Beginner bất kể liên quan hay không. Vùng 2k giữ danh sách trong nhóm khóa phù hợp nhất với người học, trong vùng đó khóa dễ đứng trước.
  - `LEVEL_POOL = 1`: chỉ sắp lại thứ tự hiển thị của đúng Top-k theo điểm.
  - Tăng `LEVEL_POOL`: ưu tiên cấp độ mạnh hơn, đánh đổi độ liên quan.

### 2.4 Thứ tự áp luật

```
điểm mô hình (mọi khóa chưa học) → duyệt theo điểm giảm dần:
    ẩn?                       → loại
    giữa chuỗi, chưa học khóa trước? → loại
    chưa đủ kỹ năng đầu vào?  → loại   (áp cả với khóa trong chuỗi đã học khóa trước)
    trùng tên?                → loại
  → k khóa đầu tiên còn lại = Top-k (thứ tự điểm giữ nguyên)
```

- API `/api/recommendations` trả thêm:
  - `rerank`: số khóa bị chặn theo từng luật (`blocked`), số kỹ năng hiện có;
  - mỗi khóa có `rerank_detail` (`score_rank`, `held_back` = số khóa điểm cao hơn bị loại theo lý do), `display_value` (con số quyết định hạng) và `level`.
- Tab Compare → bảng *λ formula · z-score blend*: khóa bị chặn hiện mờ, gạch ngang (di chuột xem lý do loại); khóa được chọn được tô nền xanh (di chuột xem câu “Xếp hạng” của panel Why).

## 3. Đánh giá: luật khắt khe đến đâu so với hành vi thật

*Bảng dưới đo khi app còn phương pháp Lai CombSUM và còn luật cấp độ; giữ làm lịch sử. Biến thể mặc định hiện tại tương ứng dòng "Chỉ luật chuỗi + kỹ năng"; `eval_catalog --rules` nay chỉ còn biến thể `prereq`.*

Đo trên 2.000 người test với lịch sử = train + val và đáp án = khóa họ **thực sự** học tiếp (`eval_catalog --rules`, chế độ lai, catalog 4.014 khóa).

| Biến thể (chế độ lai, Top-10) | nDCG@10 | HR@10 |
|---|---|---|
| Không luật (thứ hạng của mô hình) | 0,5160 | 0,777 |
| Chỉ ưu tiên cấp độ | **0,5499** | 0,745 |
| Chỉ luật chuỗi + kỹ năng | 0,4641 | 0,569 |
| **Cả hai (mặc định của app)** | 0,4471 | 0,547 |

Khóa đáp án bị luật chặn:

| Lý do | Tỉ lệ người test |
|---|---|
| Chưa học khóa liền trước trong chuỗi | 21,1% |
| Chưa đủ kỹ năng đầu vào | 14,4% |
| Không bị chặn | 64,6% |

**Đọc kết quả.**

- **Ưu tiên cấp độ làm nDCG@10 tăng** (+0,034): người học thực sự hay chọn khóa không khó hơn trình độ hiện tại. Luật này vừa đúng yêu cầu vừa khớp hành vi thật.
- **Luật tiên quyết chặn 35,5% số khóa người học thực sự học tiếp.** Trên Coursera không có gì bắt học đúng thứ tự, nên nhiều người học khóa 3 trước khóa 1, hoặc học khóa cần kỹ năng mà họ chưa từng học trên nền tảng. Mức giảm HR@10 (0,777 → 0,547) chủ yếu là các khóa đó: luật cố ý không gợi ý chúng. Đây là **đánh đổi có chủ đích**, giữ lộ trình học đúng thứ tự thay vì bắt chước hành vi "nhảy cóc".
- Muốn nới luật: đặt `PREREQ_MIN_COVERAGE` thấp hơn (ví dụ 0,5). Có thể đo lại bằng `python -m scripts.eval_catalog --tag rules --rules`.
- Số liệu đánh giá của app (`rec_model_versions.metrics`) là thứ hạng **trước** tái xếp hạng (như notebook). Bảng trên là phép đo bổ sung.

## 4. Hạn chế

- **Kỹ năng chỉ đến từ khóa đã học trong hệ thống.** Người đã có kỹ năng từ nơi khác vẫn bị chặn ở các khóa cần kỹ năng đó cho đến khi học một khóa dạy nó. Muốn nới, đổi `PREREQ_MIN_COVERAGE` (ví dụ 0,5); không cần sửa mã.
- **`yeu_cau_dau_vao` nguồn `text` được trích tự động** từ đoạn văn yêu cầu đầu vào của Coursera, nên có thể dư kỹ năng. Đây là nguồn khiến luật kỹ năng chặn nhiều nhất (xem §3).
- **Không còn đa dạng hóa / ưu tiên cấp độ** (bỏ 13/12/2026): danh sách có thể lặp chủ đề và có thể có khóa Advanced trước khóa Beginner, vì thứ tự chỉ theo điểm.
- **Số liệu nDCG / HR của app** (`rec_model_versions.metrics`) đo **trước** tái xếp hạng, giống notebook. Tác động của luật được đo riêng ở §3.
