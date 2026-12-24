# Bài thuyết trình CourseRec AI (10 phút)

> **Nhánh `catalog-278`:** các ví dụ số và số đo trong tài liệu này được đo trên bản **4.114 khóa** (nhánh `main`,
> công thức λ có trần λmax = 0,4). Cách tính không đổi; trên bản 278 khóa (công thức notebook, không trần) các con số
> khác. Số liệu của bản 278 khóa: [CATALOG_278.md](../CATALOG_278.md) và [DEMO.md](../DEMO.md).

> Kịch bản nói trước hội đồng. Có mốc thời gian, nội dung slide, lời nói và thao tác demo.
> Mọi số liệu lấy từ [README](../../README.md), [DEMO.md](../DEMO.md), [DATABASE.md §5](../DATABASE.md) và
> [HYBRID_RECOMMENDER.md](../HYBRID_RECOMMENDER.md). Đó là kết quả chạy thật trên mô hình
> `hybrid-lambda-20261220-213451`.

## Phân bổ thời gian

| # | Phần | Thời điểm | Thời lượng | Số tiếng nói | Slide |
|---:|---|---|---:|---:|---|
| 1 | Mở đầu: bài toán | 0:00 – 0:45 | 45 giây | ≈ 165 | 1 |
| 2 | Kiến trúc và công nghệ | 0:45 – 2:15 | 1 phút 30 | ≈ 205 | 2 – 3 |
| 3 | Engine gợi ý: ba tín hiệu và công thức λ | 2:15 – 4:15 | 2 phút | ≈ 300 | 4 – 5 |
| 4 | Demo trực tiếp | 4:15 – 7:45 | 3 phút 30 | ≈ 335 | (màn hình web) |
| 5 | Kết quả đánh giá và hạn chế | 7:45 – 9:15 | 1 phút 30 | ≈ 185 | 6 |
| 6 | Kết luận | 9:15 – 10:00 | 45 giây | ≈ 115 | 7 |

Lời nói (các đoạn trích dẫn `>`) dài khoảng 1.300 tiếng. Ở tốc độ khoảng 150 tiếng mỗi phút, phần nói mất gần 9
phút; hơn 1 phút còn lại dành cho thao tác demo (đăng ký, chọn hồ sơ, bấm *Completed*). Nếu tập dượt vẫn quá giờ, rút
gọn phần 2 trước: lý do chọn công nghệ có thể để dành cho phần hỏi đáp.

## Chuẩn bị trước giờ trình bày

1. Chạy `run.bat` và đợi góc trái dưới hiện **AI engine ready**.
2. Chuẩn bị một email **chưa từng đăng ký**, ví dụ `demo.hoidong.<ngày>@example.com`. Tài khoản phải mới thì màn hình
   đầu mới đúng là cold start.
3. Mở sẵn 3 tab:
   - trang *Sign up*;
   - trang chi tiết khóa *Tools for Data Science*;
   - trang **Recommendations** của tài khoản demo *learner217905228* (Data Science), dùng làm dự phòng.
4. Tập dượt một lần trên một tài khoản thử, rồi **xóa tài khoản thử**. Mỗi lần bấm *Completed* đều cộng thêm một lượt
   học vào dữ liệu Markov, nên số liệu có thể lệch nhẹ so với tài liệu.

---

## Phần 1. Mở đầu: bài toán (0:00 – 0:45)

**Slide 1:** tên đề tài *CourseRec AI – Hệ thống gợi ý khóa học cá nhân hóa*, họ tên, giảng viên hướng dẫn.

> Kính thưa hội đồng, em là [họ tên]. Em xin trình bày đồ án **CourseRec AI**, một hệ thống gợi ý khóa học cá nhân
> hóa.
>
> Hãy hình dung một sinh viên ngành Khoa học dữ liệu, muốn trở thành Data Scientist, vừa học xong một khóa trên
> Coursera. Trước mặt bạn ấy là hàng nghìn khóa, riêng hệ thống của em có 4.114 khóa. Câu hỏi rất thực tế là: *khóa
> tiếp theo nên học là gì?* Các trang học trực tuyến thường gợi ý khóa phổ biến nhất, giống nhau cho mọi người. Nhiều
> khi đó là khóa giữa một chuỗi mà người học chưa đủ nền, và trang cũng không nói vì sao lại gợi ý khóa đó.
>
> Đồ án của em giải quyết ba việc. Một, gợi ý theo **hồ sơ và lịch sử học** của từng người. Hai, **không gợi ý khóa
> mà người học chưa đủ điều kiện**. Ba, **giải thích từng gợi ý** bằng số liệu thật.

---

## Phần 2. Kiến trúc và công nghệ (0:45 – 2:15)

**Slide 2:** sơ đồ ba lớp (lấy từ [ARCHITECTURE.md](../ARCHITECTURE.md)).

```
React + TypeScript (Vite)  ──REST + JWT──▶  FastAPI + engine gợi ý  ──▶  PostgreSQL 17 + pgvector
```

**Slide 3:** bảng công nghệ, mỗi dòng một lý do.

| Lớp | Công nghệ | Lý do chọn |
|---|---|---|
| Giao diện | React 18, TypeScript, Vite, TanStack Query | Bắt lỗi kiểu khi biên dịch; dữ liệu tự tải lại sau mỗi thao tác |
| Backend | FastAPI, Pydantic, SQLAlchemy, JWT | Cùng ngôn ngữ Python với mô hình; kiểm tra đầu vào; tự sinh OpenAPI |
| CSDL | PostgreSQL 17 + pgvector | Vector nằm cạnh dữ liệu nghiệp vụ, chung giao dịch |
| Mô hình | BGE-M3, BM25, XGBoost, Markov | Ngữ nghĩa, từ khóa, cách gộp học được, hành vi |

> Hệ thống có ba lớp.
>
> **Giao diện** viết bằng React và TypeScript, đóng gói bằng Vite. TanStack Query lo việc gọi API và lưu đệm: khi
> người học bấm *Completed*, danh sách gợi ý tự tải lại.
>
> **Backend** dùng FastAPI. Toàn bộ phần học máy viết bằng Python, nên API và mô hình chạy chung một tiến trình.
> Pydantic kiểm tra dữ liệu gửi lên, ví dụ sai tên chế độ gợi ý thì trả lỗi 422 ngay.
>
> **Cơ sở dữ liệu** là PostgreSQL 17 với pgvector. Mỗi khóa học được cắt thành 6 phần: tên, mô tả, kỹ năng đạt được,
> mục tiêu học tập, v.v. Mỗi phần lưu hai vector. Một là vector ngữ nghĩa 1.024 chiều của BGE-M3. Hai là vector thưa
> BM25 hơn 210 nghìn chiều, mỗi chiều là một từ. Tổng cộng khoảng 39 nghìn vector.
>
> Vì vector nào cũng gắn với một khóa học và một phiên bản mô hình, em đặt chúng ngay trong PostgreSQL thay vì thêm một
> cơ sở dữ liệu vector riêng. Xuất bản mô hình mới nằm trong **một giao dịch**, nên dữ liệu và mô hình không bao giờ
> lệch nhau. Khi danh mục lớn lên, pgvector có sẵn chỉ mục HNSW.

---

## Phần 3. Engine gợi ý: ba tín hiệu và công thức λ (2:15 – 4:15)

**Slide 4:** ba tín hiệu, mỗi tín hiệu một ví dụ.

| Tín hiệu | So cái gì | Ví dụ thật |
|---|---|---|
| **BM25** (từ khóa) | Từ trùng nhau | Tên *Excel Skills for Business: Advanced* và *Microsoft SQL for Beginners*: không chung từ nào → BM25 = 0 |
| **BGE-M3** (ngữ nghĩa) | Nghĩa gần nhau | Cùng cặp đó: cosine 0,659, vì cả hai là công cụ xử lý dữ liệu. *The Science of Success*: chỉ 0,394 |
| **Markov** (hành vi) | Ai học xong A thì học tiếp gì | Sau *Tools for Data Science*: 725 / 1.629 lượt học tiếp (45%) chọn *Data Science Methodology* |

**Slide 5:** công thức và đồ thị λ theo n_u.

```
điểm = λ · z_Markov + (1 − λ) · [ 0,5 · z_BGE-M3 + 0,5 · z_BM25 ]
λ    = 0,4 · n_u / (n_u + 50)
```

> Phần lõi là engine gợi ý lai, kết hợp ba tín hiệu.
>
> Tín hiệu thứ nhất là **BM25**, so khớp từ khóa. Mô tả nghề Data Scientist theo O\*NET có các từ *machine learning*,
> *data mining*, *visualization*; khóa nào chứa đúng các từ này được điểm cao. Nhưng BM25 không hiểu nghĩa: tên khóa
> *Excel Skills for Business* và *Microsoft SQL for Beginners* không chung từ nào, nên điểm bằng 0.
>
> Tín hiệu thứ hai là **BGE-M3**, so khớp ngữ nghĩa, bù đúng điểm yếu đó. Cùng cặp tên trên có cosine 0,659, vì cả hai
> là công cụ xử lý dữ liệu, còn *The Science of Success* chỉ được 0,394.
>
> Tín hiệu thứ ba là **hành vi**: chuỗi Markov bậc một, đếm từ 359 nghìn lượt học thật của 78 nghìn người. Sau *Tools
> for Data Science* có 1.629 lượt học tiếp, trong đó 45% chọn *Data Science Methodology*.
>
> Với nội dung, em so **từng phần**: 6 phần của khóa ứng viên với 6 phần của khóa đã học và 3 phần hồ sơ, được 54 ô
> tương đồng. **XGBoost** học cách gộp 54 ô thành một điểm.
>
> Ba điểm được chuẩn hóa z-score theo từng người rồi trộn bằng **công thức λ**. Người mới chưa học gì thì λ bằng 0,
> chỉ dùng nội dung. Lịch sử càng nhiều thì λ càng tăng, nhưng bị chặn ở 0,4 để hồ sơ luôn giữ ít nhất 60% trọng số.
> Trần này được chọn trên tập validation. Không có trần thì λ trung vị lên tới 0,91 và Markov gần như quyết định tất
> cả.
>
> Cuối cùng, bộ lọc chỉ **loại** khóa đã học, khóa chưa học khóa trước trong chuỗi và khóa thiếu kỹ năng đầu vào. Các
> khóa còn lại giữ nguyên thứ tự điểm.

---

## Phần 4. Demo trực tiếp (4:15 – 7:45)

Ba bước trên **một tài khoản mới**. So với [DEMO.md Phần 1](../DEMO.md#phần-1--người-dùng-mới-hồ-sơ-được-bổ-sung-dần-từng-bước),
bước 2–4 được gộp thành một lần lưu hồ sơ cho kịp thời gian. Kết quả giống bước 4 của DEMO.md, vì engine tất định.

### Bước A – Cold start (khoảng 45 giây)

**Thao tác:** *Sign up*, nhập họ tên, email mới và mật khẩu, bấm *Create account*. Không điền hồ sơ, bấm sang
**Recommendations**.

**Màn hình:** nhãn **Cold start**. #1 là *Python for Data Science, AI & Development* (2.650 lượt học).

> Em đăng ký một tài khoản mới. Chưa biết gì về người dùng, hệ thống gắn nhãn Cold start và xếp theo số lượt học:
> số 1 là *Python for Data Science* với 2.650 lượt. Nhưng có 6 khóa còn đông người học hơn, ví dụ *The Bits and Bytes
> of Computer Networking* với 3.197 lượt. Đó là khóa thứ 2 của chuỗi Google IT Support, người mới chưa học khóa 1 nên
> bị loại.

### Bước B – Khai báo hồ sơ (khoảng 1 phút)

**Thao tác:** **User Profile**:
- *Field of Study* chọn **Data Science, General** (CIP 30.7001);
- *Career Goal* chọn **Data Scientists**;
- *Interests* chọn **Machine Learning** và **Data Analysis**.

Bấm *Save*, rồi vào **Recommendations**. Mở **Why this course** ở khóa *Social Media Data Analytics*.

**Màn hình:**
- #1 *Data Analytics Foundations* (3,30);
- Top-10 gồm phân tích dữ liệu, trực quan hóa, Machine Learning, Power BI;
- Why ghi: mục tiêu nghề "rất sát – hạng 6/4.114", cùng các từ khóa chung.

> Bây giờ em khai hồ sơ. Ngành chọn theo mã chuẩn CIP 2020, nghề chọn theo danh mục O\*NET, và hai sở thích. Danh
> sách đổi toàn bộ: phân tích dữ liệu, trực quan hóa, Machine Learning, Power BI. Ở đây λ vẫn bằng 0, vì tài khoản chưa
> học khóa nào.
>
> Em mở *Why this course* của khóa *Social Media Data Analytics*. Hệ thống ghi: mục tiêu nghề rất sát, đứng **hạng 6
> trên 4.114 khóa**, với các từ khóa chung *analytics, data, unstructured, mining*. Câu này không do mô hình ngôn ngữ
> viết ra. Nó lấy thẳng từ phép tính xếp hạng, nên con số nào cũng kiểm chứng được.

### Bước C – Học xong một khóa (khoảng 1 phút 45)

**Thao tác:**
1. Mở trang khóa *Tools for Data Science* và bấm **Completed**.
2. Vào **Recommendations** và mở Why của khóa #1.
3. Chuyển sang tab **Compare** và chỉ vào bảng *λ formula · z-score blend*.

**Màn hình:**

| # | Khóa | Điểm | Vì sao |
|---|---|---:|---|
| 1 | Data Science Methodology | 25,09 | 725 / 1.629 lượt học tiếp (45%) |
| 4 | Data Analysis with Python | 3,37 | Vừa đủ kỹ năng đầu vào Python Programming, Jupyter |
| 8 | Introduction to Data Science in Python | 1,80 | Chỉ 1 lượt chuyển tiếp, vào nhờ khớp nghề |

> Cuối cùng, em vào trang khóa *Tools for Data Science* và bấm Completed. Trên hệ thống có 1.629 lượt học tiếp sau khóa
> này. Vậy λ bằng 0,4 nhân 1.629 chia 1.679, xấp xỉ **0,388**.
>
> Danh sách chuyển sang "bước tiếp theo". Số 1 là *Data Science Methodology*, vì 45% người học tiếp đã chọn nó. Ở tab
> Compare, bảng phân rã cho thấy đúng phép tính: 0,388 nhân 59,02, cộng 0,306 nhân 3,23, cộng 0,306 nhân 3,91, bằng
> **25,09**.
>
> Thêm hai điểm. *Data Analysis with Python* giờ mới xuất hiện, vì nó yêu cầu Python Programming và Jupyter, kỹ năng
> người học vừa có từ khóa vừa xong. Và ở cuối danh sách, **hồ sơ quyết định**: *Introduction to Data Science in
> Python* chỉ có 1 lượt chuyển tiếp nhưng vẫn vào Top-10 nhờ khớp nghề Data Scientist. Đó là tác dụng của trần λ.

**Nếu demo lỗi** (mạng, engine chưa sẵn sàng): chuyển sang tab dự phòng *learner217905228*. Người này đã học 9 khóa của
chương trình IBM Data Science; #1 là *Applied Data Science Capstone* (21,22) và người học có đủ 6/6 kỹ năng đầu vào.
Ẩn khóa cuối cùng đã học thì hệ thống xếp đúng khóa đó ở #1.

---

## Phần 5. Kết quả đánh giá và hạn chế (7:45 – 9:15)

**Slide 6:** bảng kết quả (tập test, leave-last-out, 20.544 người học, 278 khóa).

| Phương pháp | nDCG@10 | HR@10 | MRR |
|---|---:|---:|---:|
| **Hybrid λ** (λmax = 0,4) | **0,5548** | 0,6942 | **0,5200** |
| Markov bậc 1 | 0,5392 | 0,6877 | 0,5012 |
| BGE-M3 · 54 ô · XGBoost | 0,5010 | 0,6368 | 0,4683 |
| BM25 · 54 ô · XGBoost | 0,5007 | 0,6319 | 0,4692 |
| MostPop | 0,0875 | 0,1703 | 0,0815 |

> Để đánh giá, em dùng giao thức leave-last-out trên 20.544 người học và 278 khóa: giấu khóa cuối cùng của mỗi người
> và xem hệ thống xếp nó cao đến đâu. Tham số chọn trên tập validation, chỉ báo cáo trên tập test.
>
> Hybrid λ đạt nDCG@10 là **0,5548**, cao hơn Markov riêng lẻ (0,5392), BGE-M3 (0,5010), BM25 (0,5007), và gấp hơn 6
> lần gợi ý theo độ phổ biến. Mọi chênh lệch có khoảng tin cậy bootstrap 95% không chứa 0.
>
> Về phần mềm, 101 test pytest kiểm tra cả engine lẫn API chạy thật trên PostgreSQL. Ví dụ, một test bảo đảm lịch sử
> gốc của bộ dữ liệu không xóa được, chỉ đánh dấu Not Learned.
>
> Em xin nói rõ ba hạn chế. Một, mô hình lai mới được đo trên 278 khóa, còn 4.114 khóa trên web chưa có số đo riêng.
> Hai, trần λ làm nDCG và MRR tăng nhưng HR@10 giảm nhẹ, từ 0,7004 xuống 0,6942. Ba, 57.968 người học bổ sung chỉ có
> lịch sử, không có hồ sơ; em để trống chứ không suy diễn.

---

## Phần 6. Kết luận (9:15 – 10:00)

**Slide 7:** ba ý chính và hướng phát triển.

> Tóm lại, CourseRec AI kết hợp từ khóa bằng BM25, ngữ nghĩa bằng BGE-M3 và hành vi bằng Markov. Công thức λ tự cân
> bằng theo lượng dữ liệu của từng người. Hệ thống chỉ gợi ý khóa người học đủ điều kiện, mọi lời giải thích lấy từ
> chính phép tính, và toàn bộ chạy trên một cơ sở dữ liệu PostgreSQL duy nhất.
>
> Hướng phát triển gồm ba việc: đánh giá mô hình trên toàn bộ 4.114 khóa, thu thập thêm dữ liệu hồ sơ, và bật chỉ mục
> HNSW khi danh mục lớn hơn.
>
> Em xin cảm ơn hội đồng đã lắng nghe, và em rất mong nhận được câu hỏi và góp ý.

---

## Phụ lục: câu hỏi hội đồng có thể đặt

Không tính vào 10 phút. Trả lời ngắn, mỗi câu dưới 30 giây.

| Câu hỏi | Ý trả lời |
|---|---|
| Vì sao không dùng CSDL vector chuyên dụng (Milvus, Qdrant…)? | Vector luôn gắn với khóa học và phiên bản mô hình. Cần nhất quán và giao dịch hơn là tốc độ. 39 nghìn vector chưa cần hạ tầng riêng ([TECH_STACK.md §4](../TECH_STACK.md)) |
| Vì sao có cả BM25 lẫn BGE-M3? | Mỗi bên bù cho bên kia: BM25 chính xác khi trùng từ, BGE-M3 hiểu nghĩa khi khác từ. Riêng lẻ mỗi bên nDCG@10 khoảng 0,50. Trộn với nhau và với Markov được 0,5548 |
| Câu "Why" có dùng ChatGPT / LLM không? | Không. Mọi câu sinh từ số liệu của phép xếp hạng (hạng, cosine, số lượt chuyển tiếp, kỹ năng), nên kiểm chứng được ([WHY_THIS_COURSE.md](../WHY_THIS_COURSE.md)) |
| μ = 50, β = 0,5, λmax = 0,4 lấy ở đâu? | Chọn trên tập validation trong notebook, rồi mới báo cáo trên test |
| Thêm 1 khóa mà danh sách đổi gần hết? | Khóa đó có 1.629 lượt chuyển tiếp nên λ = 0,388 và z_Markov rất lớn. Nếu học khóa ít dữ liệu, λ nhỏ và hồ sơ chiếm ưu thế |
| Not Learned khác xóa thế nào? | Not Learned giữ bản ghi để truy vết nhưng loại khỏi mọi tính toán. Chỉ bản ghi tạo trên web mới xóa được; xóa bản ghi gốc thì API trả 409 |
| Người dùng mới hoàn toàn được gợi ý gì? | Điểm cá nhân bằng 0, nên xếp theo số lượt học, sau khi đã loại khóa chưa đủ điều kiện |
