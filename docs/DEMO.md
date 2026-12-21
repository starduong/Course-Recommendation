# Kịch bản demo trước hội đồng

> Cập nhật 20/12/2026 · phiên bản mô hình `hybrid-lambda-20261220-213451` (công thức λ có trần λmax = 0,4) · danh mục 4.114 khóa · **78.512 người học,
> 359.642 lượt học thật** (đã nạp đủ `data_cf_4114`, xem mục “Dữ liệu người học trên web”).
> Mọi danh sách và câu giải thích dưới đây là **kết quả chạy thật** trên hệ thống (API `/api/recommendations`, Top-10,
> chế độ Hybrid). Engine là tất định: cùng hồ sơ + cùng lịch sử → cùng danh sách, nên khi demo sẽ ra đúng như tài liệu
> (trừ khi dữ liệu tương tác trong DB thay đổi – mỗi tài khoản thử bấm *Completed* đều cộng thêm lượt học, nên xóa tài
> khoản thử sau khi tập dượt).

## Công thức cần nhớ khi giải thích

```
Điểm Hybrid = λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25        β = 0,5
λ = λmax · n_u / (n_u + μ)                                                μ = 50, λmax = 0,4
```

- **z** = điểm chuẩn hóa z-score trên các khóa chưa học (0 = mức trung bình).
- **n_u** = số lượt chuyển tiếp (khóa A → khóa B) trên hệ thống xuất phát từ các khóa người dùng đã học.
  Chưa học khóa nào → n_u = 0 → λ = 0 → chỉ dùng nội dung (BGE-M3 + BM25, mỗi bên 0,5).
- **λmax = 0,4** là trần: dù lịch sử có hàng nghìn lượt chuyển tiếp, Markov chiếm tối đa 40% trọng số, nội dung + hồ sơ
  luôn giữ ít nhất 60%. Chọn trên tập validation (cùng giao thức với μ, β); trên test nDCG@10 tăng 0,5507 → 0,5548 so với
  công thức không trần (λ trung vị khi đó 0,91 – Markov gần như quyết định hết).
- **BGE-M3** (ngữ nghĩa) và **BM25** (từ khóa) so khớp 3 phần hồ sơ (ngành, sở thích, mục tiêu nghề) với các phần của khóa
  học (tên, mô tả, kỹ năng đạt được, mục tiêu học tập…), gộp 54 ô bằng XGBoost.
- Sau khi xếp điểm, hệ thống **chỉ loại** khóa không đủ điều kiện (đã học, chưa học khóa trước trong chuỗi, thiếu kỹ năng
  đầu vào); các khóa còn lại giữ đúng thứ tự điểm.

## Vì sao web dùng 4.114 khóa mà không chỉ 278 khóa đã thực nghiệm

**Câu trả lời ngắn khi nói:** *278 khóa là tập dùng để **đánh giá** mô hình (cần lượt học dày để đo nDCG/HR công bằng);
4.114 khóa là danh mục để **phục vụ** người dùng thật. Mô hình không bị gắn vào 278 khóa cụ thể nên áp dụng được cho cả
danh mục mà không cần huấn luyện lại; còn nếu web chỉ có 278 khóa thì phần lớn ngành nghề sẽ gần như không có khóa nào
để gợi ý.*

| | 278 khóa (`data_Final_can_bang`) | 4.114 khóa (danh mục web) |
|---|---|---|
| Vai trò | Thực nghiệm, đánh giá (notebook `BaoCao54_Final_can_bang.ipynb`) | Phục vụ người dùng trên web |
| Thành phần | 178 Coursera + 100 Udemy | 278 khóa thực nghiệm + 3.836 khóa Coursera tiếng Anh phổ biến nhất (mỗi khóa ≥ 21 review, phủ 97% review tiếng Anh) |
| Lượt học | 97.719 lượt / 20.544 người (train/val/test) | **359.642 lượt thật / 78.512 người** → **4.095/4.114 khóa** có người học, 198.372 lượt trên 3.836 khóa mở rộng |
| Chuỗi khóa học (chứng chỉ) | 14 | 280 |

### Dữ liệu người học trên web (từ 20/12/2026)

Lượt học trên web lấy từ **review Coursera thật** (`data/coursera/raw/reviews.jsonl`, mỗi review = một lượt học, như giả
định của thực nghiệm), giữ người học có ≥ 3 khóa trên danh mục – đúng bộ `data_cf_4114` đã dùng cho thực nghiệm CF trên
Kaggle. Nạp bằng `python -m scripts.migrate_cf_users apply`.

| Nhóm người học | Số người | Lượt học | Hồ sơ (ngành / nghề / sở thích) | Phần dữ liệu |
|---|---:|---:|---|---|
| Người học của bộ đánh giá (`data_Final_can_bang`) | 20.544 | 119.133 | Có sẵn (một phần) | `train` / `val` / `test` trên 278 khóa (giữ nguyên) + `cf` trên khóa mở rộng |
| Người học bổ sung (review Coursera) | 57.968 | 240.508 | **Để trống** – dữ liệu gốc không có | `cf` |
| **Tổng người học dataset** | **78.512** | **359.641** | | |

(Bảng `interactions` có 359.642 dòng: thêm 1 lượt của tài khoản đăng ký trên web.)

- Người học bổ sung là người “chỉ có lịch sử học”: hệ thống gợi ý cho họ bằng Markov + nội dung các khóa đã học. Không bịa
  ngành / nghề / sở thích cho họ (bộ cũ lấy hai cột này bằng LLM từ nội dung review).
- `train` / `val` / `test` của 20.544 người cũ **không đổi** → mọi số đo trong báo cáo (đo trên 278 khóa) giữ nguyên.
- Lượt học theo nhóm khóa: 278 khóa thực nghiệm 161.270 lượt · 3.836 khóa mở rộng 198.372 lượt (trước đó chỉ 21.413).
- Markov đếm được **281.126 lượt chuyển tiếp**, **4.045 khóa** có ít nhất một lượt “học tiếp”; độ phủ dữ liệu của các khóa
  mở rộng tăng ~9 lần, nên rất nhiều khóa ngoài 278 giờ có bằng chứng “người đi trước đã học tiếp” thật.

**1. 278 khóa quá hẹp cho một hệ thống gợi ý thật.** Số khóa theo chủ đề (cùng cách gắn nhãn lĩnh vực):

| Chủ đề | 278 khóa | 4.114 khóa |
|---|---|---|
| Patient Care (chăm sóc bệnh nhân) | 1 | 69 |
| Public Health (y tế công cộng) | 1 | 123 |
| Finance (tài chính) | 3 | 217 |
| Law (luật) | 3 | 61 |
| Economics (kinh tế) | 4 | 62 |
| Marketing | 12 | 197 |
| Machine Learning | 20 | 287 |
| Data Analysis | 39 | 472 |

Người dùng chọn ngành trong 2.143 mã CIP 2020 và nghề trong 1.016 nghề O*NET. Với 278 khóa, một người học Điều dưỡng
chỉ có 1 khóa Patient Care; Top-10 gần như toàn khóa không liên quan, dù mô hình đúng đến đâu.

**2. Mô hình không phụ thuộc vào danh sách khóa cụ thể, nên mở rộng được mà không huấn luyện lại.**

- **BGE-M3 và BM25** tính từ văn bản của khóa (tên, mô tả, kỹ năng, mục tiêu học tập…). Khóa nào có mô tả là tính được
  điểm, không cần ai đã học khóa đó.
- **XGBoost** học cách gộp 54 ô *(phần hồ sơ / lịch sử × phần của khóa)*. Đặc trưng là độ tương đồng, không phải mã khóa,
  nên bộ trọng số học trên 278 khóa áp dụng được cho khóa mới. Khi mở rộng chỉ tính lại từ điển BM25 và vector BGE-M3 cho
  khóa mới; μ = 50, β = 0,5, λmax = 0,4 và trọng số XGBoost giữ nguyên.
- **Markov** đếm trực tiếp từ bảng lượt học trong DB (359.642 lượt thật, 281.126 lượt chuyển tiếp): 4.095 khóa có người
  học. 19 khóa chưa ai học vẫn được gợi ý nhờ phần nội dung; khi người dùng web học chúng, Markov tự có dữ liệu.

**3. Kịch bản demo cho thấy rõ lợi ích.** Ở Phần 1, khi chỉ có hồ sơ (bước 2–4), **9–10/10 khóa được gợi ý nằm ngoài 278
khóa** (Data Analytics Foundations, Social Media Data Analytics, Power BI Fundamentals…). Ở bước 5, khi có lịch sử, 9/10
khóa thuộc 278 khóa (lộ trình IBM Data Science, nơi có nhiều lượt học nhất) và 1 khóa mở rộng (*Python Project for Data
Science*). Thử với các hồ sơ Tài chính, Marketing, Điều dưỡng thì 10/10 khóa gợi ý từ hồ sơ đều là khóa ngoài 278.

**4. Giới hạn cần nói trung thực.**

- Số liệu nDCG@10 / HR@10 của mô hình lai trong báo cáo đo trên **278 khóa** theo đúng giao thức notebook. Trên đủ 4.114
  khóa mới đo phần **lọc cộng tác** (notebook Kaggle trên `data_cf_4114`: Markov nDCG@10 = 0,350); mô hình lai đầy đủ
  **chưa đo** trên 4.114 khóa vì 57.968 người học bổ sung không có hồ sơ để đánh giá thành phần nội dung.
- XGBoost học trên 278 khóa rồi phục vụ 4.114 khóa: giả định là quan hệ “độ tương đồng → mức phù hợp” giữ nguyên khi đổi
  danh mục.
- Chi tiết kỹ thuật: [DATABASE.md](DATABASE.md) §7 (nguồn dữ liệu), [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §6 (phục vụ 4.114 khóa).

## Chuẩn bị

1. Tắt backend/frontend đang chạy (nếu có) rồi nhấp đúp `run.bat`, đợi góc trái dưới hiện **AI engine ready**. Phải khởi
   động lại sau mỗi lần sửa mã backend; kiểm tra nhanh: `http://127.0.0.1:8000/api/recommendations/presets` chỉ còn 4
   chế độ `hybrid, markov, lexical, semantic`.
2. Chuẩn bị **một email chưa từng đăng ký** (ví dụ `demo.hoidong.<ngày>@example.com`). Tài khoản phải mới hoàn toàn thì
   bước 1 mới đúng là cold start.
3. Mở sẵn 2 tab: tab demo và tab trang **Recommendations** của 1 trong 3 tài khoản ở Phần 2 (dự phòng; đăng nhập bằng
   khung *Demo accounts* bên phải trang Log in).

---

## Phần 1 – Người dùng mới: hồ sơ được bổ sung dần từng bước

Hồ sơ dùng xuyên suốt (đã chạy thử nhiều phương án, đây là phương án cho kết quả mạch lạc nhất, xem mục 1.7):

| Trường | Giá trị chọn trong danh sách |
|---|---|
| Field of Study | **Data Science, General** (CIP 30.7001) |
| Career Goal | **Data Scientists** (O*NET 15-2051.00) |
| Interests | **Machine Learning**, **Data Analysis** |
| Khóa đã học | **Tools for Data Science** (IBM) – bấm *Completed* |

### Bước 1 – Đăng ký tài khoản, chưa khai báo gì

**Thao tác:** *Sign up* → nhập họ tên, email, mật khẩu → *Create account*. Hệ thống chuyển sang **User Profile**; chưa
điền gì, bấm sang **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Lượt học |
|---|---|---|
| 1 | Python for Data Science, AI & Development | 2.650 |
| 2 | Technical Support Fundamentals | 2.077 |
| 3 | Tools for Data Science | 1.788 |
| 4 | Introduction to HTML5 | 1.728 |
| 5 | Crash Course on Python | 1.675 |
| 6 | Introduction to Data Science in Python | 1.626 |
| 7 | The Data Scientist’s Toolbox | 1.555 |
| 8 | What is Data Science? | 1.544 |
| 9 | Foundations of Project Management | 1.508 |
| 10 | Data Science Methodology | 1.408 |

**Giải thích:**

- Trang hiện nhãn **Cold start**. Chưa có hồ sơ và lịch sử nên điểm cá nhân của mọi khóa bằng 0; hệ thống xếp theo
  **số lượt học** trên toàn hệ thống (khóa phổ biến nhất lên đầu). Dưới hạng #N trên thẻ hiển thị số *learners*.
- Danh sách lẫn nhiều lĩnh vực (Data Science, IT Support, Web, Project Management) vì chưa biết gì về người dùng.
- Mở **Why this course** ở khóa #1, đọc câu *Phổ biến*: “Bạn chưa có hồ sơ và lịch sử học nên điểm cá nhân của mọi khóa
  bằng 0; thứ tự theo số lượt học trên hệ thống: khóa này có 2.650 lượt học; cao nhất trong các khóa bạn đủ điều kiện học
  → xếp #1.”
- Nhấn mạnh **“đủ điều kiện học”**: 6 khóa còn nhiều lượt học hơn #1 đều là **khóa giữa chuỗi** nên bị loại – *The Bits
  and Bytes of Computer Networking* (3.197 lượt, khóa 2/5 Google IT Support), *System Administration and IT
  Infrastructure Services* (3.141, khóa 4/5), *Improving Deep Neural Networks* (2.991, khóa 2/5 Deep Learning),
  *Operating Systems and You* (2.777), *Convolutional Neural Networks* (2.759), *Structuring Machine Learning Projects*
  (2.675). Ngay cả khi cold start, hệ thống **không gợi ý khóa giữa chuỗi** cho người chưa học khóa trước. Muốn chỉ tận
  mắt: tab **Compare** → bảng *λ formula · z-score blend*, các khóa này hiện mờ, gạch ngang.
- Khóa #2 có câu *Chuỗi*: “Khóa thứ 1/5 của chuỗi Google IT Support – khóa mở đầu chuỗi, không cần học khóa trước.”

### Bước 2 – Thêm ngành học

**Thao tác:** **User Profile** → *Field of Study* gõ `data science` → chọn **Data Science, General** → *Save* →
**Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 |
|---|---|---|---|---|
| 1 | Discrete Mathematics | 1,64 | 1,84 | 1,44 |
| 2 | Data Analysis with Tableau | 1,63 | 1,81 | 1,44 |
| 3 | AI Workflow: Business Priorities and Data Ingestion | 1,58 | 2,01 | 1,14 |
| 4 | Image and Video Processing: From Mars to Hollywood… | 1,53 | 1,54 | 1,52 |
| 5 | Econometrics: Methods and Applications | 1,53 | 1,46 | 1,60 |
| 6 | Introduction to Probability and Data with R | 1,51 | 1,54 | 1,47 |
| 7 | Analysis of Algorithms | 1,50 | 1,61 | 1,39 |
| 8 | Approximation Algorithms Part I | 1,49 | 1,59 | 1,39 |
| 9 | Algorithmic Toolbox | 1,49 | 1,45 | 1,52 |
| 10 | Global Statistics – Composite Indices for International Comparisons | 1,48 | 1,97 | 0,99 |

**Giải thích:**

- Nhãn Cold start biến mất; λ vẫn = 0 (chưa học khóa nào) nên điểm = 0,5·z_BGE-M3 + 0,5·z_BM25.
- Ngành học được biểu diễn bằng **định nghĩa CIP 2020** của mã 30.7001: *“…analysis of large scale data sources from …
  applied statistics, computer science, … mathematical modeling, … computer algorithms, … statistics…”*. Vì vậy hệ thống
  kéo lên các khóa **toán – thuật toán – thống kê – phân tích dữ liệu**: Discrete Mathematics, Analysis of Algorithms,
  Algorithmic Toolbox, Econometrics, Probability and Data with R, Data Analysis with Tableau.
- Mở **Why this course** ở khóa #1: câu *Ngành học* ghi “khá sát – … gần ngành của bạn hơn 93% số khóa chưa học (hạng
  265/4.114, cosine BGE-M3 0.70); từ khóa chung: mathematics, computer science, mathematical modeling, statistics”.
- **So với bước 1:** thay **toàn bộ 10/10 khóa**; danh sách chuyển từ “phổ biến chung” sang “gần với ngành Data Science”.
  Điểm còn thấp (≈1,5–1,6) và sát nhau vì chỉ có 1 tín hiệu (ngành) và định nghĩa ngành rất rộng → vẫn còn khóa lệch
  như *Image and Video Processing*. Đây là lý do cần thêm mục tiêu nghề.

### Bước 3 – Thêm mục tiêu nghề nghiệp

**Thao tác:** *Career Goal* gõ `data scientist` → chọn **Data Scientists** → *Save* → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 |
|---|---|---|---|---|
| 1 | Machine Learning Foundations for Product Managers | 3,04 | 2,28 | 3,79 |
| 2 | Social Media Data Analytics | 3,02 | 2,54 | 3,50 |
| 3 | Computer Science: Programming with a Purpose | 2,86 | 2,41 | 3,31 |
| 4 | Data Analytics Foundations | 2,79 | 2,16 | 3,42 |
| 5 | Power BI Fundamentals | 2,72 | 2,10 | 3,34 |
| 6 | Data Visualization | 2,60 | 2,00 | 3,20 |
| 7 | Data Science in Stratified Healthcare and Precision Medicine | 2,59 | 1,55 | 3,63 |
| 8 | AI Fundamentals for Non-Data Scientists | 2,56 | 1,55 | 3,56 |
| 9 | Deep Learning for Business | 2,52 | 1,56 | 3,47 |
| 10 | Data Analytics Course with Generative AI | 2,50 | 1,92 | 3,08 |

**Giải thích:**

- Mục tiêu nghề được biểu diễn bằng **mô tả nghề O*NET** của *Data Scientists*: *“…transform raw data into meaningful
  information using data-oriented programming languages and **visualization** software. Apply **data mining**, data
  modeling, **natural language processing**, and **machine learning** to extract and analyze information from large
  structured and **unstructured** data sets…”*.
- Các từ khóa này khớp trực tiếp với khóa học → **BM25 tăng mạnh** (z ≈ 3,1–3,8) và trở thành tín hiệu dẫn dắt; danh
  sách tập trung vào **phân tích dữ liệu, trực quan hóa, Machine Learning/AI**.
- Why của khóa #2 *Social Media Data Analytics*: Ngành “rất sát – hạng 18/4.114”, Mục tiêu nghề “rất sát – **hạng
  6/4.114**, cosine 0.76; từ khóa chung: analytics, data, unstructured, mining”.
- Why của khóa #1 có thêm câu *Chuỗi*: “Khóa thứ 1/3 của chuỗi AI Product Management – khóa mở đầu chuỗi”.
- **So với bước 2:** lại thay **10/10 khóa**; **điểm tăng gần gấp đôi** (1,6 → 3,0) vì hai tín hiệu hồ sơ (ngành + nghề)
  cùng chỉ về một hướng. Các khóa toán/thuật toán thuần túy rơi khỏi Top-10, thay bằng khóa đúng nghề Data Scientist.

### Bước 4 – Thêm sở thích

**Thao tác:** *Interests* chọn 2 chip **Machine Learning** và **Data Analysis** → *Save* → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | Hạng ở bước 3 |
|---|---|---|---|
| 1 | Data Analytics Foundations | 3,30 | 4 ↑ |
| 2 | Machine Learning Foundations for Product Managers | 3,29 | 1 |
| 3 | Social Media Data Analytics | 3,18 | 2 |
| 4 | Data Science in Stratified Healthcare and Precision Medicine | 3,06 | 7 ↑ |
| 5 | Data Visualization | 3,00 | 6 |
| 6 | Power BI Fundamentals | 2,97 | 5 |
| 7 | AI Fundamentals for Non-Data Scientists | 2,92 | 8 |
| 8 | **Data Processing Using Python** | 2,88 | mới |
| 9 | Computer Science: Programming with a Purpose | 2,87 | 3 ↓ |
| 10 | **Exploratory Data Analysis for Machine Learning** | 2,75 | mới |

**Giải thích:**

- Sở thích là phần hồ sơ thứ 3; khóa có chủ đề trùng sở thích được cộng điểm ở cả BGE-M3 lẫn BM25.
- Khóa #1 *Data Analytics Foundations* vượt lên vì trùng chủ đề **Data Analysis**; Why có thêm câu *Sở thích*: “trùng
  chủ đề của khóa (Data Analysis)…”. Khóa *Social Media Data Analytics* trùng **cả hai** sở thích (Data Analysis,
  Machine Learning).
- 2 khóa mới vào Top-10 đều do **BGE-M3 (ngữ nghĩa)** dẫn dắt: *Data Processing Using Python* (z BGE-M3 3,17) và
  *Exploratory Data Analysis for Machine Learning* (z BGE-M3 3,32) – đúng giao của “Machine Learning” + “Data Analysis”.
- Khóa rời Top-10: *Deep Learning for Business*, *Data Analytics Course with Generative AI* (thiên về kinh doanh /
  GenAI, kém khớp sở thích hơn). Khóa lập trình chung *Computer Science: Programming with a Purpose* tụt từ #3 xuống #9.
- **So với bước 3:** **giữ 8/10 khóa**, chỉ thay 2 khóa và **sắp xếp lại**. Sở thích là tín hiệu **tinh chỉnh** chứ không
  đổi hướng – khác hẳn bước 2 và 3 (thay 10/10). Điểm tăng nhẹ (3,04 → 3,30). Đây cũng là lúc hồ sơ đạt 100% trong
  *Profile checklist*.

### Bước 5 – Thêm lịch sử học 1 khóa

**Thao tác:** **Courses** → tìm `Tools for Data Science` (chính là khóa #3 ở danh sách cold start bước 1) → mở khóa →
bấm **Completed** → **Recommendations**. Không cần chấm sao: số sao không ảnh hưởng đến gợi ý.
(Có thể mở **User Profile → Knowledge & Skills** trước để thấy 19 kỹ năng vừa đạt: Python Programming, Jupyter, Data
Science, GitHub, R Programming, Data Visualization Software…)

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | Bằng chứng chuyển tiếp |
|---|---|---|---|---|
| 1 | Data Science Methodology | 25,09 | 59,02 | 725/1.629 lượt (**45%**) |
| 2 | Python for Data Science, AI & Development | 10,46 | 22,04 | 271/1.629 (17%) |
| 3 | Data Visualization with Python | 3,57 | 3,88 | 48/1.629 (2,9%) |
| 4 | Data Analysis with Python | 3,37 | 4,12 | 51/1.629 (3,1%) |
| 5 | Python Project for Data Science | 2,73 | 2,57 | 32/1.629 (2,0%) |
| 6 | What is Data Science? | 2,50 | 2,98 | 37/1.629 (2,3%) |
| 7 | The Data Scientist’s Toolbox | 1,92 | 0,37 | 5/1.629 |
| 8 | Introduction to Data Science in Python | 1,80 | 0,05 | 1/1.629 – vào nhờ nghề “rất sát – hạng 26” |
| 9 | SQL for Data Science | 1,76 | 0,29 | 4/1.629 |
| 10 | Introduction to Data Science and scikit-learn in Python | 1,63 | −0,03 | 0 – vào nhờ nghề “rất sát – hạng 165” |

**Giải thích:**

- Trên hệ thống có **1.629 lượt học tiếp** sau *Tools for Data Science* → n_u = 1.629 →
  **λ = 0,4 × 1.629 / (1.629 + 50) = 0,388** (gần chạm trần 0,4). Trọng số Markov từ 0 lên 0,388; hai thành phần nội
  dung còn 0,306 mỗi bên. Thông điệp: *khi đã có hành vi học thật, hệ thống dựa nhiều vào hành vi, nhưng hồ sơ vẫn giữ
  hơn một nửa trọng số nên không bị “lấn át”.*
- Why của khóa #1: câu *Xếp hạng* “Điểm Hybrid = 25.09; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.” và câu
  *Lịch sử* “Sau *Tools for Data Science*, **725/1.629 lượt học tiếp (45%)** trên hệ thống đã chọn khóa này.” Nếu hội
  đồng hỏi điểm tính thế nào: tab **Compare** → bảng *λ formula · z-score blend*: 0,388×59,02 + 0,306×3,23 + 0,306×3,91
  = 25,09. Khóa này vẫn #1 rất xa vì z_Markov = 59 (45% người học tiếp chọn nó) – bằng chứng chuỗi mạnh vẫn thắng.
- Cả 10 khóa đều thuộc lộ trình **Data Science / Python** (6 khóa đầu là các khóa của chương trình IBM Data Science: What
  is Data Science? → Tools for Data Science → Data Science Methodology → Python for Data Science → Python Project → Data
  Analysis with Python → Data Visualization with Python).
- **Kỹ năng tiên quyết được mở khóa:** *Data Analysis with Python* và *Data Visualization with Python* yêu cầu **Python
  Programming, Jupyter**; *Python Project for Data Science* yêu cầu **Python Programming, Data Science**. Why ghi: “bạn
  đã đáp ứng đủ 2/2 (theo kỹ năng của các khóa bạn đã học)” – các kỹ năng này đến từ khóa vừa hoàn thành.
- **Vai trò của hồ sơ khi đã có lịch sử:** ở đuôi danh sách, các khóa Markov gần như hòa nhau (0–5 lượt) nên hồ sơ quyết
  định: *Introduction to Data Science in Python* (#8, 1 lượt) và *Introduction to Data Science and scikit-learn* (#10,
  0 lượt) vào Top-10 nhờ khớp nghề Data Scientists, thay cho *Crash Course on Python* và *Data Science Math Skills* (chỉ
  có 4 lượt, không khớp hồ sơ bằng) của công thức không trần. Why của khóa #4 *Data Analysis with Python*: Mục tiêu nghề
  “rất sát – hạng 14/4.113”, Sở thích “rất sát – hạng 51”.
- **So với bước 4:** thay **cả 10/10 khóa**; danh sách chuyển từ “giống hồ sơ” sang “**bước tiếp theo** của người đã
  học Tools for Data Science”. Điểm #1 tăng từ 3,30 lên 25,09 vì z_Markov rất lớn (khóa này được chọn tiếp nhiều hơn
  trung bình tới 59 độ lệch chuẩn).
- *Tools for Data Science* biến mất khỏi danh sách (đã học → bị loại).

### 1.6 Tóm tắt thay đổi qua 5 bước

| Bước | Dữ liệu người dùng | λ | Tín hiệu dẫn dắt | Điểm #1 | Giữ lại so với bước trước |
|---|---|---|---|---|---|
| 1 | Không có gì | 0 | Độ phổ biến (cold start) | 0 | – |
| 2 | + Ngành học | 0 | BGE-M3 (ngữ nghĩa) | 1,64 | 0/10 |
| 3 | + Mục tiêu nghề | 0 | BM25 (từ khóa nghề) | 3,04 | 0/10 |
| 4 | + Sở thích | 0 | BM25 + BGE-M3 | 3,30 | 8/10 |
| 5 | + 1 khóa đã học | 0,388 | Markov (chuỗi học) + hồ sơ ở đuôi | 25,09 | 0/10 |

Câu chốt: *ngành* định hướng lĩnh vực, *nghề* làm danh sách sát mục tiêu, *sở thích* tinh chỉnh thứ tự, *lịch sử học*
chuyển sang gợi ý “bước tiếp theo” dựa trên hành vi của hàng nghìn người học thật.

### 1.7 Vì sao chọn phương án này (kết quả các bản chạy thử)

| Phương án đã thử | Nhận xét |
|---|---|
| Computer Science + Software Developers + Software/Web Development | Bước 3 lẫn khóa lệch (*Technical Support Fundamentals*, *Corrosion Science*); khóa lịch sử thử nghiệm không có dữ liệu chuyển tiếp |
| Computer Science + Web Developers + Web Development | Bước 3–4 tốt (JavaScript/HTML/CSS, Django, Angular) nhưng bước 2 (chỉ ngành) lẫn *Introduction to solar cells*, *Emergent Phenomena…* |
| Finance, Marketing, Registered Nursing | Bước 3–4 tốt nhưng khóa lịch sử phù hợp có ít dữ liệu chuyển tiếp → λ ≈ 0,02–0,22, bước 5 gần như không đổi hoặc nhiễu |
| Data Analytics / Statistics / Artificial Intelligence (ngành) + Data Scientists | Bước 3–5 gần như giống phương án chọn; bước 2 nhiễu hơn (*VLSI CAD*, *Genomic Technologies*, *Aerospace*) |
| Data Science + Data Scientists, khóa lịch sử khác (chạy lại 20/12/2026 trên dữ liệu đầy đủ, công thức chưa có trần) | λ ≈ 0,96–0,98 nhưng kém hơn: *Python for Data Science* → khóa #1 chỉ đạt 6,78 (tín hiệu yếu); *What is Data Science?* / *Data Science Methodology* → đuôi lẫn *Programming for Everybody*, *Technical Support Fundamentals*; *Introduction to Data Science in Python* → đuôi lẫn *Introduction to HTML5* |
| **Data Science + Data Scientists + ML/Data Analysis + Tools for Data Science** | **Mỗi bước đổi rõ và giải thích được; bước 5 cả 10/10 khóa thuộc lộ trình Data Science / Python, có cả bằng chứng chuỗi lẫn kỹ năng tiên quyết** |

> **Lưu ý khi demo bước 5:** khóa lịch sử phải là khóa **có nhiều dữ liệu chuyển tiếp**. Nếu chọn khóa ít người học tiếp
> (ví dụ *Data Analytics Foundations*, chỉ 2 lượt học tiếp trên hệ thống) thì λ = 0,4 × 2/52 ≈ 0,015, danh sách gần như chỉ dựa
> vào hồ sơ và thay đổi ít – không thể hiện được thành phần Markov.

---

## Phần 2 – Ba người học có sẵn trong hệ thống

**Cách chọn:** chấm tự động **toàn bộ 463 người học** của bộ dữ liệu có đủ 3 trường hồ sơ (đã mã hóa CIP/O*NET) và 4–9
khóa đã học. Với mỗi người: (1) lấy Top-10 hiện tại; (2) **ẩn khóa học cuối cùng** rồi xem hệ thống có đoán lại đúng khóa
đó không. Chấm lại ngày 20/12/2026 trên dữ liệu đầy đủ với công thức có trần: **228/463 người (49%) được đoán đúng ở
#1**, 271/463 (59%) nằm trong Top-10 (công thức không trần: 228 và 278). Trong nhóm đúng #1 chọn 3 người có hồ sơ (ngành – nghề – sở thích) khớp với lịch sử học, thuộc 3 lĩnh vực
khác nhau và có lời giải thích rõ nhất; cả 3 vẫn đúng #1 sau khi nạp đủ dữ liệu.

**Đăng nhập:** trang *Log in* → khung **Demo accounts** bên phải liệt kê đúng 3 tài khoản này (1 Data Science, 2 UX /
Graphic Design, 3 IT Support) → nhấn vào thẻ là đăng nhập ngay (chỉ khi `ENV=development`). Cách khác: nhập email bên
dưới + mật khẩu `DEMO_PASSWORD` (trong `backend/.env`). Danh sách cố định ở `DEMO_ACCOUNTS`,
`backend/app/api/routes/auth.py`.

| | Người học 1 | Người học 2 | Người học 3 |
|---|---|---|---|
| Email | `learner217905228@dataset.local` | `learner217905611@dataset.local` | `learner217907663@dataset.local` |
| User ID | 11651 | 12034 | 14086 |
| Lĩnh vực | Data Science | UX / Graphic Design | IT Support |
| Field of Study | Mathematics, General | Art/Art Studies, General | Computer Engineering, General |
| Career Goal | Data Scientists | Graphic Designers | Computer User Support Specialists |
| Interests | Data Analysis; Data Management; Personal Development | Design and Product; Personal Development; Software Development | Security; Support and Operations |
| Số khóa đã học | 9 | 6 | 4 |
| λ (Markov, trần 0,4) | 0,392 | 0,382 | 0,396 |
| Ẩn khóa cuối → hạng của khóa đó | **#1** | **#1** | **#1** |

### 2.1 Người học 1 – Data Science (`learner217905228`)

**Lịch sử học** (theo thời gian): Introduction to Data Analytics → Python for Data Science, AI & Development → Data
Analysis with Python → Data Visualization with Python → Machine Learning with Python → What is Data Science? → Tools for
Data Science → Data Science Methodology → Databases and SQL for Data Science with Python.

**Top-10:**

| # | Khóa học | Điểm | Điểm nhấn trong Why |
|---|---|---|---|
| 1 | **Applied Data Science Capstone** | 21,22 | Khóa capstone kết thúc chương trình IBM Data Science; nghề “rất sát – hạng 17”; **trùng sở thích Data Analysis**; **đủ 6/6 kỹ năng đầu vào** (Data Analysis, Model Evaluation, Python, Data Visualization, SQL…) |
| 2 | Python Project for Data Science | 12,07 | Cùng kỹ năng với *Python for Data Science* (cosine 0.89); đủ 2/2 kỹ năng đầu vào |
| 3 | IBM Data Analyst Capstone Project | 4,33 | Đủ **17/17** kỹ năng đầu vào; nghề “rất sát – hạng 22”; trùng sở thích Data Analysis, Data Management |
| 4 | SQL for Data Science | 4,25 | Gần khóa vừa học *Databases and SQL…*; sở thích “rất sát – hạng 198” |
| 5 | Introduction to Data Science in Python | 3,86 | Nghề “rất sát – hạng 24” |
| 6 | The Data Scientist’s Toolbox | 3,56 | Khóa 1/4 chuỗi *Data Science: Foundations using R* |
| 7 | Fundamentals of Visualization with Tableau | 3,06 | Nghề “rất sát – hạng 91”; khóa 1/5 chuỗi *Data Visualization with Tableau*; đủ 2/2 kỹ năng đầu vào |
| 8 | Data Science Math Skills | 3,05 | Ngành Mathematics “rất sát – hạng 130” |
| 9 | Crash Course on Python | 2,96 | Khóa 1/6 chuỗi *Google IT Automation with Python* |
| 10 | Scalable Machine Learning on Big Data using Apache Spark | 2,61 | “Sau *Machine Learning with Python*, 40/1.118 lượt học tiếp”; đủ **15/15** kỹ năng đầu vào |

**Giải thích:**

- Người học đã đi gần hết chương trình IBM Data Science → hệ thống đề xuất **khóa tổng kết (Capstone)** ở #1 và các khóa
  bổ trợ còn thiếu (Python Project, SQL). Cả 10 khóa thuộc Data Science / Python / phân tích – trực quan hóa dữ liệu.
- λ = 0,392 (n_u = 2.364, chạm gần trần 0,4): Markov dẫn ở 2 khóa đầu (z_Markov 50 và 26), từ #3 trở đi các khóa có
  z_Markov gần nhau (3–6) nên hồ sơ quyết định thứ tự – ví dụ *IBM Data Analyst Capstone* (nghề hạng 22, z BM25 4,22)
  lên #3.
- Hai khóa Capstone ở #1 và #3 minh họa **kiểm tra kỹ năng tiên quyết**: hệ thống chỉ gợi ý vì người học đã có đủ
  6/6 và 17/17 kỹ năng đầu vào từ các khóa đã học (xem **User Profile → Knowledge & Skills**).
- So với công thức không trần: khóa *Introduction to Generative AI* (chỉ nhờ 6 lượt chuyển tiếp, hồ sơ “chỉ liên quan
  thấp”) đã rời Top-10, thay bằng *Scalable Machine Learning on Big Data* – nối tiếp khóa Machine Learning đã học.
- **Kiểm chứng:** ẩn khóa cuối *Databases and SQL for Data Science with Python* → hệ thống xếp đúng khóa này **#1**
  (điểm 25,10), bằng chứng: “Sau *Data Science Methodology*, 171/1.215 lượt học tiếp (14%) đã chọn khóa này”.

### 2.2 Người học 2 – UX / Graphic Design (`learner217905611`)

**Lịch sử học:** Build Dynamic User Interfaces (UI) for Websites → Design a User Experience for Social Good & Prepare
for Jobs → Foundations of User Experience (UX) Design → Create High-Fidelity Designs and Prototypes in Figma → Start the
UX Design Process: Empathize, Define, and Ideate → Build Wireframes and Low-Fidelity Prototypes.

**Top-10:**

| # | Khóa học | Điểm | Điểm nhấn trong Why |
|---|---|---|---|
| 1 | **Conduct UX Research and Test Early Concepts** | 28,18 | **Khóa 4/7 chuỗi Google UX Design**, khóa 3 đã học; “Sau *Build Wireframes…*, **247/517 lượt (48%)** học tiếp khóa này”; đủ **14/14** kỹ năng đầu vào |
| 2 | Introduction to User Experience Principles and Processes | 2,85 | Nghề “rất sát – hạng 197”; trùng sở thích Design and Product; khóa 1/6 chuỗi *User Experience Research and Design* |
| 3 | Designing for User Experience | 2,81 | Nghề “rất sát – hạng 114”; z BGE-M3 4,62 – gần các khóa UX đã học |
| 4 | **Fundamentals of UI/UX Design** | 2,39 | Nghề Graphic Designers “rất sát – hạng 114”; trùng sở thích Design and Product |
| 5 | Human-Centered Design: an Introduction | 2,14 | Khóa 1/8 chuỗi *Interaction Design* |
| 6 | Introduction to UI Design | 2,08 | Trùng sở thích Design and Product, Software Development; khóa 1/4 chuỗi *User Interface Design* |
| 7 | Fundamentals of Level Design with Unreal Engine | 2,07 | Nghề “rất sát – **hạng 33**” (thiết kế trò chơi) |
| 8 | Design Fundamentals with AI | 2,07 | Nghề “rất sát – **hạng 36**” |
| 9 | Introduction to User Experience Design | 2,02 | Nghề “rất sát – hạng 54” |
| 10 | Design Thinking and Innovation | 1,91 | Nghề “rất sát – hạng 117” |

**Giải thích:**

- Ví dụ rõ nhất về **gợi ý theo chuỗi khóa học**: người học đã học khóa 1, 2, 3, 5, 6, 7 của chứng chỉ Google UX Design,
  chỉ còn thiếu **khóa 4** → hệ thống đề xuất đúng khóa 4 ở #1. Gần một nửa người học đi đúng con đường này (48%). Panel
  Why có đủ 3 loại bằng chứng: Markov (chuyển tiếp), Chuỗi (khóa trước đã học) và Kỹ năng tiên quyết (14/14).
- #2–#10 cho thấy **vai trò của hồ sơ**: gần như không có lượt chuyển tiếp (0–2/517) nhưng khớp sát nghề Graphic
  Designers và sở thích Design and Product nên chiếm Top-10. **Cả 10/10 khóa đều là thiết kế / UX / UI.** Với công thức
  không trần (λ = 0,955), đuôi danh sách từng lẫn *Foundations of Digital Marketing*, *Technical Support Fundamentals*,
  *Brand Management*, *Foundations of Cybersecurity* chỉ vì có 1–4 lượt chuyển tiếp.
- **Kiểm chứng:** ẩn khóa cuối *Build Wireframes and Low-Fidelity Prototypes* → hệ thống xếp đúng khóa này **#1** (điểm
  27,15): khóa 3/7 của chuỗi, “Sau *Start the UX Design Process…*, 348/674 lượt (52%) học tiếp khóa này”.

### 2.3 Người học 3 – IT Support (`learner217907663`)

**Lịch sử học:** System Administration and IT Infrastructure Services → Technical Support Fundamentals → The Bits and
Bytes of Computer Networking → Operating Systems and You: Becoming a Power User (khóa 4, 1, 2, 3 của chứng chỉ Google
IT Support).

**Top-10:**

| # | Khóa học | Điểm | Điểm nhấn trong Why |
|---|---|---|---|
| 1 | **IT Security: Defense against the digital dark arts** | 28,09 | **Khóa 5/5 – khóa cuối chuỗi Google IT Support**; “Sau *Operating Systems and You*, **557/2.310 lượt (24%)**…”; nghề “rất sát – hạng 61”; **trùng sở thích Security**; đủ **17/17** kỹ năng đầu vào |
| 2 | **Linux Fundamentals** | 2,78 | Nghề “rất sát – hạng 205”; khóa 1/4 chuỗi *Learning Linux for LFCA Certification* |
| 3 | **Operating Systems: Overview, Administration, and Security** | 2,35 | **Trùng sở thích Security – “rất sát, hạng 5”**; nghề “rất sát – hạng 174” |
| 4 | Introduction to Contemporary Operating Systems and Hardware 1b | 2,32 | Nghề “rất sát – hạng 86”; đủ 1/1 kỹ năng đầu vào |
| 5 | Introduction to the Internet of Things and Embedded Systems | 2,23 | Ngành Computer Engineering (z BM25 3,92); 8/2.310 lượt chuyển tiếp |
| 6 | Embedded Hardware and Operating Systems | 2,19 | Ngành “rất sát – hạng 132”; sở thích “rất sát – hạng 137” |
| 7 | OpenSUSE Linux OS Fundamentals | 2,13 | Trùng sở thích Support and Operations |
| 8 | Enterprise System Management and Security | 2,13 | Trùng sở thích Security – “rất sát, hạng 37”; khóa 1/4 chuỗi *Computer Security and Systems Management* |
| 9 | **Crash Course on Python** | 2,08 | Khóa 1/6 chuỗi **Google IT Automation with Python** (chứng chỉ tiếp theo); ngành “rất sát – hạng 169”; 22/2.310 lượt |
| 10 | Introduction to TCP/IP | 1,93 | Nối tiếp *The Bits and Bytes of Computer Networking*; sở thích “khá sát – hạng 328” |

**Giải thích:**

- Hồ sơ rất nhất quán: ngành Kỹ thuật máy tính, nghề **Computer User Support Specialists** (hỗ trợ kỹ thuật), sở thích
  Security + Support and Operations, lịch sử là 4/5 khóa Google IT Support.
- Khóa #1 hoàn tất chứng chỉ và **trùng sở thích Security**; #2–#10 là hệ điều hành / Linux / bảo mật hệ thống / mạng –
  đúng lộ trình nghề hỗ trợ IT; *Crash Course on Python* (#9) mở đầu chứng chỉ kế tiếp thường gặp.
- λ = 0,396 (n_u = 4.426 – nhiều nhất trong 3 người, sát trần 0,4). Với công thức không trần (λ = 0,989), đuôi danh
  sách từng là *Foundations of Project Management*, *Introduction to HTML5*, *Python for Data Science*, *What is Data
  Science?*, *Programming for Everybody*, *Tools for Data Science* – khóa phổ biến ngoài lĩnh vực, chỉ có 4–8 lượt.
- **Kiểm chứng:** ẩn khóa cuối *Operating Systems and You* → hệ thống xếp đúng khóa này **#1** (điểm 27,71; khóa 3/5,
  “Sau *The Bits and Bytes of Computer Networking*, **1.371/2.655 lượt (52%)** học tiếp khóa này”), *IT Security* lùi
  xuống #2.

#### Kiểm chứng trực tiếp trên giao diện (tùy chọn, ~1 phút)

Đã chạy thử trên tài khoản này và khôi phục nguyên trạng (số liệu đo lại ngày 20/12/2026).

1. **Learning History** → dòng *Operating Systems and You: Becoming a Power User* → menu → **Mark as Not Learned**.
2. **Recommendations** → khóa này lên **#1** (điểm ≈ 27,7), *IT Security* xuống #2.
3. Quay lại **Learning History** → **Mark completed** để khôi phục (bản ghi gốc – ngày học, đánh giá – vẫn giữ nguyên vì
   Not Learned không xóa dữ liệu).

### 2.4 Điểm cần nói trung thực

- **Đã khắc phục (20/12/2026):** với công thức không trần, λ ≈ 0,955–0,989 nên hồ sơ chỉ còn 0,6–2,3% trọng số và đuôi
  danh sách lẫn khóa phổ biến ngoài lĩnh vực. Trần λmax = 0,4 (chọn trên validation) giữ cho hồ sơ ≥ 60% trọng số: đuôi
  danh sách của người học 2 và 3 nay toàn khóa đúng lĩnh vực, còn khóa #1 có bằng chứng chuỗi mạnh vẫn giữ nguyên.
- **Đánh đổi:** trên test, nDCG@10 và MRR tăng (đáp án lên hạng cao hơn) nhưng HR@10 giảm nhẹ 0,7004 → 0,6942; khi chấm
  463 người ở trên, số người có khóa bị ẩn nằm trong Top-10 giảm 278 → 271, số đúng #1 giữ nguyên 228.
- Phép kiểm chứng “ẩn khóa cuối” ở trên có **rò rỉ dữ liệu**: bộ đếm Markov đã đếm cả lượt chuyển tiếp của chính người học
  này. Thước đo khái quát hóa đúng nghĩa là nDCG@10 / HR@10 trên tập test của notebook (xem
  [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md)).

---

## Phần 3 – Compare (tùy chọn, nếu hội đồng hỏi về công thức)

Ở bất kỳ tài khoản nào: **Recommendations → Compare**. Bốn cột Hybrid, Markov, Lexical (BM25), Semantic (BGE-M3) cạnh
nhau; bảng **λ formula · z-score blend** liệt kê z của từng thành phần và điểm Hybrid cho từng khóa (cùng phép tính với
câu “Xếp hạng” trong Why this course). Gợi ý: mở Compare ở tài khoản Phần 1 sau bước 4 và sau bước 5 (số đo khi chạy
thử):

| Thời điểm | λ | Số khóa cột Hybrid trùng với Markov / Lexical (BM25) / Semantic (BGE-M3) |
|---|---|---|
| Sau bước 4 (chỉ có hồ sơ) | 0 | 0 / **7** / 3 – Markov chưa có dữ liệu, Hybrid là pha trộn hai thành phần nội dung |
| Sau bước 5 (thêm 1 khóa) | 0,388 | **8** / **7** / 6 – Hybrid lấy đầu bảng từ Markov, đuôi bảng từ nội dung (công thức không trần: 9 / 5 / 6) |

## Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Sao web có 4.114 khóa mà báo cáo đánh giá trên 278 khóa? | 278 khóa là tập đánh giá (cần lượt học dày); 4.114 là danh mục phục vụ. BGE-M3/BM25 tính từ văn bản, XGBoost gộp theo độ tương đồng, Markov đếm từ DB (359.642 lượt học thật của 78.512 người, phủ 4.095/4.114 khóa) → áp dụng cho khóa mới không cần huấn luyện lại. Mô hình lai đầy đủ chưa đo trên 4.114 khóa (xem mục “Vì sao web dùng 4.114 khóa…”) |
| 57.968 người học bổ sung lấy ở đâu, sao không có hồ sơ? | Là người viết review thật trên Coursera (≥ 3 khóa trong danh mục), cùng nguồn với dữ liệu thực nghiệm. Review không có ngành / nghề / sở thích nên để trống, không suy diễn; họ đóng góp lượt học cho Markov và độ phổ biến |
| Số `#N` trên thẻ là gì? | Thứ hạng trong Top-10 sau khi loại khóa không đủ điều kiện; thứ tự đúng bằng thứ tự điểm Hybrid |
| Vì sao thêm 1 khóa học mà danh sách đổi gần hết? | λ = λmax·n_u/(n_u+μ): khóa đã học có 1.629 lượt chuyển tiếp nên λ = 0,388 (sát trần 0,4). z_Markov của các bước tiếp theo rất lớn (tới 59) nên chúng lên đầu; đuôi danh sách vẫn do hồ sơ quyết định. Khóa ít dữ liệu thì λ nhỏ và hồ sơ chiếm ưu thế |
| Sao lại có trần λmax = 0,4? | Không trần thì λ trung vị 0,91 – Markov gần như quyết định toàn bộ, đuôi danh sách lẫn khóa phổ biến ngoài lĩnh vực. λmax chọn trên validation cùng giao thức với μ, β; trên test nDCG@10 0,5507 → 0,5548 (KTC 95% chênh [+0,0026; +0,0056]). Chi tiết: HYBRID_RECOMMENDER.md §5.1 |
| Vì sao chỉ thêm ngành mà kết quả còn lẫn khóa toán/thuật toán? | Ngành được biểu diễn bằng định nghĩa CIP 2020, vốn rất rộng (thống kê, khoa học máy tính, mô hình toán…). Mục tiêu nghề (mô tả O*NET) cụ thể hơn nên làm danh sách sát hẳn |
| Knowledge & Skills lấy từ đâu? | Từ kỹ năng đạt được (`ky_nang_dat_duoc`) của các khóa Completed; người dùng không tự khai báo. Dùng để kiểm tra kỹ năng tiên quyết |
| Không chấm sao thì có ảnh hưởng không? | Không. Gợi ý chỉ dùng trạng thái đã học và thứ tự thời gian, không dùng số sao |
| Not Learned khác xóa lịch sử thế nào? | Not Learned giữ nguyên bản ghi (ngày, rating, nguồn) để truy vết và khôi phục, nhưng loại khỏi mọi tính toán “đã học” |
| μ, β lấy ở đâu? | Chọn trên tập validation trong notebook (`BaoCao54_Final_can_bang.ipynb`, mục 3b): μ = 50, β = 0,5; trần λmax = 0,4 thêm vào lưới chọn cùng giao thức (20/12/2026) |
