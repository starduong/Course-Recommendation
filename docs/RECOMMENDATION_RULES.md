# Luật lọc sau mô hình

Mô hình chấm điểm **mọi** khóa chưa học. Sau đó engine duyệt các khóa theo điểm giảm dần và loại những khóa người học chưa đủ điều kiện học. Đây là luật sư phạm cố định, **không phải tham số học từ dữ liệu**.

> **Mã nguồn:** `backend/recsys/hybrid/engine.py` (`gate`, `covered_skills`, `recommend`); hằng số `PREREQ_MIN_COVERAGE` ở cuối `backend/recsys/hybrid/config.py`.
> **Test:** `test_rerank_rules_hold`, `test_chain_gate_and_next_step`, `test_chain_course_still_needs_entry_skills`, `test_skill_gate`, `test_hidden_course_excluded_everywhere` (`backend/tests`).

## 1. Nguyên tắc: chỉ loại, không đổi thứ tự

- Luật chỉ **loại** khóa không đủ điều kiện. Các khóa còn lại giữ nguyên thứ tự điểm; k khóa đầu tiên là Top-k.
- Vì vậy ở mọi chế độ, khóa #1 có điểm cao nhất trong các khóa đủ điều kiện, #2 cao thứ hai, v.v. Câu *Xếp hạng* trong panel *Why this course* dựa vào tính chất này ([WHY_THIS_COURSE.md](WHY_THIS_COURSE.md) §11).
- Khi hai khóa bằng điểm, khóa có nhiều lượt học hơn đứng trước.

## 2. Thứ tự áp luật

```
điểm của chế độ (mọi khóa chưa học) → sắp giảm dần → duyệt từ trên xuống:
    khóa đang ẩn?                                   → loại (hidden)
    khóa thứ n > 1 của chuỗi, chưa học khóa n − 1?  → loại (chain)
    kỹ năng hiện có không phủ đủ yêu cầu đầu vào?    → loại (skills)   — áp cả với khóa trong chuỗi
    trùng tên với khóa đã chọn?                     → loại (duplicate)
  → dừng khi đã đủ k khóa
```

Khóa đã học bị bỏ ngay từ bước sắp xếp, không tính là "bị loại".

## 3. Các luật

### 3.1 Khóa bị ẩn

Admin ẩn khóa bằng `PATCH /api/admin/courses/{id}` (`courses.is_active = false`). Engine đọc danh sách khóa ẩn ở mỗi request, nên khóa ẩn biến mất khỏi gợi ý ngay, không cần nạp lại mô hình.

### 3.2 Chuỗi khóa học

- Danh mục có **14 chuỗi** gồm **82 khóa** (nhánh `main`, 4.114 khóa: 280 chuỗi / 1.184 khóa); thứ tự trong mỗi chuỗi liên tục từ 1 đến n.
- **Luật:** khóa thứ n > 1 chỉ được gợi ý khi người học **đã học khóa thứ n − 1** của cùng chuỗi.
- Luật áp cho mọi khóa giữa chuỗi, không phụ thuộc nguồn thông tin tiên quyết (`prerequisite_source`).
- Panel *Why this course* có câu *Chuỗi khóa học* cho khóa kế tiếp trong chuỗi mà người học đang theo.

### 3.3 Kỹ năng đầu vào

- **Kỹ năng hiện có** = hợp các kỹ năng đạt được (`skills_text`) của mọi khóa `completed`. Đây cũng là mục *Knowledge & Skills* trên trang hồ sơ. Người học không tự khai báo kỹ năng.
- **Yêu cầu của khóa** = `required_skills_text`. 175 / 278 khóa có yêu cầu; 103 khóa không yêu cầu gì (nhánh `main`: 2.207 / 4.114 khóa có yêu cầu).
- **Luật:** khóa chỉ được gợi ý khi kỹ năng hiện có phủ ít nhất `PREREQ_MIN_COVERAGE` số kỹ năng yêu cầu. Mặc định **1,0** (đủ tất cả). So khớp không phân biệt hoa thường và khoảng trắng.
- **Khóa trong chuỗi phải qua cả luật này.** Đã học khóa liền trước chưa đủ; khóa vẫn bị loại nếu thiếu kỹ năng đầu vào.
- **Người chưa học khóa nào** không có kỹ năng, nên chỉ nhận khóa không yêu cầu đầu vào. Đây là hành vi mong muốn: bắt đầu từ khóa nhập môn.

### 3.4 Trùng tên

Hai khóa khác nhau có cùng tên (sau khi chuẩn hóa) thì chỉ giữ khóa điểm cao hơn.

### 3.5 Tài khoản trống

Tài khoản chưa có lịch sử lẫn hồ sơ không có tín hiệu cá nhân: mọi điểm bằng 0 và danh sách xếp theo số lượt học giảm dần. Luật 3.1–3.4 vẫn áp dụng.

## 4. Dữ liệu trả về

`GET /api/recommendations` cho biết tác động của luật:

| Trường | Ý nghĩa |
|---|---|
| `rerank.blocked` | Số khóa bị loại theo từng lý do (`hidden`, `chain`, `skills`, `duplicate`) trước khi đủ k khóa |
| `rerank.n_known_skills` | Số kỹ năng hiện có |
| `items[].position_before_rerank` | Vị trí của khóa theo điểm, trước khi lọc |
| `items[].rerank_detail.held_back` | Số khóa điểm cao hơn bị loại, theo lý do |
| `items[].missing_prerequisite_skills` | Kỹ năng yêu cầu còn thiếu (rỗng với khóa được chọn) |

Tab **Compare** hiển thị bảng *λ formula · z-score blend*: khóa bị loại hiện mờ và gạch ngang (di chuột xem lý do), khóa được chọn tô nền và mang hạng `#r`.

## 5. Luật khắt khe đến đâu

Đo trên 20.541 người của tập test (21/12/2026): lịch sử = lượt `train` + `val`, đáp án = khóa họ **thực sự** học tiếp (lượt `test`), kiểm tra đáp án có qua được luật không.

| Kết quả với khóa đáp án | Số người | Tỉ lệ |
|---|---:|---:|
| Qua mọi luật | 10.132 | 49,3% |
| Bị loại: chưa học khóa liền trước trong chuỗi | 3.353 | 16,3% |
| Bị loại: chưa đủ kỹ năng đầu vào | 7.056 | 34,4% |

**Đọc kết quả:**

- Trên Coursera / Udemy không có gì bắt học đúng thứ tự, nên nhiều người học khóa 3 trước khóa 1, hoặc học khóa cần kỹ năng họ chưa từng học **trên nền tảng**. Luật cố ý không gợi ý các khóa đó: hệ thống ưu tiên lộ trình đúng thứ tự hơn là bắt chước hành vi "nhảy cóc".
- Luật kỹ năng chặn nhiều nhất. Nguyên nhân chính: kỹ năng chỉ đến từ khóa đã học trong hệ thống, và yêu cầu đầu vào nguồn `text` được trích tự động từ đoạn văn mô tả nên có thể dư kỹ năng.
- Số liệu nDCG / HR trong [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) đo thứ hạng **trước** khi lọc, giống notebook, nên không bị ảnh hưởng bởi bảng trên.

## 6. Điều chỉnh

| Muốn | Cách làm |
|---|---|
| Nới luật kỹ năng | Đặt `PREREQ_MIN_COVERAGE` thấp hơn, ví dụ 0,5 (đủ một nửa kỹ năng yêu cầu). Không cần sửa mã khác |
| Tắt luật chuỗi và kỹ năng khi thử nghiệm | `HybridEngine.recommend(..., apply_prereq=False)` (khóa ẩn và trùng tên vẫn bị loại) |
| Đo lại ảnh hưởng của luật trên thứ hạng | `python -m scripts.eval_catalog --tag rules --rules` |

## 7. Các bước đã gỡ

Ngày 13/12/2026 đã gỡ ba bước từng làm thứ hạng hiển thị khác thứ tự điểm:

| Bước | Từng làm gì | Lý do gỡ |
|---|---|---|
| Khóa thay thế | Khóa bị chặn nhường chỗ cho bước kế tiếp của chuỗi hoặc khóa "bắc cầu" dạy kỹ năng còn thiếu | Khóa thay thế có điểm thấp hơn nhưng đứng ở hạng của khóa bị chặn |
| Đa dạng hóa MMR | Đẩy lùi khóa quá giống khóa đã chọn | Hạng #r không còn ứng với điểm |
| Ưu tiên cấp độ | Khóa không vượt trình độ hiện tại đứng trước | Như trên |

Hệ quả: danh sách có thể lặp chủ đề và có thể có khóa Advanced đứng trước khóa Beginner, vì thứ tự chỉ theo điểm.

## 8. Chunk mục tiêu nghề dùng mô tả nghề O\*NET

Luật này nằm ở phía hồ sơ, không phải phía lọc, nhưng ảnh hưởng trực tiếp tới khóa được gợi ý.

- Văn bản của chunk hồ sơ `career` đưa vào BM25 và BGE-M3 là **mô tả nghề O\*NET** (`onet_occupations.description`) của mã nghề đã chọn. Tên nghề chỉ dùng để hiển thị.
  - Ví dụ *Data Scientists*: *"Develop and implement a set of techniques or analytics applications to transform raw data into meaningful information using data-oriented programming languages and visualization software. Apply data mining, data modeling, natural language processing, and machine learning…"*
- **Lý do:** tên nghề chỉ có 1–3 từ, BM25 gần như không có từ để khớp với chunk khóa học, còn BGE-M3 phải đoán nghĩa từ một cụm rất ngắn. Mô tả nghề liệt kê đúng công việc và kỹ năng, cũng là những từ xuất hiện trong kỹ năng, mục tiêu học và mô tả của khóa.
- Tương tự, chunk `field` dùng **định nghĩa ngành CIP 2020**, không dùng tên ngành.
- Văn bản chunk dựng ở **một hàm duy nhất** (`core.profile_chunks`, gọi qua `hybrid_service._chunks_of`) cho cả huấn luyện và phục vụ, nên văn bản lúc học tham số và lúc gợi ý luôn giống nhau.
- Danh mục ngành / nghề và cách tra cứu: [TAXONOMY.md](TAXONOMY.md).
