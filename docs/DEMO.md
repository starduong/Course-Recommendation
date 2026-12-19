# Kịch bản demo trước hội đồng

> Cập nhật 18/12/2026 · phiên bản mô hình `hybrid-lambda-20261213-125022` · danh mục 4.114 khóa.
> Mọi danh sách và câu giải thích dưới đây là **kết quả chạy thật** trên hệ thống (API `/api/recommendations`, Top-10,
> chế độ Hybrid). Engine là tất định: cùng hồ sơ + cùng lịch sử → cùng danh sách, nên khi demo sẽ ra đúng như tài liệu
> (trừ khi dữ liệu tương tác trong DB thay đổi).

## Công thức cần nhớ khi giải thích

```
Điểm Hybrid = λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25        β = 0,5
λ = n_u / (n_u + μ)                                                       μ = 50
```

- **z** = điểm chuẩn hóa z-score trên các khóa chưa học (0 = mức trung bình).
- **n_u** = số lượt chuyển tiếp (khóa A → khóa B) trên hệ thống xuất phát từ các khóa người dùng đã học.
  Chưa học khóa nào → n_u = 0 → λ = 0 → chỉ dùng nội dung (BGE-M3 + BM25, mỗi bên 0,5).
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
| Lượt học | 97.719 lượt / 20.544 người (train/val/test) | Thêm 21.413 lượt của 4.766 người (dữ liệu CF) phủ 2.969 khóa mới → **3.247/4.114 khóa** có dữ liệu chuyển tiếp |
| Chuỗi khóa học (chứng chỉ) | 14 | 280 |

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
  khóa mới; μ = 50, β = 0,5 và trọng số XGBoost giữ nguyên.
- **Markov** đếm trực tiếp từ bảng lượt học trong DB. Nhờ 21.413 lượt bổ sung, 3.247 khóa có dữ liệu chuyển tiếp. Khóa chưa
  ai học (867 khóa) vẫn được gợi ý nhờ phần nội dung; khi người dùng web học chúng, Markov tự có dữ liệu.

**3. Kịch bản demo cho thấy rõ lợi ích.** Ở Phần 1, khi chỉ có hồ sơ (bước 2–4), **9–10/10 khóa được gợi ý nằm ngoài 278
khóa** (Data Analytics Foundations, Social Media Data Analytics, Power BI Fundamentals…). Ở bước 5, khi có lịch sử, 8/10
khóa lại thuộc 278 khóa (lộ trình IBM Data Science, nơi có nhiều lượt học nhất). Thử với các hồ sơ Tài chính, Marketing,
Điều dưỡng thì 10/10 khóa gợi ý từ hồ sơ đều là khóa ngoài 278.

**4. Giới hạn cần nói trung thực.**

- Số liệu nDCG@10 / HR@10 trong báo cáo đo trên **278 khóa** theo đúng giao thức notebook. Chất lượng trên 4.114 khóa
  **chưa được đo chính thức**, vì người học trong tập test chỉ có lượt học trên 278 khóa (đáp án luôn là khóa cũ).
- XGBoost học trên 278 khóa rồi phục vụ 4.114 khóa: giả định là quan hệ “độ tương đồng → mức phù hợp” giữ nguyên khi đổi
  danh mục. Đánh giá đúng trên 4.114 khóa cần dựng lại người học và lượt học cho toàn danh mục (từ dữ liệu review).
- Chi tiết kỹ thuật của việc mở rộng: [CATALOG_4K.md](CATALOG_4K.md), [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md).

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
| 1 | Python for Data Science, AI & Development | 1.647 |
| 2 | Technical Support Fundamentals | 1.638 |
| 3 | ChatGPT 6 Astra, Copilot, Midjourney, & DallE – The AI Bible | 1.172 |
| 4 | Tools for Data Science | 1.151 |
| 5 | Foundations of Project Management | 1.004 |
| 6 | Crash Course on Python | 995 |
| 7 | Data Science Methodology | 944 |
| 8 | What is Data Science? | 795 |
| 9 | Introduction to Data Science in Python | 771 |
| 10 | Foundations of Digital Marketing and E-commerce | 754 |

**Giải thích:**

- Trang hiện nhãn **Cold start**. Chưa có hồ sơ và lịch sử nên điểm cá nhân của mọi khóa bằng 0; hệ thống xếp theo
  **số lượt học** trên toàn hệ thống (khóa phổ biến nhất lên đầu). Dưới hạng #N trên thẻ hiển thị số *learners*.
- Danh sách lẫn nhiều lĩnh vực (Data Science, IT Support, Project Management, Marketing) vì chưa biết gì về người dùng.
- Mở **Why this course** ở khóa #1, đọc câu *Phổ biến*: “…khóa này có 1.647 lượt học; cao nhất trong các khóa bạn đủ điều
  kiện học → xếp #1; … **6 khóa có nhiều lượt học hơn đã bị loại** vì bạn chưa đủ điều kiện (6 chưa học khóa trước trong
  chuỗi).” → Nhấn mạnh: ngay cả khi cold start, hệ thống vẫn **không gợi ý khóa giữa chuỗi** (ví dụ khóa 2/5 của một
  chuỗi) cho người chưa học khóa 1.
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

**Thao tác:** **Courses** → tìm `Tools for Data Science` (chính là khóa #4 ở danh sách cold start bước 1) → mở khóa →
bấm **Completed** → **Recommendations**. Không cần chấm sao: số sao không ảnh hưởng đến gợi ý.
(Có thể mở **User Profile → Knowledge & Skills** trước để thấy 19 kỹ năng vừa đạt: Python Programming, Jupyter, Data
Science, GitHub, R Programming, Data Visualization Software…)

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | Bằng chứng chuyển tiếp |
|---|---|---|---|---|
| 1 | Data Science Methodology | 56,97 | 59,43 | 536/1.086 lượt (**49%**) |
| 2 | Python for Data Science, AI & Development | 20,89 | 21,71 | 196/1.086 (18%) |
| 3 | Data Analysis with Python | 4,13 | 4,19 | 38/1.086 (3,5%) |
| 4 | What is Data Science? | 3,25 | 3,30 | 30/1.086 (2,8%) |
| 5 | Data Visualization with Python | 2,98 | 2,97 | 27/1.086 (2,5%) |
| 6 | Python Project for Data Science | 1,37 | 1,30 | 12/1.086 (1,1%) |
| 7 | SQL for Data Science | 0,52 | 0,41 | 4/1.086 |
| 8 | The Data Scientist’s Toolbox | 0,42 | 0,30 | 3/1.086 |
| 9 | Data Science Math Skills | 0,35 | 0,30 | 3/1.086 |
| 10 | Exploratory Data Analysis for Machine Learning | 0,18 | 0,08 | 1/1.086 |

**Giải thích:**

- Trên hệ thống có **1.086 lượt học tiếp** sau *Tools for Data Science* → n_u = 1.086 →
  **λ = 1.086 / (1.086 + 50) = 0,956**. Trọng số Markov từ 0 nhảy lên 0,956; hai thành phần nội dung còn 0,022 mỗi bên.
  Thông điệp: *khi đã có hành vi học thật và hành vi đó có nhiều dữ liệu, hệ thống tin vào hành vi hơn lời khai báo.*
- Why của khóa #1 đọc nguyên văn công thức: “0.956×59.43 + 0.022×3.23 + 0.022×3.91 = 56.97”, và câu *Lịch sử*:
  “Sau *Tools for Data Science*, **536/1.086 lượt học tiếp (49%)** trên hệ thống đã chọn khóa này.”
- Cả 10 khóa đều thuộc lộ trình **Data Science** (phần lớn là các khóa của chương trình IBM Data Science: What is Data
  Science? → Tools for Data Science → Data Science Methodology → Python for Data Science → Python Project → SQL → Data
  Analysis with Python → Data Visualization with Python).
- **Kỹ năng tiên quyết được mở khóa:** *Data Analysis with Python* và *Data Visualization with Python* yêu cầu **Python
  Programming, Jupyter**; *Python Project for Data Science* yêu cầu **Python Programming, Data Science**. Why ghi: “bạn
  đã đáp ứng đủ 2/2 (theo kỹ năng của các khóa bạn đã học)” – các kỹ năng này đến từ khóa vừa hoàn thành.
- Hồ sơ vẫn đúng hướng: Why của khóa #3 cho thấy Mục tiêu nghề “rất sát – hạng 14/4.114”, Sở thích “rất sát – hạng 51”.
  Khi Markov đã có dữ liệu, hồ sơ chỉ còn vai trò phụ (2,2% mỗi thành phần).
- **So với bước 4:** thay **9/10 khóa** (chỉ còn *Exploratory Data Analysis for Machine Learning*); danh sách chuyển
  từ “giống hồ sơ” sang “**bước tiếp theo** của người đã học Tools for Data Science”. Điểm #1 tăng từ 3,30 lên 56,97 vì
  z_Markov rất lớn (khóa này được chọn tiếp nhiều gấp 59 độ lệch chuẩn so với trung bình).
- *Tools for Data Science* biến mất khỏi danh sách (đã học → bị loại).

### 1.6 Tóm tắt thay đổi qua 5 bước

| Bước | Dữ liệu người dùng | λ | Tín hiệu dẫn dắt | Điểm #1 | Giữ lại so với bước trước |
|---|---|---|---|---|---|
| 1 | Không có gì | 0 | Độ phổ biến (cold start) | 0 | – |
| 2 | + Ngành học | 0 | BGE-M3 (ngữ nghĩa) | 1,64 | 0/10 |
| 3 | + Mục tiêu nghề | 0 | BM25 (từ khóa nghề) | 3,04 | 0/10 |
| 4 | + Sở thích | 0 | BM25 + BGE-M3 | 3,30 | 8/10 |
| 5 | + 1 khóa đã học | 0,956 | Markov (chuỗi học) | 56,97 | 1/10 |

Câu chốt: *ngành* định hướng lĩnh vực, *nghề* làm danh sách sát mục tiêu, *sở thích* tinh chỉnh thứ tự, *lịch sử học*
chuyển sang gợi ý “bước tiếp theo” dựa trên hành vi của hàng nghìn người học thật.

### 1.7 Vì sao chọn phương án này (kết quả các bản chạy thử)

| Phương án đã thử | Nhận xét |
|---|---|
| Computer Science + Software Developers + Software/Web Development | Bước 3 lẫn khóa lệch (*Technical Support Fundamentals*, *Corrosion Science*); khóa lịch sử thử nghiệm không có dữ liệu chuyển tiếp |
| Computer Science + Web Developers + Web Development | Bước 3–4 tốt (JavaScript/HTML/CSS, Django, Angular) nhưng bước 2 (chỉ ngành) lẫn *Introduction to solar cells*, *Emergent Phenomena…* |
| Finance, Marketing, Registered Nursing | Bước 3–4 tốt nhưng khóa lịch sử phù hợp có ít dữ liệu chuyển tiếp → λ ≈ 0,02–0,22, bước 5 gần như không đổi hoặc nhiễu |
| Data Analytics / Statistics / Artificial Intelligence (ngành) + Data Scientists | Bước 3–5 gần như giống phương án chọn; bước 2 nhiễu hơn (*VLSI CAD*, *Genomic Technologies*, *Aerospace*) |
| Data Science + Data Scientists, khóa lịch sử khác (Python for Data Science / What is Data Science? / Data Science Methodology / Introduction to Data Science in Python) | λ ≈ 0,93–0,97 nhưng đuôi danh sách lẫn khóa ngoài lĩnh vực (*Generative AI with PyTorch*, *Introduction to HTML5*, *IoT*, *Learning How to Learn*) |
| **Data Science + Data Scientists + ML/Data Analysis + Tools for Data Science** | **Mỗi bước đổi rõ và giải thích được; bước 5 cả 10/10 khóa thuộc lộ trình Data Science, có cả bằng chứng chuỗi lẫn kỹ năng tiên quyết** |

> **Lưu ý khi demo bước 5:** khóa lịch sử phải là khóa **có nhiều dữ liệu chuyển tiếp**. Nếu chọn khóa mới (ví dụ *Data
> Analytics Foundations*, chưa ai học tiếp trên hệ thống) thì λ = 1/51 ≈ 0,02, danh sách gần như chỉ dựa vào hồ sơ và
> thay đổi ít – không thể hiện được thành phần Markov.

---

## Phần 2 – Ba người học có sẵn trong hệ thống

**Cách chọn:** chấm tự động 709 người học của bộ dữ liệu có đủ 3 trường hồ sơ (đã mã hóa CIP/O*NET) và 4–9 khóa đã
học. Với mỗi người: (1) lấy Top-10 hiện tại; (2) **ẩn khóa học cuối cùng** rồi xem hệ thống có đoán lại đúng khóa đó
không. 344/709 người (49%) được đoán đúng ở **#1**. Trong nhóm này chọn 3 người có hồ sơ (ngành – nghề – sở thích) khớp
với lịch sử học, thuộc 3 lĩnh vực khác nhau và có lời giải thích rõ nhất.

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
| λ (Markov) | 0,971 | 0,936 | 0,985 |
| Ẩn khóa cuối → hạng của khóa đó | **#1** | **#1** | **#1** |

### 2.1 Người học 1 – Data Science (`learner217905228`)

**Lịch sử học** (theo thời gian): Introduction to Data Analytics → Python for Data Science, AI & Development → Data
Analysis with Python → Data Visualization with Python → Machine Learning with Python → What is Data Science? → Tools for
Data Science → Data Science Methodology → Databases and SQL for Data Science with Python *(đang học)*.

**Top-10:**

| # | Khóa học | Điểm | Điểm nhấn trong Why |
|---|---|---|---|
| 1 | **Applied Data Science Capstone** | 51,84 | Khóa capstone kết thúc chương trình IBM Data Science; nghề “rất sát – hạng 17/4.105”; **đủ 6/6 kỹ năng đầu vào** (Data Analysis, Model Evaluation, Python, Data Visualization, SQL…) |
| 2 | Python Project for Data Science | 19,10 | Cùng kỹ năng với *Python for Data Science* (cosine 0.89); đủ 2/2 kỹ năng đầu vào |
| 3 | Introduction to Data Science in Python | 7,61 | Nghề “rất sát – hạng 24” |
| 4 | The Data Scientist’s Toolbox | 6,35 | Khóa 1/4 chuỗi *Data Science: Foundations using R* |
| 5 | SQL for Data Science | 5,89 | Gần khóa đang học *Databases and SQL…* (cosine 0.90) |
| 6 | Introduction to Generative AI | 5,88 | Chỉ do Markov (hồ sơ “chỉ liên quan thấp”) |
| 7 | Crash Course on Python | 5,39 | Khóa 1/6 chuỗi *Google IT Automation with Python* |
| 8 | Data Science Math Skills | 4,96 | Ngành Mathematics “rất sát – hạng 130” |
| 9 | IBM Data Analyst Capstone Project | 4,40 | Đủ **17/17** kỹ năng đầu vào; nghề “rất sát – hạng 22” |
| 10 | Business Analytics with Excel: Elementary to Advanced | 3,16 | Gần *Introduction to Data Analytics* (cùng kỹ năng Microsoft Excel) |

**Giải thích:**

- Người học đã đi gần hết chương trình IBM Data Science → hệ thống đề xuất **khóa tổng kết (Capstone)** ở #1 và các khóa
  bổ trợ còn thiếu (Python Project, SQL). 9/10 khóa thuộc Data Science / Python / phân tích dữ liệu.
- λ = 0,971 vì lịch sử dài và các khóa đã học có nhiều lượt chuyển tiếp → Markov dẫn dắt.
- Hai khóa Capstone ở #1 và #9 minh họa **kiểm tra kỹ năng tiên quyết**: hệ thống chỉ gợi ý vì người học đã có đủ
  6/6 và 17/17 kỹ năng đầu vào từ các khóa đã học (xem **User Profile → Knowledge & Skills**).
- Khóa #6 *Introduction to Generative AI* là ví dụ trung thực: hồ sơ không khớp, khóa vào Top-10 chỉ nhờ lượt chuyển
  tiếp (6/740) – dùng để giải thích điều λ cao gây ra (xem 2.4).
- **Kiểm chứng:** ẩn khóa cuối *Databases and SQL for Data Science with Python* → hệ thống xếp đúng khóa này **#1**
  (điểm 58,42), bằng chứng: “Sau *Data Science Methodology*, 141/877 lượt học tiếp (16%) đã chọn khóa này”.

### 2.2 Người học 2 – UX / Graphic Design (`learner217905611`)

**Lịch sử học:** Build Dynamic User Interfaces (UI) for Websites → Design a User Experience for Social Good & Prepare
for Jobs → Foundations of User Experience (UX) Design → Create High-Fidelity Designs and Prototypes in Figma → Start the
UX Design Process: Empathize, Define, and Ideate → Build Wireframes and Low-Fidelity Prototypes.

**Top-10 (các khóa nên chỉ vào khi demo):**

| # | Khóa học | Điểm | Điểm nhấn trong Why |
|---|---|---|---|
| 1 | **Conduct UX Research and Test Early Concepts** | 60,27 | **Khóa 4/7 chuỗi Google UX Design**, khóa 3 đã học; “Sau *Build Wireframes…*, **187/354 lượt (53%)** học tiếp khóa này”; đủ **14/14** kỹ năng đầu vào |
| 2 | **Fundamentals of Graphic Design** | 1,10 | Ngành Art “rất sát – **hạng 16**/4.108”; nghề Graphic Designers “rất sát – hạng 80” |
| 7 | Learn HTML and CSS | 0,36 | Nghề “khá sát – hạng 214”; sở thích “khá sát” |
| 10 | Visual Elements of User Interface Design | 0,31 | Nghề Graphic Designers “rất sát – **hạng 15**”; trùng sở thích Design and Product; khóa 1/4 chuỗi *UI / UX Design* |

Các khóa còn lại (#3–#6, #8–#9): Foundations of Digital Marketing and E-commerce, Introduction to Social Media
Marketing, Brand Management, Technical Support Fundamentals, Tools for Data Science, Teach English Now! – đều có rất ít
lượt chuyển tiếp (1–4 lượt).

**Giải thích:**

- Ví dụ rõ nhất về **gợi ý theo chuỗi khóa học**: người học đã học khóa 1, 2, 3, 5, 6, 7 của chứng chỉ Google UX Design,
  chỉ còn thiếu **khóa 4** → hệ thống đề xuất đúng khóa 4 ở #1. Hơn một nửa người học đi đúng con đường này (53%). Panel Why có đủ 3 loại bằng chứng: Markov
  (chuyển tiếp), Chuỗi (khóa trước đã học) và Kỹ năng tiên quyết (14/14).
- Khóa #2 cho thấy **vai trò của hồ sơ**: *Fundamentals of Graphic Design* gần như không có lượt chuyển tiếp (2/354)
  nhưng khớp rất sát cả ngành Art lẫn nghề Graphic Designers nên vẫn đứng #2.
- **Kiểm chứng:** ẩn khóa cuối *Build Wireframes and Low-Fidelity Prototypes* → hệ thống xếp đúng khóa này **#1**: khóa
  3/7 của chuỗi, “Sau *Start the UX Design Process…*, 250/452 lượt (55%) học tiếp khóa này”.

### 2.3 Người học 3 – IT Support (`learner217907663`)

**Lịch sử học:** System Administration and IT Infrastructure Services → Technical Support Fundamentals → The Bits and
Bytes of Computer Networking → Operating Systems and You: Becoming a Power User (khóa 4, 1, 2, 3 của chứng chỉ Google
IT Support).

**Top-10 (các khóa nên chỉ vào khi demo):**

| # | Khóa học | Điểm | Điểm nhấn trong Why |
|---|---|---|---|
| 1 | **IT Security: Defense against the digital dark arts** | 62,89 | **Khóa 5/5 – khóa cuối chuỗi Google IT Support**; “Sau *Operating Systems and You*, **441/1.670 lượt (26%)**…”; nghề “rất sát – hạng 61”; **trùng sở thích Security**; đủ **17/17** kỹ năng đầu vào |
| 2 | **Crash Course on Python** | 2,15 | Khóa 1/6 chuỗi **Google IT Automation with Python** (chứng chỉ tiếp theo); ngành “rất sát – hạng 169”; trùng sở thích Support and Operations |
| 3 | Introduction to the Internet of Things and Embedded Systems | 1,00 | Ngành Computer Engineering: “systems, computer hardware, software” |
| 10 | **Foundations of Cybersecurity** | 0,62 | Khóa nhập môn an ninh mạng – khớp sở thích Security |

Các khóa còn lại (#4–#9): Foundations of Project Management, Introduction to HTML5, What is Data Science?,
Introduction to Social Media Marketing, Tools for Data Science, Municipal Solid Waste Management in Developing
Countries – mỗi khóa chỉ có 4–6 lượt chuyển tiếp.

**Giải thích:**

- Hồ sơ rất nhất quán: ngành Kỹ thuật máy tính, nghề **Computer User Support Specialists** (hỗ trợ kỹ thuật), sở thích
  Security + Support and Operations, lịch sử là 4/5 khóa Google IT Support.
- Khóa #1 hoàn tất chứng chỉ và **trùng sở thích Security**; khóa #2 mở đầu chứng chỉ kế tiếp thường gặp (IT Automation
  with Python) – đúng lộ trình nghề nghiệp của người làm hỗ trợ IT.
- λ = 0,985 (cao nhất trong 3 người) vì các khóa Google IT Support có rất nhiều lượt chuyển tiếp (1.670 lượt sau
  *Operating Systems and You*).
- **Kiểm chứng:** ẩn khóa cuối *Operating Systems and You* → hệ thống xếp đúng khóa này **#1** (khóa 3/5, “Sau *The Bits
  and Bytes of Computer Networking*, **1.084/1.859 lượt (58%)** học tiếp khóa này”), *IT Security* lùi xuống #2.

#### Kiểm chứng trực tiếp trên giao diện (tùy chọn, ~1 phút)

Đã chạy thử ngày 18/12/2026 trên tài khoản này và khôi phục nguyên trạng.

1. **Learning History** → dòng *Operating Systems and You: Becoming a Power User* → menu → **Mark as Not Learned**.
2. **Recommendations** → khóa này lên **#1** (điểm 60,3), *IT Security* xuống #2.
3. Quay lại **Learning History** → **Mark completed** để khôi phục (bản ghi gốc – ngày học, đánh giá – vẫn giữ nguyên vì
   Not Learned không xóa dữ liệu).

### 2.4 Điểm cần nói trung thực

- Với cả 3 người, các khóa đầu bảng rất thuyết phục; **đuôi danh sách** (Markov chỉ 1–6 lượt) đôi khi lẫn khóa phổ biến
  ngoài lĩnh vực. Nguyên nhân: λ ≈ 0,94–0,99 nên phần hồ sơ chỉ còn 0,7–3% trọng số; khi Markov gần như hòa nhau thì
  khác biệt nhỏ về số lượt vẫn lấn át tín hiệu hồ sơ. Hướng cải tiến: chặn λ theo độ tin cậy của từng khóa ứng viên
  thay vì theo người dùng.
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
| Sau bước 5 (thêm 1 khóa) | 0,956 | **9** / 5 / 6 – Hybrid gần như trùng với Markov |

## Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Sao web có 4.114 khóa mà báo cáo đánh giá trên 278 khóa? | 278 khóa là tập đánh giá (cần lượt học dày); 4.114 là danh mục phục vụ. BGE-M3/BM25 tính từ văn bản, XGBoost gộp theo độ tương đồng, Markov đếm từ DB → áp dụng cho khóa mới không cần huấn luyện lại. Chất lượng trên 4.114 khóa chưa đo chính thức (xem mục “Vì sao web dùng 4.114 khóa…”) |
| Số `#N` trên thẻ là gì? | Thứ hạng trong Top-10 sau khi loại khóa không đủ điều kiện; thứ tự đúng bằng thứ tự điểm Hybrid |
| Vì sao thêm 1 khóa học mà danh sách đổi gần hết? | λ = n_u/(n_u+μ): khóa đã học có 1.086 lượt chuyển tiếp nên λ = 0,956 – hệ thống tin hành vi thật hơn hồ sơ khai báo. Khóa ít dữ liệu thì λ nhỏ và hồ sơ vẫn chiếm ưu thế |
| Vì sao chỉ thêm ngành mà kết quả còn lẫn khóa toán/thuật toán? | Ngành được biểu diễn bằng định nghĩa CIP 2020, vốn rất rộng (thống kê, khoa học máy tính, mô hình toán…). Mục tiêu nghề (mô tả O*NET) cụ thể hơn nên làm danh sách sát hẳn |
| Knowledge & Skills lấy từ đâu? | Từ kỹ năng đạt được (`ky_nang_dat_duoc`) của các khóa Completed / In Progress; người dùng không tự khai báo. Dùng để kiểm tra kỹ năng tiên quyết |
| Không chấm sao thì có ảnh hưởng không? | Không. Gợi ý chỉ dùng trạng thái đã học và thứ tự thời gian, không dùng số sao |
| Not Learned khác xóa lịch sử thế nào? | Not Learned giữ nguyên bản ghi (ngày, rating, nguồn) để truy vết và khôi phục, nhưng loại khỏi mọi tính toán “đã học” |
| μ, β lấy ở đâu? | Chọn trên tập validation trong notebook (`BaoCao54_Final_can_bang.ipynb`, mục 3b): μ = 50, β = 0,5 |
