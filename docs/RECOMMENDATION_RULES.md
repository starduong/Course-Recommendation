# Hồ sơ nghề nghiệp theo O\*NET và luật tái xếp hạng gợi ý (08/12/2026)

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
| Chỉ chọn nhóm nghề (SOC major, không có mô tả O\*NET) | tên nhóm | tên nhóm (không đổi) |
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

## 2. Luật tái xếp hạng

Mô hình chấm điểm **mọi** khóa chưa học. Sau đó engine duyệt các khóa theo thứ tự điểm giảm dần và áp các luật dưới đây. Đây là luật sư phạm, **không phải tham số học**. Các hằng số nằm ở cuối `recsys/hybrid/config.py`.

### 2.1 Chuỗi khóa học (yêu cầu 4)

- Có 280 chuỗi với 1.184 khóa. Thứ tự trong mọi chuỗi liên tục từ 1 đến n (đã kiểm tra trong DB).
- **Luật:** khóa thứ n > 1 chỉ được gợi ý khi người học **đã học khóa thứ n − 1** của chuỗi.
  - Trước đây luật chỉ áp cho khóa có nguồn tiên quyết `spec_prev` (587 khóa trong chuỗi).
  - Nay luật áp cho **mọi** khóa giữa chuỗi. Ví dụ: khóa 2–5 của *Deep Learning* có nguồn `text` nên trước đây vẫn được gợi ý khi chưa học khóa 1.
- **Thay thế:** khóa bị chặn nhường chỗ cho **bước kế tiếp** của chuỗi, tức khóa có thứ tự nhỏ nhất mà người học chưa học. Mọi khóa trước nó đều đã học, nên bước kế tiếp luôn hợp lệ về chuỗi. Khóa thay thế phải:
  - qua các luật còn lại (ẩn, trùng tên, kỹ năng) và chưa có trong danh sách;
  - nằm trong `SUBSTITUTE_WINDOW` = 200 vị trí đầu theo điểm, để vẫn liên quan tới người học. Lần chạy thử đầu tiên không có giới hạn này đã đưa một khóa ở vị trí 1.148 vào Top-10.
  - Ví dụ: người học quan tâm khóa 3 nhưng chưa học khóa nào của chuỗi → gợi ý khóa 1, kèm ghi chú *"Học trước khóa này: đây là bước kế tiếp của chuỗi chứa …"*.
- Khi đã học khóa liền trước, khóa trong chuỗi được coi là **đã đáp ứng tiên quyết**. Tiên quyết của khóa trong chuỗi chính là khóa trước nó, đúng nghĩa `spec_prev`. Vì vậy luật kỹ năng (2.2) không chặn thêm.

### 2.2 Kỹ năng đầu vào (yêu cầu 3a)

- **Kỹ năng hiện có** của người học = *Knowledge & Skills* trên hồ sơ, tức hợp các kỹ năng đạt được (`ky_nang_dat_duoc`) của mọi khóa đã học (in_progress, completed). Kỹ năng tự khai báo đã bỏ từ trước (`profile_skills` ngừng dùng).
- **Yêu cầu** của khóa = danh sách `yeu_cau_dau_vao`.
  - 2.132 / 4.014 khóa có yêu cầu, trung bình 8,3 kỹ năng (trung vị 6, tối đa 21).
  - Nhãn kỹ năng cùng bộ từ vựng với kỹ năng đạt được: 2.016 / 2.029 nhãn yêu cầu được ít nhất một khóa trong catalog dạy, chiếm 99,85% số lần xuất hiện.
- **Luật:** khóa chỉ được gợi ý khi kỹ năng hiện có phủ **≥ `PREREQ_MIN_COVERAGE`** số kỹ năng yêu cầu. Mặc định là **1,0 (đủ tất cả)**, đúng yêu cầu "chưa đáp ứng thì bỏ". So khớp không phân biệt hoa thường và khoảng trắng.
- **Thay thế bằng khóa bắc cầu:** trong `SUBSTITUTE_WINDOW` = 200 vị trí đầu của thứ tự điểm, chọn khóa hợp lệ có điểm cao nhất **dạy ít nhất một kỹ năng còn thiếu**. Thẻ gợi ý ghi *"Khóa bắc cầu cho “X”: dạy A, B mà khóa đó yêu cầu và bạn chưa có"*. Giới hạn 200 vị trí giữ khóa bắc cầu vẫn liên quan tới người học; không tìm được thì khóa hợp lệ kế tiếp lên thay như bình thường.
- **Người mới chưa học khóa nào** không có kỹ năng, nên chỉ nhận khóa không yêu cầu đầu vào: 1.882 khóa thuộc `beginner_none`, `explicit_none`, `unknown`, và 3 khóa `spec_prev` thiếu danh sách. Đây là hành vi mong muốn: bắt đầu từ khóa nhập môn.

### 2.3 Ưu tiên cấp độ thấp (yêu cầu 3b)

- Thứ tự cấp độ: **Beginner (1) → Mixed (2) → Intermediate (3) → Advanced (4)**.
  - *Mixed* là khóa dành cho nhiều trình độ, nên đứng sau Beginner và trước Intermediate.
  - 15 khóa không ghi cấp độ được xếp như Mixed: không ưu tiên, không phạt.
- **Trình độ hiện tại** của người học = cấp độ cao nhất trong các khóa đã học. Người chưa học khóa nào có trình độ 0.
- **Luật:** lấy `LEVEL_POOL × k` khóa **hợp lệ** có điểm cao nhất (mặc định 2 × 10 = 20), rồi xếp:
  - khóa **không vượt** trình độ hiện tại: cùng một bậc, giữ thứ tự điểm;
  - khóa **vượt** trình độ: xếp sau, cấp độ càng cao càng sau;
  - cuối cùng cắt k.
  - Với người mới, luật này đúng là thứ tự **Beginner → Mixed → Intermediate → Advanced**.
- **Vì sao tính theo trình độ hiện tại:** lần chạy thử đầu xếp cấp độ tuyệt đối (Beginner luôn đứng trước). Người đã học Deep Learning 2–4 (Intermediate) khi đó nhận 10 khóa Beginner, còn *Sequence Models* (khóa 5 của chuỗi, điểm cao nhất, đã đủ điều kiện) bị đẩy ra ngoài Top-10. Tính theo trình độ thì *Sequence Models* đứng #1, và chỉ khóa **khó hơn** trình độ hiện tại mới bị đẩy lùi. Đó là ý nghĩa "học level thấp trước rồi mới lên level cao".
- **Vì sao không sắp cả catalog theo cấp độ:** làm vậy thì Top-10 luôn là 10 khóa Beginner bất kể liên quan hay không. Vùng 2k giữ danh sách trong nhóm khóa phù hợp nhất với người học, trong vùng đó khóa dễ đứng trước.
  - `LEVEL_POOL = 1`: chỉ sắp lại thứ tự hiển thị của đúng Top-k theo điểm.
  - Tăng `LEVEL_POOL`: ưu tiên cấp độ mạnh hơn, đánh đổi độ liên quan.
- Trên trang *Pipeline details* (Insights), khóa trong vùng 2k bị đẩy ra ngoài Top-k có nhãn **Level deferred**.

### 2.4 Thứ tự áp luật

```
điểm mô hình (mọi khóa chưa học) → duyệt theo điểm giảm dần:
    ẩn?                       → loại
    giữa chuỗi, chưa học khóa trước? → loại, thay bằng bước kế tiếp của chuỗi
    chưa đủ kỹ năng đầu vào?  → loại, thay bằng khóa bắc cầu
    trùng tên?                → loại
  → đủ LEVEL_POOL × k khóa → khóa vượt trình độ hiện tại xếp sau → Top-k
```

- API `/api/recommendations` trả thêm:
  - `rerank`: số khóa bị chặn theo từng luật, số khóa được thay, số kỹ năng hiện có, kích thước vùng cấp độ;
  - mỗi khóa có `substitute_for` (thay cho khóa nào, vì sao) và `level`.
- Insights → bước *Re-ranking* hiện danh sách khóa bị chặn, lý do, và khóa thay thế.

## 3. Đánh giá: luật khắt khe đến đâu so với hành vi thật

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
- Số liệu ở trang Benchmark của app là thứ hạng **trước** tái xếp hạng (như notebook). Bảng trên là phép đo bổ sung.

## 4. Hạn chế

- **Kỹ năng chỉ đến từ khóa đã học trong hệ thống.** Người đã có kỹ năng từ nơi khác vẫn bị chặn ở các khóa cần kỹ năng đó cho đến khi học một khóa dạy nó. Muốn nới, đổi `PREREQ_MIN_COVERAGE` (ví dụ 0,5); không cần sửa mã.
- **`yeu_cau_dau_vao` nguồn `text` được trích tự động** từ đoạn văn yêu cầu đầu vào của Coursera, nên có thể dư kỹ năng. Đây là nguồn khiến luật kỹ năng chặn nhiều nhất (xem §3).
- **Thứ tự cấp độ dựa trên nhãn Coursera** của từng khóa. Trình độ người học được suy ra từ cấp độ cao nhất đã học, không đo năng lực thực.
- **Số liệu nDCG / HR trong bảng kết quả của app** (trang Benchmark) đo **trước** tái xếp hạng, giống notebook. Tác động của luật được đo riêng ở §3.
