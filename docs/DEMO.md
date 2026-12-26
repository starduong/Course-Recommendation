# Kịch bản demo trước hội đồng

> Cập nhật 26/12/2026 · **nhánh `catalog-278`** · phiên bản mô hình `hybrid-lambda-20261225-141451` (công thức λ có
> trần λmax = 0,55; μ = 100, β = 0,5) · điểm hiển thị là **z chuẩn hóa về (−1; 1)** · danh mục **278 khóa** ·
> **20.544 người học, 97.719 lượt học** của `data_Final_can_bang`. Bản 4.114 khóa (nhánh `main`) có kịch bản riêng
> trong DEMO.md của nhánh đó.
> Mọi danh sách và câu giải thích dưới đây là **kết quả chạy thật** trên engine của hệ thống (Top-10, chế độ Hybrid).
> Engine là tất định: cùng hồ sơ + cùng lịch sử → cùng danh sách. Mỗi tài khoản thử bấm *Completed* đều cộng thêm lượt
> học vào Markov, nên xóa tài khoản thử sau khi tập dượt.

## Công thức cần nhớ khi giải thích

```
Điểm Hybrid = λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25        β = 0,5
λ = 0,55 · n_u / (n_u + μ)                                                μ = 100
```

- **z** = điểm chuẩn hóa z-score trên các khóa chưa học (0 = mức trung bình), rồi **chia cho |z| lớn nhất của lần gợi ý
  đó và nhân 0,998**. Nhờ vậy mọi z và điểm Hybrid nằm trong (−1; 1): **0,998** = khóa nổi bật nhất ở một thành phần,
  **0** = mức trung bình, **âm** = dưới trung bình. Cả ba thành phần chia cùng một số nên thứ tự, λ, β và tỉ lệ đóng góp
  không đổi; không khóa nào đạt đúng ±1.
- **n_u** = số lượt chuyển tiếp (khóa A → khóa B) trên hệ thống xuất phát từ các khóa người dùng đã học.
  Chưa học khóa nào → n_u = 0 → λ = 0 → chỉ dùng nội dung (BGE-M3 + BM25, mỗi bên 0,5).
- **Trần λmax = 0,55:** Markov chiếm tối đa 55% trọng số, hồ sơ và nội dung luôn giữ ít nhất 45%. Lịch sử có hàng trăm đến
  hàng nghìn lượt chuyển tiếp cho λ ≈ 0,46–0,53 (trên tập test λ trung vị 0,46).
- **μ = 100, β = 0,5:** với trần 0,55, chọn trên validation theo đúng giao thức ô 25 của notebook (lưới μ 1–1.000,
  β 0–1). Test nDCG@10 0,5548, cao hơn bản không trần (0,5533) và lưới gốc của notebook (0,5507) – xem
  [CATALOG_278.md](CATALOG_278.md) §1.1.
- **BGE-M3** (ngữ nghĩa) và **BM25** (từ khóa) so khớp 3 phần hồ sơ (ngành, sở thích, mục tiêu nghề) và các khóa đã học
  với 6 phần của khóa học, gộp 54 ô bằng XGBoost.
- Sau khi xếp điểm, hệ thống **chỉ loại** khóa không đủ điều kiện (đã học, chưa học khóa trước trong chuỗi, thiếu kỹ năng
  đầu vào); các khóa còn lại giữ đúng thứ tự điểm.

## Bản 278 khóa là gì

| | Bản này (nhánh `catalog-278`) |
|---|---|
| Khóa học | 278 = 178 Coursera + 100 Udemy, đúng tập thực nghiệm `data_Final_can_bang` |
| Người học, lượt học | 20.544 người, 97.719 lượt (train / val / test), 14.215 người có hồ sơ |
| Chuỗi khóa học (chứng chỉ) | 14 chuỗi, 82 khóa |
| Markov | 77.172 lượt chuyển tiếp của người học dữ liệu, đếm từ bảng `interactions` |
| Kết quả test (giao thức notebook) | nDCG@10 **0,5548**, HR@10 0,6973, MRR 0,5191 (không trần μ = 150: 0,5533; lưới gốc của notebook μ = 50: 0,5507) |

**Câu trả lời ngắn khi được hỏi "sao web chỉ có 278 khóa":** *bản này giữ đúng danh mục, dữ liệu, công thức và cách chọn
tham số của notebook để số đo trên web và trong báo cáo so được với nhau. Mô hình không gắn vào danh sách khóa cụ thể, nên bản 4.114 khóa (nhánh `main`)
phục vụ danh mục lớn hơn mà không cần huấn luyện lại.*

**Giới hạn cần nói trung thực:**

- **Danh mục hẹp.** Một số chủ đề chỉ có 1–4 khóa (Patient Care 1, Public Health 1, Finance 3, Law 3, Economics 4). Hồ
  sơ thuộc các ngành này nhận Top-10 phần lớn là khóa không liên quan, dù mô hình đúng đến đâu.
- **Đuôi danh sách.** Khi đã có lịch sử, khóa #1 thường là bước tiếp theo có bằng chứng Markov mạnh (z Markov 0,998). Các
  khóa sau gần như không có lượt chuyển tiếp nên được xếp theo phần nội dung (≈ 47–52% trọng số). Phần này kéo các khóa
  khớp hồ sơ lên, nhưng khi danh mục không còn khóa đúng chủ đề thì vẫn lẫn khóa lệch (ví dụ *Wind Energy* ở người học 2,
  *Financial Markets* ở người học 3).
- **Điểm là thang tương đối của từng lần gợi ý** (chia cho |z| lớn nhất của lần đó): so điểm giữa các khóa trong cùng một
  danh sách, không so điểm #1 giữa hai lần gợi ý khác nhau.
- Chi tiết: [CATALOG_278.md](CATALOG_278.md).

## Chuẩn bị

1. Tắt backend/frontend đang chạy (nếu có) rồi nhấp đúp `run.bat`, đợi góc trái dưới hiện **AI engine ready**. Kiểm tra
   nhanh: `http://127.0.0.1:8000/api/recommendations/presets` có 4 chế độ `hybrid, markov, lexical, semantic`.
2. Chuẩn bị **một email chưa từng đăng ký** (ví dụ `demo.hoidong.<ngày>@example.com`). Tài khoản phải mới hoàn toàn thì
   bước 1 mới đúng là cold start.
3. Mở sẵn 2 tab: tab demo và tab trang **Recommendations** của 1 trong 3 tài khoản ở Phần 2 (dự phòng; đăng nhập bằng
   khung *Demo accounts* bên phải trang Log in).

---

## Phần 1 – Người dùng mới: hồ sơ được bổ sung dần từng bước

Hồ sơ dùng xuyên suốt:

| Trường | Giá trị chọn trong danh sách |
|---|---|
| Field of Study | **Data Science, Other** (CIP 30.7099) – chip *Suggested* |
| Career Goal | **Data Scientists** (O*NET 15-2051.00) – chip *Suggested* |
| Interests | **Machine Learning** |
| Khóa đã học | **Tools for Data Science** (IBM) – bấm *Completed* |

> **Văn bản ngành / nghề đã được bổ sung (26/12/2026).** Định nghĩa gốc NCES của 30.7099 chỉ là *"Any instructional
> program in data science not listed above."*. Bản này ghép câu đầu định nghĩa của 30.7101 *Data Analytics, General* với
> 5 chủ đề giảng dạy của 30.7001 *Data Science, General* và 27.0501 *Statistics, General*. Mô tả nghề *Data Scientists*
> được thay bằng 2 task quan trọng nhất của nghề trên O*NET (bước 3). Cả hai được chọn bằng cách quét có hệ thống để
> ngành và ngành + nghề cho **10/10 khóa có *Data* trong tên**, còn khóa AI chỉ xuất hiện khi thêm sở thích Machine
> Learning. Cách làm và số đo: [TAXONOMY.md](TAXONOMY.md) §9.

### Bước 1 – Đăng ký tài khoản, chưa khai báo gì

**Thao tác:** *Sign up* → nhập họ tên, email, mật khẩu → *Create account*. Hệ thống chuyển sang **User Profile**; chưa
điền gì, bấm sang **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Lượt học |
|---|---|---:|
| 1 | Python for Data Science, AI & Development | 1.647 |
| 2 | Technical Support Fundamentals | 1.637 |
| 3 | ChatGPT 6 Astra, Copilot, Midjourney, & DallE - The AI Bible (Udemy) | 1.172 |
| 4 | Tools for Data Science | 1.145 |
| 5 | Excel Skills for Business: Essentials | 1.097 |
| 6 | Foundations of Project Management | 1.004 |
| 7 | Crash Course on Python | 995 |
| 8 | Data Science Methodology | 944 |
| 9 | Introduction to TensorFlow for Artificial Intelligence, Machine Learning, and Deep Learning | 826 |
| 10 | What is Data Science? | 795 |

**Giải thích:**

- Trang hiện nhãn **Cold start**. Chưa có hồ sơ và lịch sử nên điểm cá nhân của mọi khóa bằng 0; hệ thống xếp theo **số
  lượt học** trên hệ thống. Danh sách lẫn nhiều lĩnh vực vì chưa biết gì về người dùng.
- Why của khóa #1, câu *Phổ biến*: "Bạn chưa có hồ sơ và lịch sử học nên điểm cá nhân của mọi khóa bằng 0; thứ tự theo
  số lượt học trên hệ thống: khóa này có 1.647 lượt học; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1."
- Nhấn mạnh **"đủ điều kiện học"**: 6 khóa nhiều lượt học hơn #1 đều là **khóa giữa chuỗi** nên bị loại – *System
  Administration and IT Infrastructure Services* (2.386 lượt, khóa 4/5 Google IT Support), *The Bits and Bytes of
  Computer Networking* (2.221), *Operating Systems and You* (1.962), *Improving Deep Neural Networks* (1.729), *IT
  Security* (1.718), *Convolutional Neural Networks* (1.694). Muốn chỉ tận mắt: tab **Compare** → bảng *λ formula ·
  z-score blend*, các khóa này hiện mờ, gạch ngang.
- Khóa #2 có câu *Chuỗi*: "Khóa thứ 1/5 của chuỗi Google IT Support – khóa mở đầu chuỗi, không cần học khóa trước."

### Bước 2 – Thêm ngành học

**Thao tác:** **User Profile** → *Field of Study* → bấm chip **Data Science, Other** trong hàng *Suggested* (hoặc gõ
`data science` → mục thứ 2 trong danh sách; gõ `data science, other` thì ra ngay mục 1) → *Save* →
**Recommendations**. Rê chuột lên tag vừa chọn: khung hiện **"CIP 2020 definition · expanded"**, nội dung *"A program in
data science that prepares individuals to generate insights from data and identify and predict trends. Includes
instruction in computer databases, trend spotting, regression analysis, data storage, and data representation."* và dòng
nghiêng nêu nguồn *"Built from CIP 2020 definitions of related programs: 30.7101 Data Analytics, General, with instruction
topics of 30.7001 Data Science, General and 27.0501 Statistics, General."*

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 |
|---|---|---:|---:|---:|
| 1 | Tools for Data Science | 0,7109 | 0,611 | 0,810 |
| 2 | Data Analytics Course with Generative AI (Udemy) | 0,6934 | 0,590 | 0,797 |
| 3 | The Data Scientist's Toolbox | 0,6382 | 0,644 | 0,632 |
| 4 | Build Data Lakes and Data Warehouses on Google Cloud | 0,5909 | 0,472 | 0,710 |
| 5 | Introduction to Data Science in Python | 0,5854 | 0,401 | 0,770 |
| 6 | Statistics for Data Science and Business Analysis (Udemy) | 0,5715 | 0,332 | 0,810 |
| 7 | Data Science Math Skills | 0,5573 | 0,512 | 0,602 |
| 8 | SQL for Data Science | 0,5537 | 0,297 | 0,810 |
| 9 | Python for Data Science, AI & Development | 0,5364 | 0,455 | 0,618 |
| 10 | Introduction to Data Analytics | 0,5324 | 0,268 | 0,797 |

**Giải thích:**

- Nhãn Cold start biến mất; λ vẫn = 0 (chưa học khóa nào) nên điểm = 0,5·z_BGE-M3 + 0,5·z_BM25. Ví dụ #1:
  0,5 × 0,611 + 0,5 × 0,810 = 0,711.
- Ngành được biểu diễn bằng định nghĩa ở trên. **Cả 10 khóa đều có *Data* trong tên**, không có khóa lạc đề và không có
  khóa AI thuần. Hai khóa có chữ AI (#2 *Data Analytics Course with Generative AI*, #9 *Python for Data Science, AI &
  Development*) là khóa dữ liệu. BM25 dẫn dắt (z BM25 0,60–0,81, phần lớn cao hơn z BGE-M3) vì mô tả khóa chứa đúng các
  từ *data science*, *databases*, *regression*.
- Why của khóa #1, câu *Ngành học*: "rất sát – mô tả của khóa gần ngành của bạn; từ khóa chung: data science, computer,
  identify", thanh bên dưới ghi **cosine BGE-M3 0.68**. Why của #2: "khá sát – kỹ năng đạt được của khóa gần ngành của
  bạn; từ khóa chung: data, analysis, insights, generate" (thanh cosine 0.67). Câu chỉ ghi mức bằng chữ; con số nằm trên
  thanh.
- **Luật lọc đã hoạt động:** *Machine Learning: Classification* (vị trí 1 theo điểm), *Getting and Cleaning Data* (vị trí
  2), *Machine Learning Foundations: A Case Study Approach* (vị trí 5), *Capstone: Retrieving, Processing, and Visualizing
  Data with Python* (vị trí 6), *Using Databases with Python* (vị trí 8) là khóa giữa chuỗi; *Neural Networks and Deep
  Learning* (vị trí 9) thiếu kỹ năng đầu vào.
- **So với bước 1:** giữ 2/10 khóa (*Tools for Data Science*, *Python for Data Science, AI & Development*); danh sách
  chuyển hẳn từ "phổ biến nói chung" sang lĩnh vực dữ liệu.

### Bước 3 – Thêm mục tiêu nghề nghiệp

**Thao tác:** *Career Goal* → bấm chip **Data Scientists** trong hàng *Suggested* (hoặc gõ `data scientist`) → *Save* →
**Recommendations**. Rê chuột lên tag vừa chọn: khung hiện **"O*NET occupation description · expanded"**, nội dung là 2
task quan trọng nhất của nghề trên O*NET (*"Analyze, manipulate, or process large sets of data using statistical
software. Test, validate, and reformulate models to ensure accurate prediction of outcomes of interest."*) và dòng nguồn
*"The two most important core O\*NET tasks of the occupation (replacing the O\*NET description)."*

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 | Hạng ở bước 2 |
|---|---|---:|---:|---:|---|
| 1 | Tools for Data Science | 0,5513 | 0,417 | 0,685 | 1 |
| 2 | Data Analytics Course with Generative AI | 0,4828 | 0,357 | 0,609 | 2 |
| 3 | Python for Data Science, AI & Development | 0,4650 | 0,363 | 0,567 | 9 ↑ |
| 4 | Introduction to Data Science in Python | 0,4521 | 0,551 | 0,354 | 5 ↑ |
| 5 | SQL for Data Science | 0,4202 | 0,298 | 0,543 | 8 ↑ |
| 6 | **Foundations: Data, Data, Everywhere** | 0,4132 | 0,448 | 0,379 | mới |
| 7 | **Excel Fundamentals for Data Analysis** (Udemy) | 0,4118 | 0,582 | 0,242 | mới |
| 8 | Data Science Math Skills | 0,4004 | 0,328 | 0,473 | 7 ↓ |
| 9 | **Data Science Methodology** | 0,3612 | 0,192 | 0,530 | mới |
| 10 | Introduction to Data Analytics | 0,3585 | 0,180 | 0,537 | 10 |

**Giải thích:**

- Mục tiêu nghề được biểu diễn bằng văn bản nghề ở trên: **xử lý dữ liệu bằng phần mềm thống kê, kiểm định mô hình dự
  đoán**. Why của #1 có **2 câu hồ sơ**: *Ngành học* "rất sát – … từ khóa chung: data science, computer, identify" (thanh
  cosine 0.68) và *Mục tiêu nghề* "khá sát – mô tả của khóa gần mục tiêu nghề của bạn; từ khóa chung: data, statistical,
  software, sets" (thanh cosine 0.63). Why của #9 *Data Science Methodology*, câu nghề: "khá sát – kỹ năng đạt được của khóa
  gần mục tiêu nghề của bạn; từ khóa chung: data, analyze, process, models".
- **Vẫn 10/10 khóa có *Data* trong tên, không có khóa AI thuần.** Vào Top-10: *Foundations: Data, Data, Everywhere*, *Excel
  Fundamentals for Data Analysis*, *Data Science Methodology*. Rời Top-10: *The Data Scientist's Toolbox*, *Build Data
  Lakes…*, *Statistics for Data Science…*. Khóa có điểm nghề cao (*Python for Data Science, AI & Development*,
  *Introduction to Data Science in Python*) được đẩy lên.
- **Vì sao văn bản nghề là 2 task (26/12/2026):** mô tả gốc O*NET có câu *"Apply data mining, data modeling, natural
  language processing, and machine learning…"*, kéo *Introduction to Artificial Intelligence (AI)* lên #3 dù hồ sơ chưa nói
  gì về AI. Bản mới là 2 task có độ quan trọng cao nhất của chính nghề này (83 và 81/100 trên O*NET). Đo trên **92 học viên
  dataset có nghề Data Scientists**: nDCG@10 0,6300 → 0,6247 (KTC95% [−0,0157; +0,0018], chứa 0 – không khác biệt có ý
  nghĩa) ([TAXONOMY.md](TAXONOMY.md) §9).
- **So với bước 2:** giữ 7/10 khóa. (Điểm của hai bước không so trực tiếp được: mỗi lần gợi ý được chia cho |z| lớn nhất
  của chính lần đó.)
- Khóa hợp hơn nữa bị **luật lọc** chặn: *Process Data from Dirty to Clean* (vị trí 1 theo điểm) là khóa 4 chuỗi Google
  Data Analytics; *Data Analysis with Python* (vị trí 2) **thiếu 2/2 kỹ năng Python Programming, Jupyter**; *Python and
  Statistics for Financial Analysis* (vị trí 3), *Probability, Statistical Inference and Regression Analysis* (vị trí 4)
  thiếu kỹ năng đầu vào. Ghi nhớ *Data Analysis with Python*: khóa này được mở khóa ở bước 5.
- Danh sách này **giống hệt** kết quả của cặp chip gợi ý *Data Science, Other + Data Scientists* ở mục 1.7.

### Bước 4 – Thêm sở thích

**Thao tác:** *Interests* chọn chip **Machine Learning** → *Save* → **Recommendations**. (Danh sách sở thích lấy từ chủ đề
khóa học trong danh mục; không có mục riêng "Artificial Intelligence" – các khóa AI được gắn chủ đề *Machine Learning*.)

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 / z BM25 | Hạng ở bước 3 |
|---|---|---:|---|---|
| 1 | Introduction to Data Science in Python | 0,6825 | **0,935** / 0,430 | 4 ↑ |
| 2 | Tools for Data Science | 0,6567 | 0,582 / 0,731 | 1 ↓ |
| 3 | Data Analytics Course with Generative AI | 0,5657 | 0,452 / 0,680 | 2 ↓ |
| 4 | Data Science Math Skills | 0,5399 | 0,498 / 0,582 | 8 ↑ |
| 5 | Excel Fundamentals for Data Analysis | 0,5357 | 0,787 / 0,284 | 7 ↑ |
| 6 | **AI Agents 101: Foundations of AI Agents** (Udemy) | 0,5284 | 0,520 / 0,537 | mới |
| 7 | SQL for Data Science | 0,5243 | 0,506 / 0,543 | 5 ↓ |
| 8 | Python for Data Science, AI & Development | 0,4948 | 0,419 / 0,571 | 3 ↓ |
| 9 | **AI For Everyone** | 0,4530 | 0,371 / 0,535 | mới |
| 10 | Data Science Methodology | 0,4512 | 0,366 / 0,537 | 9 ↓ |

**Giải thích:**

- **Khóa AI thuần xuất hiện đúng lúc người dùng nói mình quan tâm Machine Learning:** *AI Agents 101* (#6) và *AI For
  Everyone* (#9) vào Top-10. Why của *AI For Everyone*, câu *Sở thích*: "khá sát – tên khóa gần sở thích của bạn; từ khóa
  chung: machine" (thanh cosine 0.62); câu nghề chỉ "có liên quan" (cosine 0.59). Why của *AI Agents 101*: ngành, nghề, sở
  thích đều "có liên quan" – khóa vào nhờ cộng cả ba phần hồ sơ. Rời Top-10: *Foundations: Data, Data, Everywhere*,
  *Introduction to Data Analytics*.
- Sở thích là phần hồ sơ thứ 3; điểm #1 lên 0,683. *Introduction to Data Science in Python* có z BGE-M3 cao nhất (0,935).
- **Thông điệp của bước 2 → 3 → 4:** hệ thống không tự đoán người học "Data Scientists" muốn học AI. Ngành và nghề cho
  danh sách thuần dữ liệu; khóa AI chỉ xuất hiện khi hồ sơ có tín hiệu AI (sở thích Machine Learning). Luồng này được khóa
  bằng test tự động `test_demo_flow_ai_courses_follow_the_machine_learning_interest` (backend/tests/test_api.py): chỉ
  ngành, chỉ nghề, ngành + nghề đều phải có 10/10 khóa chứa chữ *data*; thêm Machine Learning phải có khóa AI thuần.
- **So với bước 3:** **giữ 8/10 khóa**, thay 2 khóa và sắp xếp lại. *Profile checklist* lúc này hiện **75%** (đủ 3/4 mục:
  ngành, nghề, sở thích); mục còn lại là lịch sử học, nên hồ sơ lên **100%** sau bước 5.
- Vẫn bị chặn: *Python and Statistics for Financial Analysis* (vị trí 1), *Data Analysis with Python* (vị trí 2) vì thiếu
  kỹ năng đầu vào; *Process Data from Dirty to Clean* (vị trí 3), *Machine Learning: Classification* (vị trí 4) là khóa
  giữa chuỗi.

### Bước 5 – Thêm lịch sử học 1 khóa

**Thao tác:** **Courses** → tìm `Tools for Data Science` (khóa #2 ở danh sách bước 4) → mở khóa → bấm **Completed** →
**Recommendations** (Profile checklist lên 100%). Không cần chấm sao: số sao không ảnh hưởng đến gợi ý. (Có thể mở **User
Profile → Knowledge & Skills** trước để thấy các kỹ năng vừa đạt: Python Programming, Jupyter, Data Science, GitHub…)

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Bằng chứng chuyển tiếp |
|---|---|---:|---:|---|---|
| 1 | Data Science Methodology | 0,6079 | **0,998** | 0,198 / 0,229 | 541/1.065 lượt (**51%**) |
| 2 | Python for Data Science, AI & Development | 0,2957 | 0,364 | 0,212 / 0,240 | 200/1.065 (19%) |
| 3 | **Data Analysis with Python** | 0,1214 | 0,063 | 0,210 / 0,150 | 38/1.065 (3,6%) – vừa mở khóa 2/2 kỹ năng |
| 4 | **Data Visualization with Python** | 0,1125 | 0,047 | 0,159 / 0,199 | 29/1.065 (2,7%) – vừa mở khóa 2/2 kỹ năng |
| 5 | The Data Scientist's Toolbox | 0,0849 | 0,002 | 0,159 / 0,178 | 5/1.065 |
| 6 | **What is Data Science?** | 0,0831 | 0,049 | 0,101 / 0,135 | 30/1.065 (2,8%) |
| 7 | SQL for Data Science | 0,0819 | 0,000 | 0,180 / 0,149 | 4/1.065 |
| 8 | Introduction to Data Analytics | 0,0711 | −0,003 | 0,141 / 0,152 | 2/1.065 |
| 9 | Introduction to Data Science in Python | 0,0668 | −0,007 | 0,147 / 0,137 | 0 |
| 10 | Introduction to Programming with MATLAB | 0,0525 | −0,007 | 0,130 / 0,096 | 0 – MATLAB là *Hot Technology* của nghề Data Scientists trên O*NET |

**Giải thích:**

- Trên hệ thống có **1.065 lượt học tiếp** sau *Tools for Data Science* → n_u = 1.065 → **λ = 0,55 × 1.065 / (1.065 + 100)
  = 0,503**. Trọng số Markov từ 0 lên 0,503; mỗi thành phần nội dung còn 0,249. Thông điệp: *khi đã có hành vi học thật
  của hàng nghìn người, hành vi trở thành tín hiệu lớn nhất, nhưng hồ sơ vẫn giữ gần một nửa trọng số.*
- Why của khóa #1: câu *Xếp hạng* "Điểm Hybrid = 0.608; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1" và câu
  *Khóa đã học* "Sau *Tools for Data Science*, **541/1.065 lượt học tiếp (51%)** trên hệ thống đã chọn khóa này", kèm "nội
  dung gần với khóa này (cosine 0.80); cùng kỹ năng: Data Science, Jupyter". Nếu hội đồng hỏi điểm tính thế nào: tab
  **Compare** → bảng *λ formula · z-score blend*: 0,503 × 0,998 + 0,249 × 0,198 + 0,249 × 0,229 = 0,502 + 0,049 + 0,057 =
  0,608.
- **Đọc z:** z Markov 0,998 = mức cao nhất có thể trong lần gợi ý này (khóa được chọn tiếp nổi bật nhất). Khoảng cách điểm
  đọc được trực tiếp: #1 (0,608) gấp đôi #2 (0,296) và gấp 5 lần #3 (0,121).
- Các khóa đầu là các khóa của chương trình **IBM Data Science** (What is Data Science? → Tools for Data Science → Data
  Science Methodology → Python for Data Science → Data Analysis with Python → Data Visualization with Python). **What is
  Data Science?** vào Top-10 ở #6: Why ghi ngành "rất sát – nội dung chương trình của khóa gần ngành của bạn; từ khóa chung:
  data science, data storage, analysis, insights" (thanh cosine 0.71, hạng 2/277) và sở thích "trùng chủ đề của khóa
  (Machine Learning)".
- **Kỹ năng tiên quyết được mở khóa:** *Data Analysis with Python* (bị chặn ở bước 3–4) và *Data Visualization with
  Python* thiếu Python Programming, Jupyter khi chưa học gì. Giờ Why ghi "Khóa yêu cầu 2 kỹ năng đầu vào (Python
  Programming, Jupyter) – bạn đã đáp ứng đủ 2/2 (theo kỹ năng của các khóa bạn đã học)": kỹ năng đến từ khóa vừa hoàn
  thành. Why của *Data Analysis with Python* còn ghi nghề "rất sát – kỹ năng đạt được của khóa gần mục tiêu nghề của bạn;
  từ khóa chung: data, statistical, models, analyze" (thanh cosine 0.72, hạng 3/277).
- **Hành vi lấn át khóa khớp hồ sơ:** *Introduction to Data Analytics* lùi xuống #8 vì chỉ 2/1.065 người học tiếp khóa này
  sau *Tools for Data Science*; khóa vẫn ở Top-10 nhờ phần nội dung (≈ 50% trọng số) – tác dụng của trần λmax = 0,55. Hai
  khóa AI của bước 4 rời Top-10 vì gần như không ai học chúng ngay sau *Tools for Data Science*.
- **#10 không có lượt chuyển tiếp nào:** *Introduction to Programming with MATLAB* vào nhờ nội dung – ngành "rất sát"
  (cosine 0.68), cùng kỹ năng *Computer Programming Tools* với khóa vừa học. MATLAB nằm trong danh sách *Hot Technologies*
  của nghề Data Scientists trên O*NET.
- **Luật lọc vẫn chặn** các bước tiếp theo khác: *Databases and SQL for Data Science with Python* (vị trí 3 theo điểm,
  thiếu 1/2 kỹ năng Analytics), *Machine Learning with Python* (vị trí 6, thiếu 5/6), *Applied Data Science Capstone* (vị
  trí 12, thiếu 5/6).
- **So với bước 4:** giữ 4/10 khóa nhưng thứ tự đổi hẳn. *Tools for Data Science* biến mất khỏi danh sách (đã học → bị
  loại).

### 1.6 Tóm tắt thay đổi qua 5 bước

| Bước | Dữ liệu người dùng | λ | Tín hiệu dẫn dắt | Khóa có *Data* trong tên | Khóa AI thuần | Điểm #1 | Giữ lại so với bước trước |
|---|---|---:|---|---:|---|---:|---|
| 1 | Không có gì | 0 | Độ phổ biến (cold start) | 4/10 | 2 (#3 *ChatGPT…*, #9 *TensorFlow…*) | 0 | – |
| 2 | + Ngành học (Data Science, Other) | 0 | BM25 + BGE-M3 (định nghĩa ngành) | **10/10** | **0** | 0,711 | 2/10 |
| 3 | + Mục tiêu nghề (Data Scientists) | 0 | BM25 + BGE-M3 (task nghề O*NET) | **10/10** | **0** | 0,551 | 7/10 |
| 4 | + Sở thích (Machine Learning) | 0 | BM25 + BGE-M3 | 8/10 | **2** (#6, #9) | 0,683 | 8/10 |
| 5 | + 1 khóa đã học (Tools for Data Science) | 0,503 | Markov (chuỗi học) + nội dung | 9/10 (+ MATLAB) | 0 | 0,608 | 4/10 |

"Khóa AI thuần" = tên có *AI / Artificial Intelligence / ChatGPT / Generative…* nhưng **không** có chữ *data*. Khóa như
*Data Analytics Course with Generative AI*, *Python for Data Science, AI & Development* là khóa dữ liệu. Điểm #1 nằm trong
(−1; 1) ở mọi bước; mỗi bước có thang riêng (chia cho |z| lớn nhất của bước đó), nên cột này chỉ để đọc khoảng cách trong
từng danh sách, không để so giữa các bước.

Câu chốt: *ngành* định hướng lĩnh vực, *nghề* làm danh sách sát mục tiêu (dữ liệu thuần), *sở thích* thêm đúng phần người
học nói mình quan tâm (AI), *lịch sử học* chuyển sang gợi ý "bước tiếp theo" dựa trên hành vi của hàng nghìn người học
thật, trong khi hồ sơ vẫn giữ ít nhất 45%.

> **Lưu ý khi demo bước 5:** khóa lịch sử phải là khóa **có nhiều dữ liệu chuyển tiếp**. Khóa ít người học tiếp cho λ nhỏ
> (ví dụ 2 lượt → λ = 0,55 × 2/102 ≈ 0,011), danh sách gần như chỉ dựa vào hồ sơ và thay đổi ít.

### 1.7 Chip *Suggested*: 3 ngành và 3 nghề bấm là ra gợi ý đúng chủ đề

Trong **User Profile**, dưới ô *Field of Study* và *Career Goal* có hàng chip **Suggested** (3 chip mỗi bên). Đây là các
lựa chọn **đã được kiểm thử**: với người dùng mới chỉ chọn đúng 1 mục đó (chưa có nghề/sở thích/lịch sử), Top-10 nhìn
tên là thấy đúng chủ đề. Dùng khi hội đồng muốn thử nhanh một hồ sơ khác: tạo tài khoản mới (hoặc xóa hết hồ sơ) → bấm
1 chip → *Save* → **Recommendations**.

**Cách chọn (chạy thật trên engine, người dùng mới, chỉ chọn 1 mục, Top-10 chế độ Hybrid):**

1. Quét **toàn bộ 559 ngành CIP** thuộc các nhóm có khóa học (11 Máy tính, 30 Liên ngành, 52 Kinh doanh, 09 Truyền
   thông, 50 Nghệ thuật, 42 Tâm lý, 27 Toán, 23 Tiếng Anh, 16 Ngoại ngữ, 13 Giáo dục) và **349 nghề O*NET** (nhóm 15 Máy
   tính–Toán, 13 Kinh doanh–Tài chính, 11 Quản lý, 27 Thiết kế–Truyền thông, 25 Giáo dục, 19 Khoa học, 41 Bán hàng).
2. Chấm **độ tập trung chủ đề** của Top-5, rồi đọc tay **tên** 10 khóa: #1 và #2 phải nhìn tên là thấy đúng chủ đề, ít
   nhất 4/5 khóa đầu đúng chủ đề; ưu tiên tên ngành/nghề hội đồng dễ nhận ra và 3 lĩnh vực khác nhau (dữ liệu, lập trình,
   kinh doanh).
3. **Bổ sung văn bản (26/12/2026):** với từng chip, thử các văn bản lấy từ NCES CIP 2020 / O*NET 31.0 và giữ văn bản cho
   **nhiều khóa có tên chứa từ của ngành / nghề nhất** mà không kéo khóa lạc đề lên đầu. Năm chip đổi văn bản: 30.7099,
   11.0299, 52.1402, Web Developers, Data Scientists. Riêng cặp dữ liệu được quét thêm để chỉ ngành, chỉ nghề và cặp đều
   cho 10/10 khóa có *Data* trong tên, không có khóa AI thuần cho tới khi chọn sở thích Machine Learning. Một chip giữ
   nguyên: Online Merchants. Khi rê chuột lên thẻ đã chọn,
   văn bản bổ sung có nhãn *expanded* và dòng nêu nguồn. Chi tiết, bảng trước/sau: [TAXONOMY.md](TAXONOMY.md) §9.
4. Khóa lại bằng test tự động `test_suggested_choices_give_on_topic_recommendations` (backend/tests/test_api.py): cả 6
   chip, #1 và #2 đúng chủ đề, ≥ 4/5 khóa đầu đúng chủ đề. Danh sách chip cố định ở `SUGGESTED_FIELDS`,
   `SUGGESTED_CAREERS` (backend/app/services/course_service.py).

Nhãn là **Suggested** (không phải *Popular*) vì đây là danh sách chọn có chủ đích, không phải đếm số người chọn.

| Chip | Khóa có tên đúng ngành / nghề trong Top-10 | Trước khi bổ sung văn bản |
|---|---:|---:|
| Data Science, Other | **10/10**, 0 khóa AI thuần | 6/10 |
| Computer Programming, Other | 9/10 (lệch: #1 *Tools for Data Science*) | 9/10 (lệch: #5 *Technical Support Fundamentals*) |
| Marketing Research | 3/10 (8/10 thuộc lĩnh vực Business) | 2/10 |
| Data Scientists | **10/10**, 0 khóa AI thuần | 9/10 + #3 *Introduction to Artificial Intelligence* |
| Web Developers | 9/10 | 5/10 |
| Online Merchants | 4/10 | 4/10 |
| Cặp Data Science, Other + Data Scientists | **10/10**, 0 khóa AI thuần | 9/10 + #3 *Introduction to Artificial Intelligence* |
| Cặp Computer Programming, Other + Web Developers | 10/10 | 9/10 |
| Cặp Marketing Research + Online Merchants | 4/10 | 4/10 |

#### Field of Study – 3 chip (chỉ chọn ngành, λ = 0)

**30.7099 Data Science, Other** (= bước 2 ở trên)

| # | Khóa học | Điểm |
|---|---|---:|
| 1 | Tools for Data Science | 0,7109 |
| 2 | Data Analytics Course with Generative AI | 0,6934 |
| 3 | The Data Scientist's Toolbox | 0,6382 |
| 4 | Build Data Lakes and Data Warehouses on Google Cloud | 0,5909 |
| 5 | Introduction to Data Science in Python | 0,5854 |
| 6 | Statistics for Data Science and Business Analysis | 0,5715 |
| 7 | Data Science Math Skills | 0,5573 |
| 8 | SQL for Data Science | 0,5537 |
| 9 | Python for Data Science, AI & Development | 0,5364 |
| 10 | Introduction to Data Analytics | 0,5324 |

10/10 khóa có *Data* trong tên; không có khóa AI thuần và không còn khóa lạc đề như bản định nghĩa gốc (*Python Basics*,
*Algorithms, Part I* khớp chữ *program* của "Any instructional program…").

**11.0299 Computer Programming, Other**

Văn bản: *"A program in computer programming and program coding in programming languages such as Python, JavaScript, Java,
C++, C#, Go, Ruby, PHP, Swift."* – dựng từ nghề O*NET 15-1251.00 *Computer Programmers* (task "programming and program
coding" và danh sách *Hot Technologies*).

| # | Khóa học | Điểm | z BGE-M3 / z BM25 |
|---|---|---:|---|
| 1 | Tools for Data Science | 0,7213 | 0,655 / 0,787 |
| 2 | Python and Django Full Stack Web Developer Bootcamp | 0,7007 | 0,674 / 0,727 |
| 3 | Programming Foundations with JavaScript, HTML and CSS | 0,6709 | 0,614 / 0,728 |
| 4 | Introduction to Front-End Development | 0,6708 | 0,536 / 0,805 |
| 5 | Introduction to Programming with MATLAB | 0,6553 | 0,577 / 0,734 |
| 6 | Introduction to TensorFlow for Artificial Intelligence, Machine Learning, and Deep Learning | 0,6453 | 0,510 / 0,781 |
| 7 | Python Basics | 0,6421 | 0,571 / 0,713 |
| 8 | Python OOP : Four Pillars of OOP in Python 3 for Beginners | 0,6308 | 0,517 / 0,745 |
| 9 | Java Tutorial for Complete Beginners | 0,6273 | 0,521 / 0,734 |
| 10 | Crash Course on Python | 0,6077 | 0,502 / 0,713 |

9/10 khóa là lập trình (Python, JavaScript, Java, MATLAB, TensorFlow). #1 *Tools for Data Science* là khóa công cụ của dân
dữ liệu (Jupyter, RStudio, GitHub). Why: "rất sát – kỹ năng đạt được của khóa gần ngành của bạn; từ khóa chung:
programming languages, computer programming, python, java" (thanh cosine 0.72). Bản định nghĩa gốc có *Technical Support
Fundamentals* ở #5. Bị luật lọc chặn: *Java In-Depth* (vị trí 3, thiếu 3/3 kỹ năng), *JavaScript Algorithms and Data
Structures* (vị trí 8, thiếu kỹ năng Javascript), *Using Databases with Python* (vị trí 6, khóa giữa chuỗi).

**52.1402 Marketing Research**

Văn bản: định nghĩa gốc NCES + 1 câu lấy từ danh mục nội dung của chương trình cùng nhóm 52.1404 *Digital Marketing*
(*digital marketing, e-commerce, online consumer psychology, search engine optimization, social media marketing, web
analytics*).

| # | Khóa học | Điểm | z BGE-M3 / z BM25 |
|---|---|---:|---|
| 1 | Foundations of Digital Marketing and E-commerce | 0,6354 | 0,492 / 0,779 |
| 2 | Google SEO Fundamentals | 0,6332 | 0,460 / 0,806 |
| 3 | Information & Digital Literacy for University Success | 0,5981 | 0,499 / 0,697 |
| 4 | Financial Markets | 0,5941 | 0,499 / 0,689 |
| 5 | English for Career Development | 0,5895 | 0,417 / 0,762 |
| 6 | Design Thinking for Innovation | 0,5793 | 0,503 / 0,656 |
| 7 | Brand Management: Aligning Business, Brand and Behaviour | 0,5614 | 0,356 / 0,767 |
| 8 | Business English: Networking | 0,5533 | 0,571 / 0,535 |
| 9 | AI For Everyone | 0,5501 | 0,499 / 0,601 |
| 10 | AI Agents 101: Foundations of AI Agents | 0,5495 | 0,499 / 0,600 |

**#1, #2 là marketing số** (Why của #1: "rất sát …; từ khóa chung: digital marketing, commerce, search engine…", thanh
cosine 0.70; bản gốc có #1 *Successful Negotiation*, #2 *Brand Management*). **Nói trung thực:** chỉ 3/10 khóa có tên
marketing; phần còn lại là kinh doanh chung (8/10 khóa thuộc lĩnh vực Business), #9–#10 là AI. Lý do là **trần của danh
mục**: với người dùng mới chỉ khoảng 5 khóa marketing / e-commerce đủ điều kiện. *Make the Sale…* (vị trí 2), *Think
Outside the Inbox…* (vị trí 5) là khóa giữa chuỗi Google Digital Marketing & E-commerce nên bị loại. Khi demo nên ghép
thêm nghề *Online Merchants* (cặp bên dưới).

#### Career Goal – 3 chip (chỉ chọn nghề, λ = 0)

**15-2051.00 Data Scientists**

Văn bản: 2 task quan trọng nhất của nghề trên O*NET (*"Analyze, manipulate, or process large sets of data using
statistical software. Test, validate, and reformulate models to ensure accurate prediction of outcomes of interest."*),
thay cho mô tả gốc.

| # | Khóa học | Điểm | z BGE-M3 / z BM25 |
|---|---|---:|---|
| 1 | Introduction to Data Science in Python | 0,4373 | 0,669 / 0,205 |
| 2 | Foundations: Data, Data, Everywhere | 0,4069 | 0,466 / 0,347 |
| 3 | Tools for Data Science | 0,3978 | 0,339 / 0,456 |
| 4 | Data Analytics Course with Generative AI | 0,3825 | 0,304 / 0,461 |
| 5 | Python for Data Science, AI & Development | 0,3490 | 0,223 / 0,475 |
| 6 | Introduction to Data Analytics | 0,3385 | 0,330 / 0,347 |
| 7 | Excel Fundamentals for Data Analysis | 0,3312 | 0,513 / 0,149 |
| 8 | SQL for Data Science | 0,3098 | 0,330 / 0,290 |
| 9 | Data Science Math Skills | 0,2900 | 0,246 / 0,334 |
| 10 | The Data Scientist's Toolbox | 0,2878 | 0,462 / 0,114 |

10/10 khóa có *Data* trong tên, không có khóa AI thuần. Mô tả gốc O*NET cho 9 khóa *Data* và #3 *Introduction to
Artificial Intelligence* (do câu "natural language processing, and machine learning"). Bị luật lọc chặn: *Data Analysis
with Python* (vị trí 1) – thiếu kỹ năng đầu vào; *Process Data from Dirty to Clean* (vị trí 2) – khóa giữa chuỗi.

**15-1254.00 Web Developers**

Văn bản: mô tả gốc O*NET + 1 task của nghề (*"Write supporting code for Web applications or Web sites."*) + danh sách *Hot
Technologies* của nghề (HTML, CSS, JavaScript, TypeScript, React, Angular, Node.js, jQuery, PHP, Django, ASP.NET).

| # | Khóa học | Điểm | z BGE-M3 / z BM25 |
|---|---|---:|---|
| 1 | Programming Foundations with JavaScript, HTML and CSS | 0,8968 | 0,796 / 0,998 |
| 2 | Introduction to Front-End Development | 0,7510 | 0,712 / 0,790 |
| 3 | Python and Django Full Stack Web Developer Bootcamp | 0,7394 | 0,653 / 0,826 |
| 4 | NestJS Zero to Hero - Modern TypeScript Back-end Development | 0,4412 | 0,461 / 0,421 |
| 5 | Understanding TypeScript | 0,3583 | 0,260 / 0,457 |
| 6 | Modern React with Redux | 0,3083 | 0,331 / 0,285 |
| 7 | Practical PHP: Master the Basics and Code Dynamic Websites | 0,2698 | 0,211 / 0,328 |
| 8 | Introduction to TypeScript | 0,2552 | 0,219 / 0,291 |
| 9 | Build Your First Website in 1 Week with HTML5 and CSS3 | 0,2455 | 0,293 / 0,197 |
| 10 | Introduction to Programming with MATLAB | 0,2408 | 0,226 / 0,256 |

9/10 khóa là web (JavaScript/HTML/CSS, Front-End, Django, NestJS, TypeScript, React, PHP, HTML5); bản mô tả gốc chỉ có
5/10. Why của #2: "rất sát – kỹ năng đạt được của khóa gần mục tiêu nghề của bạn; từ khóa chung: css, html, react, style
sheets" (thanh cosine 0.77). Bị chặn: *The Complete Web Development Course* (vị trí 5) và *Build ASP.NET Core Web API*
(vị trí 7) thiếu kỹ năng đầu vào; *Build Dynamic User Interfaces (UI) for Websites* (vị trí 9) là khóa giữa chuỗi Google UX
Design.

**13-1199.06 Online Merchants** (mô tả O*NET giữ nguyên)

| # | Khóa học | Điểm | z BGE-M3 / z BM25 |
|---|---|---:|---|
| 1 | Foundations of Digital Marketing and E-commerce | 0,5735 | 0,674 / 0,473 |
| 2 | Introduction to Social Media Marketing | 0,5323 | 0,235 / 0,830 |
| 3 | Supply Chain Logistics | 0,5237 | 0,598 / 0,450 |
| 4 | Financial Planning & Analysis (FP&A): Foundations | 0,4207 | 0,293 / 0,549 |
| 5 | Business English: Networking | 0,4067 | 0,510 / 0,303 |
| 6 | Excel Skills for Business: Essentials | 0,3746 | 0,344 / 0,405 |
| 7 | Brand Management: Aligning Business, Brand and Behaviour | 0,3669 | 0,371 / 0,363 |
| 8 | Information & Digital Literacy for University Success | 0,3398 | 0,381 / 0,299 |
| 9 | Successful Negotiation: Essential Strategies and Skills | 0,3092 | 0,192 / 0,427 |
| 10 | Mindshift: Break Through Obstacles to Learning… | 0,2926 | 0,262 / 0,323 |

3 khóa đầu đúng nghề: *E-commerce*, *Social Media Marketing*, *Supply Chain* (Why của #3: "rất sát …; từ khóa chung:
inventory, operating, business, shipping"); thêm *Brand Management* ở #7 là 4/10. Phần còn lại là kinh doanh chung (tài
chính, Excel, tiếng Anh thương mại, đàm phán) và kỹ năng học tập. Đã thử thêm 2 task O*NET của nghề vào mô tả nhưng
số khóa đúng chủ đề không tăng và *Business English* lên #2 thay *Social Media Marketing*, nên giữ mô tả gốc. Các khóa
marketing đúng chủ đề hơn bị chặn: *Make the Sale…*, *Satisfaction Guaranteed…*, *Attract and Engage Customers…* (khóa giữa
chuỗi), *The Strategy of Content Marketing*, *Marketing in a Digital World* (thiếu kỹ năng đầu vào).

#### Cặp ngành + nghề nên bấm cùng nhau

| Cặp | Top-5 |
|---|---|
| **Data Science, Other + Data Scientists** (= bước 3) | Tools for Data Science 0,551 · Data Analytics Course with Generative AI 0,483 · Python for Data Science, AI & Development 0,465 · Introduction to Data Science in Python 0,452 · SQL for Data Science 0,420 |
| **Computer Programming, Other + Web Developers** | Introduction to Front-End Development 0,804 · Programming Foundations with JavaScript, HTML and CSS 0,773 · Python and Django Full Stack Web Developer Bootcamp 0,710 · Understanding TypeScript 0,394 · NestJS Zero to Hero 0,387 |
| **Marketing Research + Online Merchants** | Foundations of Digital Marketing and E-commerce 0,617 · Introduction to Social Media Marketing 0,546 · Supply Chain Logistics 0,530 · Business English: Networking 0,496 · FP&A: Foundations 0,496 |

Ghép cặp làm danh sách sạch hơn từng chip riêng: cặp dữ liệu **10/10 khóa có *Data* trong tên, không có khóa AI
thuần**; cặp lập trình **10/10 khóa đúng chủ đề** (cặp lập trình:
#6–#10 là *Introduction to Programming with MATLAB*, *Practical PHP*, *Introduction to HTML5*, *Introduction to
TypeScript*, *Introduction to TensorFlow*). Cặp marketing đưa 3 khóa đúng nghề lên #1–#3; phần sau vẫn là kinh doanh chung
vì trần danh mục đã nói ở trên.

### 1.8 Vì sao không dùng *Computer Science* hay *Data Science, General*

Hai ngành này nghe "đúng" nhất nhưng khi chọn riêng thì Top-10 nhìn tên đã thấy lệch (chạy lại 26/12/2026, kết quả không
đổi):

| Ngành | Top-6 khi chỉ chọn ngành | Vấn đề |
|---|---|---|
| 11.0701 Computer Science | Programming Foundations with JavaScript… · Algorithmic Toolbox · Technical Support Fundamentals · **Fundamentals of Graphic Design** · **Introduction to Philosophy** · **Introduction to Psychology** | #1–#3 ổn, #4–#6 lệch hẳn |
| 30.7001 Data Science, General | **Algorithmic Toolbox** · **Fundamentals of Graphic Design** · The Data Scientist's Toolbox · Algorithms, Part I · Python for Data Science… · Build Data Lakes… | #1 là thuật toán, #2 là thiết kế đồ họa |
| 11.0101 Computer and Information Sciences, General | Data Science Math Skills · **English for Career Development** · Algorithmic Toolbox · Algorithms, Part I · **Medical Neuroscience** · Python Basics | #2, #5 lệch |

**Nguyên nhân (nói trung thực nếu hội đồng hỏi):**

- **Định nghĩa CIP của các ngành này rất rộng.** Computer Science: "computer theory, computing problems and solutions, and
  the design of computer systems and user interfaces from a scientific perspective…" – chữ *design*, *theory*, *user*,
  *perspective* khớp cả khóa thiết kế, triết học, tâm lý. Data Science, General liệt kê 18 chủ đề (statistics, computer
  algorithms, mathematical modeling, visual analytics…). Computer and Information Sciences, General gần như không có nội
  dung ("undifferentiated as to title and content"). Ba chip ngành dùng văn bản ngắn, nêu đúng lĩnh vực (§1.7), nên tín
  hiệu tập trung hơn.
- **BM25 của ngành gần như phẳng:** nhiều khóa có z BM25 xấp xỉ nhau, nên chỉ một tín hiệu ngành không đủ tách khóa đúng
  chủ đề.
- **Danh mục 278 khóa có ít khóa đúng chủ đề, và nhiều khóa đúng chủ đề là khóa giữa chuỗi** (Python for Everybody, Deep
  Learning, Google Data Analytics…) nên bị luật lọc chặn với người dùng mới.
- Các định nghĩa này là định nghĩa thật, đầy đủ của NCES nên giữ nguyên. Chỉ mã "Other" (định nghĩa rỗng) và chip
  *Suggested* được bổ sung văn bản ([TAXONOMY.md](TAXONOMY.md) §9). Mục tiêu nghề (mô tả O*NET cụ thể hơn) và sở thích bù
  lại điểm yếu này – đúng như bước 3–4 cho thấy.

---

## Phần 1B – Người dùng mới học thêm một khóa ở lĩnh vực khác

**Mục đích:** cho hội đồng thấy hệ thống **đổi hướng theo khóa vừa học**. Người dùng chọn 1 cặp chip *Suggested* (mục
1.7), học 2–3 khóa trong Top-10, rồi tự học **1 khóa thuộc lĩnh vực khác hẳn**. Sau đó #1 và #2 chuyển sang lĩnh vực
mới: nhìn tên là thấy liên quan tới khóa vừa học. Các khóa của hồ sơ cũ vẫn còn ở phần sau danh sách.

| Kịch bản | Hồ sơ (chip *Suggested*) | Học trong Top-10 | Khóa lĩnh vực khác | #1 và #2 sau đó |
|---|---|---|---|---|
| A | Data Science, Other + Data Scientists | #10 *Introduction to Data Analytics*, #2 *Data Analytics Course with Generative AI*, #6 *Foundations: Data, Data, Everywhere* | *The Strategy of Content Marketing* (Marketing) | **Introduction to Social Media *Marketing*** · **Foundations of Digital *Marketing* and E-commerce** |
| B | Computer Programming, Other + Web Developers | #2 *Programming Foundations with JavaScript, HTML and CSS*, #3 *Python and Django Full Stack Web Developer Bootcamp* | *Business English: Networking* (Tiếng Anh) | **Write Professional Emails in *English*** · **English for Career Development** (#3 cũng là *Teach English Now!*) |
| C | Marketing Research + Online Merchants | #1 *Foundations of Digital Marketing and E-commerce*, #3 *Supply Chain Logistics* | *What is Data Science?* (Khoa học dữ liệu) | **Tools for *Data Science*** · ***Data Science* Methodology** (#3 *Python for Data Science…*) |

Mọi số liệu dưới đây là **kết quả chạy thật qua API** (đăng ký → lưu hồ sơ → *Completed* từng khóa theo đúng thứ tự →
xin gợi ý), mỗi kịch bản một tài khoản mới, xóa ngay sau khi chạy. Ba kịch bản dẫn tới 3 lĩnh vực khác nhau: marketing,
tiếng Anh, khoa học dữ liệu.

### 1B.1 Cách chọn kịch bản

1. Với mỗi cặp chip, lấy Top-10 của người dùng mới. **Khóa lĩnh vực khác** = khóa không cùng lĩnh vực với hồ sơ: không
   thuộc Data Science / Computer Science / Development / Information Technology / Math and Logic (cặp A, B), không thuộc
   Business (cặp C). Chỉ xét **khóa mở đầu chuỗi hoặc khóa đứng riêng**, vì người mới không tự nhiên học khóa 3/6 của một
   chuỗi. Có 53 khóa như vậy cho cặp A, 53 cho cặp B và 181 cho cặp C.
2. Với mỗi khóa đó, thử tổ hợp *học 2–3 khóa trong 5 khóa đầu → học khóa lĩnh vực khác* (pha 1: 2 tổ hợp cho mọi khóa;
   pha 2: đủ 20 tổ hợp 2–3 khóa cho 12 khóa tốt nhất). Tổng cộng 346 / 346 / 602 lần chạy engine.
3. Chấm theo **tên**: #1 và #2 phải chứa từ chỉ lĩnh vực mới (*Marketing*, *English*, *Data*…). Đọc tay để loại **trùng
   chữ nhưng khác nghĩa**, ví dụ:
   - *Positive Psychology: Martin E. P. Seligman's Visionary **Science*** → #2 *Python for Data **Science**…* (chỉ #1 là
     tâm lý học);
   - *The **Science** of Well-Being* → #1 *Data **Science** Methodology*;
   - *English for Career **Development*** → #1 *Python for Data Science, AI & **Development***;
   - *Municipal Solid Waste **Management*** → #2 *Foundations of Project **Management***.
4. Kết quả quét (số tổ hợp trong 20 cho #1 và #2 đúng lĩnh vực mới): cặp A – *The Strategy of Content Marketing* 4/20,
   *Business English: Networking* 3/20, mọi khóa khác 0/20; cặp B – *Business English: Networking* 16/20, *The Strategy of
   Content Marketing* 6/20; cặp C – *Tools for Data Science* 20/20, *What is Data Science?* 17/20, *Databases and SQL for
   Data Science* 17/20. Chọn 3 khóa dẫn tới 3 lĩnh vực khác nhau. Lượt quét chạy trước khi chốt văn bản của 11.0299 và
   Online Merchants (§1.7) và trước khi đổi văn bản nghề Data Scientists; 3 kịch bản cuối cùng **được chạy lại qua API với
   văn bản cuối** và cho đúng kết quả dưới đây.

**Quy tắc rút ra (nói được khi hội đồng hỏi):** khóa học trong lĩnh vực cũ phải là khóa **ít dữ liệu chuyển tiếp**. Lịch
sử được xét theo thời gian: khóa học gần nhất có trọng số Markov 1, mỗi khóa cũ hơn giảm một nửa (0,5; 0,25…). Nhưng nếu
khóa cũ có "bước tiếp theo" rất mạnh thì nó vẫn thắng:
- *Tools for Data Science*: 51% người học tiếp *Data Science Methodology* (bước 5 Phần 1);
- *Introduction to Data Analytics*: 28% người học tiếp *Python for Data Science, AI & Development*;
- *NestJS Zero to Hero*: kéo *Understanding TypeScript* lên #1 dù đã học *Business English* sau cùng (cặp B).

Vì vậy kịch bản phải **bấm đúng các khóa ghi dưới đây**.

### 1B.2 Kịch bản A – Dữ liệu → Marketing

**Thao tác:**

1. *Sign up* tài khoản mới → **User Profile** → *Field of Study* bấm chip **Data Science, Other**, *Career Goal* bấm chip
   **Data Scientists** → *Save* → **Recommendations**. Top-10 giống bước 3 của Phần 1 (#1 *Tools for Data Science*
   0,551).
2. Bấm **Completed** lần lượt cho khóa **#10** *Introduction to Data Analytics*, **#2** *Data Analytics Course with
   Generative AI* rồi **#6** *Foundations: Data, Data, Everywhere* (mở thẻ khóa → *Completed*; đúng thứ tự này).
3. *(Nên bỏ qua)* Màn hình trung gian: λ = 0,480; #1 *Python for Data Science, AI & Development* 0,139 (Why: "Sau
   *Introduction to Data Analytics*, 99/358 lượt học tiếp (28%)"), nhưng #2 *AI Agents 101* 0,076 và #3 *Technical Support
   Fundamentals* 0,072 vào do hành vi rất mỏng ("Sau *Data Analytics Course with Generative AI*, 1/10 lượt học tiếp") –
   khóa Udemy này chỉ có 10 lượt chuyển đi.
4. **Courses** → gõ `marketing` vào ô tìm kiếm (gõ sai `marketting` cũng được: trang tự tìm lại và hiện *Showing results
   for "marketing"*) → **The Strategy of Content Marketing** ở **#4 trang 1** (16 kết quả) → mở khóa (UC Davis; Business ›
   Marketing) → **Completed** → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Lĩnh vực |
|---|---|---:|---:|---|---|
| 1 | **Introduction to Social Media Marketing** | 0,2044 | 0,329 | 0,126 / 0,081 | Marketing |
| 2 | **Foundations of Digital Marketing and E-commerce** | 0,1519 | 0,158 | 0,130 / 0,164 | Marketing |
| 3 | Business Analytics with Excel: Elementary to Advanced | 0,1492 | 0,209 | 0,071 / 0,130 | Kinh doanh – dữ liệu |
| 4 | Python for Data Science, AI & Development | 0,1301 | 0,121 | 0,124 / 0,152 | Dữ liệu |
| 5 | Excel Skills for Business: Essentials | 0,1184 | 0,165 | 0,115 / 0,046 | Kinh doanh |
| 6 | Financial Markets | 0,1025 | 0,201 | 0,083 / −0,037 | Kinh doanh |
| 7 | Google SEO Fundamentals | 0,0937 | 0,063 | 0,109 / 0,129 | Marketing |
| 8 | AI Agents 101: Foundations of AI Agents | 0,0870 | 0,074 | 0,104 / 0,091 | AI |
| 9 | Technical Support Fundamentals | 0,0809 | 0,084 | 0,098 / 0,060 | IT |
| 10 | Successful Negotiation: Essential Strategies and Skills | 0,0755 | 0,110 | 0,054 / 0,042 | Kinh doanh |

**Giải thích:**

- **#1, #2 đều có chữ *Marketing*.** Why của #1, câu *Khóa đã học*: "Bạn đã học *The Strategy of Content Marketing*: nội
  dung gần với khóa này (cosine 0.75); cùng kỹ năng: Marketing Channel" và "Sau *The Strategy of Content Marketing*, 8/89
  lượt học tiếp (9.0%) trên hệ thống đã chọn khóa này". #2 là khóa 1/7 của chuỗi *Google Digital Marketing & E-commerce*
  (cosine 0.73; cùng kỹ năng Marketing Analytics; 4/89 lượt).
- Why cũng ghi trung thực rằng #1 **không** khớp hồ sơ: ngành "chỉ liên quan thấp", nghề chỉ "có liên quan". Khóa được đề xuất vì
  **hành vi và nội dung của khóa vừa học**, không phải vì hồ sơ.
- **λ = 0,55 × 431 / (431 + 100) = 0,446.** n_u = Σ trọng số × số lượt chuyển đi của từng khóa đã học. Phần Markov cộng
  các **tỉ lệ** chuyển tiếp với cùng trọng số. *Content Marketing* chỉ có 89 lượt chuyển đi nhưng có trọng số lớn nhất,
  nên các bước tiếp theo của nó lên đầu.
- **3 khóa marketing** (#1, #2, #7 *Google SEO*) và 4 khóa kinh doanh (#3, #5, #6, #10 – cũng là bước tiếp theo của
  *Content Marketing*). **Hồ sơ vẫn giữ chỗ:** #4 *Python for Data Science, AI & Development* (z BM25 0,152; Why ngành "khá
  sát"). #8 *AI Agents 101*, #9 *Technical Support Fundamentals* đến từ hành vi mỏng của các khóa đã học (z Markov ≤ 0,084).
- Kịch bản này **nhạy với khóa đã học**: chỉ 4/20 tổ hợp cho kết quả này (1B.1), nên bấm đúng 3 khóa và đúng thứ tự.

### 1B.3 Kịch bản B – Lập trình → Tiếng Anh

**Thao tác:**

1. Tài khoản mới → *Field of Study* chip **Computer Programming, Other**, *Career Goal* chip **Web Developers** → *Save* →
   **Recommendations**. #1 *Introduction to Front-End Development* 0,804, #2 *Programming Foundations with JavaScript, HTML
   and CSS* 0,773, #3 *Python and Django Full Stack Web Developer Bootcamp* 0,710.
2. **Completed** khóa **#2** *Programming Foundations with JavaScript, HTML and CSS* rồi khóa **#3** *Python and Django Full
   Stack Web Developer Bootcamp*.
3. *(Tùy chọn, nên mở)* **Recommendations**: λ = 0,364; 10/10 khóa vẫn là lập trình – #1 *Django 2.2 & Python | The
   Ultimate Web Development Bootcamp* 0,620 (z Markov 0,998: "Sau *Python and Django Full Stack…*, 7/103 lượt học tiếp
   (6.8%)"), #2 *Introduction to HTML5* 0,498, #3 *REST APIs with Flask and Python in 2025* 0,498. Màn hình này cho thấy rõ
   trạng thái "trước" khi đổi lĩnh vực.
4. **Courses** → gõ `english` (gõ sai `engish` cũng được) → **Business English: Networking** ở **#5 trang 1** (22 kết
   quả) → mở khóa (University of Washington; Business › Learning English) → **Completed** → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Lĩnh vực |
|---|---|---:|---:|---|---|
| 1 | **Write Professional Emails in English** | 0,5107 | **0,998** | 0,253 / 0,246 | Tiếng Anh |
| 2 | **English for Career Development** | 0,3354 | 0,531 | 0,185 / 0,277 | Tiếng Anh |
| 3 | **Teach English Now! Foundational Principles** | 0,2927 | 0,697 | 0,037 / 0,115 | Tiếng Anh |
| 4 | Django 2.2 & Python \| The Ultimate Web Development Bootcamp | 0,2745 | 0,309 | 0,190 / 0,322 | Lập trình web |
| 5 | Introduction to HTML5 | 0,2479 | 0,241 | 0,357 / 0,147 | Lập trình web |
| 6 | Introduction to Front-End Development | 0,2413 | 0,043 | 0,326 / 0,368 | Lập trình web |
| 7 | Crash Course on Python | 0,2274 | 0,279 | 0,208 / 0,192 | Lập trình |
| 8 | Modern JavaScript From The Beginning 2.0 | 0,2100 | 0,107 | 0,212 / 0,319 | Lập trình web |
| 9 | Excel Skills for Business: Essentials | 0,1956 | 0,395 | 0,059 / 0,118 | Kinh doanh |
| 10 | Modern JavaScript (Complete guide, from Novice to Ninja) | 0,1911 | −0,002 | 0,253 / 0,336 | Lập trình web |

**Giải thích:**

- **3 khóa đầu đều có chữ *English*.** Why của #1, câu *Khóa đã học*: "Bạn đã học *Business English: Networking*: nội dung
  gần với khóa này (cosine 0.78); cùng kỹ năng: Communication, Writing, Business Communication, English Language…" và "Sau
  *Business English: Networking*, 7/75 lượt học tiếp (9.3%) trên hệ thống đã chọn khóa này". #2: cosine 0.86, 4/75 lượt;
  #3: cosine 0.72, 5/75 lượt.
- Why của #1 ghi ngành và nghề "chỉ liên quan thấp": khóa được đề xuất vì khóa vừa học, không phải vì hồ sơ.
- **λ = 0,55 × 173,5 / (173,5 + 100) = 0,349** – thấp hơn kịch bản A vì các khóa đã học ít dữ liệu chuyển tiếp, nên hồ sơ
  (lập trình web) giữ 65% trọng số: **#4–#8 và #10 là 6 khóa lập trình / web**. *Introduction to Front-End Development* (#1
  của hồ sơ) vẫn ở #6 nhờ nội dung (z BM25 0,368), dù gần như không có lượt chuyển tiếp.
- So với màn hình "trước" (bước 3): #1 đổi từ *Django 2.2 & Python* (lập trình) sang *Write Professional Emails in
  English*; *Django 2.2* lùi xuống #4.
- Độ ổn định: với văn bản cuối, đã thử 6 cặp 2 khóa trong Top-6. 3 cặp cho #1, #2 là tiếng Anh (*JavaScript + Django*,
  *JavaScript + MATLAB*, *Front-End + MATLAB*). Cặp có *NestJS Zero to Hero* đưa *Understanding TypeScript* lên #1; cặp
  *Front-End + JavaScript* đưa *Introduction to HTML5* lên #2.

### 1B.4 Kịch bản C – Marketing → Khoa học dữ liệu

**Thao tác:**

1. Tài khoản mới → *Field of Study* chip **Marketing Research**, *Career Goal* chip **Online Merchants** → *Save* →
   **Recommendations**. #1 *Foundations of Digital Marketing and E-commerce* 0,617, #2 *Introduction to Social Media
   Marketing* 0,546, #3 *Supply Chain Logistics* 0,530.
2. **Completed** khóa **#1** *Foundations of Digital Marketing and E-commerce* rồi khóa **#3** *Supply Chain Logistics*.
3. *(Nên bỏ qua)* Màn hình trung gian lẫn nhiều lĩnh vực (#1 *Foundations: Data, Data, Everywhere* 0,179, #2 *Introduction
   to Social Media Marketing* 0,165, #3 *Excel Skills for Business: Essentials* 0,149…). Lý do: 2 khóa vừa học không có
   một bước tiếp theo nổi trội, còn các khóa marketing đúng chủ đề hơn đều bị luật lọc chặn (*From Likes to Leads* thiếu
   kỹ năng đầu vào; *Attract and Engage Customers…*, *Satisfaction Guaranteed…* là khóa giữa chuỗi Google Digital
   Marketing).
4. **Courses** → gõ `data` → **What is Data Science?** ở **#7 trang 1** (131 kết quả; gõ `data science` thì ở #5) → mở
   khóa (IBM; Data Science) → **Completed** → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Lĩnh vực |
|---|---|---:|---:|---|---|
| 1 | **Tools for Data Science** | 0,5759 | **0,998** | 0,152 / 0,169 | Dữ liệu |
| 2 | **Data Science Methodology** | 0,2285 | 0,258 | 0,150 / 0,249 | Dữ liệu |
| 3 | **Python for Data Science, AI & Development** | 0,1258 | 0,147 | 0,099 / 0,110 | Dữ liệu |
| 4 | Foundations: Data, Data, Everywhere | 0,0940 | 0,067 | 0,084 / 0,157 | Dữ liệu |
| 5 | Introduction to Data Analytics | 0,0880 | 0,030 | 0,156 / 0,134 | Dữ liệu |
| 6 | Excel Skills for Business: Essentials | 0,0810 | 0,082 | 0,123 / 0,036 | Kinh doanh |
| 7 | Introduction to Social Media Marketing | 0,0804 | 0,023 | 0,076 / 0,197 | Marketing |
| 8 | SQL for Data Science | 0,0684 | −0,005 | 0,145 / 0,136 | Dữ liệu |
| 9 | Statistics for Data Science and Business Analysis | 0,0563 | −0,015 | 0,119 / 0,133 | Dữ liệu |
| 10 | Data Science Math Skills | 0,0554 | −0,001 | 0,126 / 0,097 | Dữ liệu |

**Giải thích:**

- **Rõ nhất trong 3 kịch bản:** #1, #2 có chữ *Data Science*, #3 *Python for Data Science*; 8/10 khóa có *Data* trong tên.
  Why của #1: "Sau *What is Data Science?*, **308/707 lượt học tiếp (44%)** trên hệ thống đã chọn khóa này"; "nội dung gần
  với khóa này (cosine 0.75); cùng kỹ năng: Cloud Computing, Data Science". #2: 76/707 lượt (11%), cosine 0.81.
- **λ = 0,55 × 923 / (923 + 100) = 0,496.** *What is Data Science?* là khóa mở đầu chương trình IBM Data Science với 707
  lượt chuyển đi rõ hướng, nên z Markov của #1 đạt 0,998 và điểm #1 gấp 2,5 lần #2.
- Why của #1 cho thấy **hồ sơ và hành vi gặp nhau**: ngành Marketing Research "có liên quan – kỹ năng đạt được của khóa
  gần ngành của bạn; từ khóa chung: environments, test, social, digital".
- Hồ sơ vẫn giữ 2 chỗ: #6 *Excel Skills for Business*, #7 *Introduction to Social Media Marketing* (z BM25 0,197 nhờ khớp
  ngành, nghề).
- Kịch bản này **ổn định nhất**: lượt quét cho 17/20 tổ hợp đúng; với văn bản cuối, học #1 + #3 hoặc cả #1 + #2 + #3 đều
  cho cùng #1–#3 (*Tools for Data Science*, *Data Science Methodology*, *Python for Data Science…*).

### 1B.5 Lưu ý khi demo

- **Bấm đúng thứ tự:** các khóa trong lĩnh vực cũ trước, khóa lĩnh vực khác **sau cùng** (cùng ngày thì hệ thống xếp theo
  thứ tự bấm). Không thêm *Interests*: các số trên đo với hồ sơ chỉ có ngành và nghề (*Profile checklist* 75%).
- Kịch bản A và B **phụ thuộc đúng các khóa đã ghi** (xem quy tắc ở 1B.1). Kịch bản C ổn định nhất.
- Mỗi lần bấm *Completed* đều cộng lượt chuyển tiếp vào Markov. Sau khi tập dượt, trả lại số liệu gốc bằng một trong hai
  cách để lần demo thật giống tài liệu:
  - **Learning History** → *Mark as Not Learned* từng khóa đã bấm (Not Learned loại lượt học khỏi Markov);
  - hoặc xóa hẳn tài khoản thử bằng SQL: `DELETE FROM users WHERE email = '<email thử>';` (các bảng liên quan tự xóa theo).
    Trang Admin hiện chỉ khóa được tài khoản, không xóa.
- Test tự động `test_cross_domain_scenarios_follow_the_new_course` (backend/tests/test_api.py) chạy lại cả 3 kịch bản: #1
  và #2 phải chứa *Marketing* / *English* / *Data Science*.
- **Tìm kiếm ở trang Courses (12 khóa / trang):** khóa có đúng từ khóa trong **tên** đứng trước khóa chỉ khớp mô tả / kỹ
  năng (trong cùng nhóm: khóa mở đầu chuỗi hoặc khóa đứng riêng trước, rồi theo số lượt học). Gõ sai chính tả mà không
  ra kết quả thì hệ thống tìm lại với từ gần nhất trong tên khóa và ghi *Showing results for "…"*. Cả 3 khóa lĩnh vực khác
  đều ở trang 1: `marketing` / `marketting` → #4, `english` / `engish` → #5, `data` → #7 (trước khi sửa: #13, #15, #26).
  Test `test_course_search_ranks_title_word_matches_on_first_page` giữ điều này.
- **Câu chốt:** *hồ sơ cho biết người học muốn gì, còn khóa vừa học cho biết họ đang làm gì. Khi người học rẽ sang lĩnh vực
  mới, vài vị trí đầu đi theo hành vi mới; trần λmax = 0,55 giữ phần còn lại cho hồ sơ.*

---

## Phần 2 – Ba người học có sẵn trong hệ thống

**Cách chọn:** chấm tự động **toàn bộ 462 người học** của bộ dữ liệu có đủ 3 trường hồ sơ (đã mã hóa CIP/O*NET) và 4–9
khóa đã học, theo **đúng thao tác trên web** (*Not Learned*: khóa ra khỏi lịch sử, kỹ năng, **bộ đếm Markov và độ phổ
biến dựng lại không còn lượt học đó**). Đo lại 26/12/2026:

| Phép thử | Kết quả trên 462 người |
|---|---|
| Bỏ **1 khóa cuối** → hạng của khóa đó | **232 người (50%) ở #1**, 25 người ở #2, 281 người (61%) trong Top-10 |
| Bỏ **2 khóa cuối liền kề** → hạng của khóa **gần khóa còn lại nhất** (khóa liền sau khóa còn lại) | 273/462 người (59%) trong top 3, trong đó 228 ở #1. 103 người khóa đó bị **luật chuỗi** chặn (khóa giữa chuỗi mà khóa trước cũng vừa bị bỏ), 43 người bị **luật kỹ năng đầu vào** chặn (người thật đã học khóa khi chưa đủ kỹ năng), 43 người ngoài top 3 do điểm |

Chọn 3 người có hồ sơ khớp lịch sử, thuộc 3 lĩnh vực khác nhau, thỏa **cả hai** phép thử: bỏ 1 khóa → **2 người ở #1,
1 người ở #2** (để cho thấy hệ thống không phải lúc nào cũng đoán trúng và giải thích được vì sao); bỏ 2 khóa liền kề →
khóa gần khóa còn lại nhất ở **#1** cả 3 người.

**Đăng nhập:** trang *Log in* → khung **Demo accounts** bên phải liệt kê đúng 3 tài khoản này → nhấn vào thẻ là đăng nhập
ngay (chỉ khi `ENV=development`). Cách khác: nhập email bên dưới + mật khẩu `DEMO_PASSWORD` (trong `backend/.env`). Danh
sách cố định ở `DEMO_ACCOUNTS`, `backend/app/api/routes/auth.py`.

| | Người học 1 | Người học 2 | Người học 3 |
|---|---|---|---|
| Email | `learner217905228@dataset.local` | `learner217905611@dataset.local` | `learner217905947@dataset.local` |
| User ID | 11651 | 12034 | 12370 |
| Lĩnh vực | Data Science | UX / Graphic Design | Public Health |
| Field of Study | Mathematics, General | Art/Art Studies, General | Public Health, General |
| Career Goal | Data Scientists | Graphic Designers | Health Education Specialists |
| Interests | Data Analysis; Data Management; Personal Development | Design and Product; Personal Development; Software Development | Nutrition; Patient Care |
| Số khóa đã học | 9 | 5 | 7 |
| n_u → λ | 1.587 → 0,517 | 593 → 0,471 | 511 → 0,460 |
| Bỏ khóa cuối → hạng của khóa đó | **#1** | **#1** | **#2** |
| Bỏ 2 khóa cuối → hạng khóa gần khóa còn lại nhất | **#1** | **#1** | **#1** |

### Cách bỏ khóa trên giao diện (~1 phút mỗi người)

1. **Learning History** → dòng khóa cuối (mục *Kiểm chứng* của từng người) → menu → **Mark as Not Learned**.
2. **Recommendations** → khóa đó xuất hiện lại ở hạng ghi trong bảng. Panel Why có câu Markov với **số đếm đã trừ lượt
   của chính người này** (ví dụ người học 1: 153/857, không phải 154/858).
3. *(Tùy chọn, bỏ 2 khóa liền kề)* Quay lại **Learning History** → **Mark as Not Learned** thêm khóa liền trước → xem
   mục 2.4: khóa vừa bỏ thêm (gần khóa còn lại nhất) lên **#1**.
4. **Learning History** → **Mark completed** cho các khóa đã bỏ để khôi phục. Bản ghi giữ nguyên ngày học nên lượt
   chuyển tiếp trở về đúng vị trí cũ; danh sách gợi ý trở lại như bảng Top-10.

Not Learned **không xóa dòng** trong bảng `interactions` mà đổi `status`; mọi phép tính (lịch sử, kỹ năng, Markov, độ phổ
biến, số người học) chỉ đếm dòng `completed`, nên kết quả **giống hệt xóa dòng**. Giữ dòng để khôi phục đúng ngày học và
truy vết. Test tự động: `test_not_learned_removes_transition_from_markov_and_popularity` (bỏ thật khỏi Markov / độ phổ
biến) và `test_demo_accounts_recover_dropped_courses` (đúng 2 phép thử trên cho cả 3 tài khoản, có khôi phục).

### 2.1 Người học 1 – Data Science (`learner217905228`)

**Lịch sử học** (theo thời gian): Introduction to Data Analytics → Python for Data Science, AI & Development → Data
Analysis with Python → Data Visualization with Python → Machine Learning with Python → What is Data Science? → Tools for
Data Science → Data Science Methodology → Databases and SQL for Data Science with Python.

**Top-10:**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Điểm nhấn trong Why |
|---|---|---:|---:|---|---|
| 1 | **Applied Data Science Capstone** | 0,608 | 0,998 | 0,141 / 0,240 | Khóa capstone kết thúc chương trình IBM Data Science; "Sau *Databases and SQL…*, 30/704 lượt học tiếp"; **đủ 6/6 kỹ năng đầu vào** (Data Analysis, Model Evaluation, Python Programming…); nghề Data Scientists "rất sát" |
| 2 | SQL for Data Science | 0,149 | 0,092 | 0,207 / 0,211 | Nội dung gần *Databases and SQL…* đã học (cosine 0.90); 4/704 lượt |
| 3 | Introduction to Data Science in Python | 0,141 | 0,152 | 0,122 / 0,139 | Gần *Data Analysis with Python* đã học (cosine 0.88); nghề "rất sát"; 5/704 lượt |
| 4 | The Data Scientist's Toolbox | 0,138 | 0,132 | 0,177 / 0,111 | Khóa 1/4 chuỗi *Data Science: Foundations using R* |
| 5 | Data Science Math Skills | 0,107 | 0,078 | 0,148 / 0,129 | Ngành Mathematics "rất sát" (calculus, algebra) |
| 6 | **Foundations: Data, Data, Everywhere** | 0,092 | 0,063 | 0,132 / 0,115 | Khóa 1/8 chuỗi *Google Data Analytics*; sở thích "rất sát"; gần *Introduction to Data Analytics* đã học (cosine 0.88) |
| 7 | Crash Course on Python | 0,092 | 0,104 | 0,067 / 0,089 | Khóa 1/6 chuỗi *Google IT Automation with Python*; 6/704 lượt |
| 8 | Introduction to Artificial Intelligence (AI) | 0,092 | 0,119 | 0,064 / 0,061 | Gần *Machine Learning with Python* đã học (cosine 0.73); 5/704 lượt |
| 9 | **Excel Fundamentals for Data Analysis** | 0,074 | 0,005 | 0,172 / 0,124 | Sở thích "khá sát"; gần *Introduction to Data Analytics* đã học (cosine 0.82); chỉ 1/704 lượt |
| 10 | Introduction to TensorFlow for Artificial Intelligence, Machine Learning, and Deep Learning | 0,072 | 0,082 | 0,070 / 0,053 | Gần *Machine Learning with Python* đã học (cosine 0.75); 3/704 lượt |

**Giải thích:**

- Người học đã đi gần hết chương trình IBM Data Science → hệ thống đề xuất **khóa tổng kết (Capstone)** ở #1. Capstone chỉ
  được gợi ý vì người học đã có đủ 6/6 kỹ năng đầu vào từ các khóa đã học (xem **User Profile → Knowledge & Skills**).
  Điểm #1 (0,608) gấp hơn 4 lần #2 (0,149): bằng chứng chuỗi rất rõ.
- λ = 0,55 × 1.587 / (1.587 + 100) = 0,517: mỗi thành phần nội dung còn 0,241. Từ #2 trở đi Markov chỉ còn vài lượt
  chuyển tiếp (1–6/704), nên nội dung quyết định thứ tự: hai khóa khớp hồ sơ dữ liệu (*Foundations: Data, Data,
  Everywhere*, *Excel Fundamentals for Data Analysis*) vào Top-10 dù gần như không có lượt chuyển tiếp. Hai khóa AI (#8,
  #10) không lạc đề: Why nêu rõ chúng gần *Machine Learning with Python* mà người học đã học (cosine 0.73 / 0.75).
- **Kiểm chứng:** bỏ khóa cuối *Databases and SQL for Data Science with Python* → khóa này quay lại **#1** (điểm 0,623;
  #2 *SQL for Data Science* chỉ 0,099). Why: "Sau *Data Science Methodology*, **153/857** lượt học tiếp (18%) chọn khóa
  này".

### 2.2 Người học 2 – UX / Graphic Design (`learner217905611`)

**Lịch sử học** (đúng thứ tự chuỗi *Google UX Design*, khóa 1 → 5): Foundations of User Experience (UX) Design → Start
the UX Design Process: Empathize, Define, and Ideate → Build Wireframes and Low-Fidelity Prototypes → Conduct UX Research
and Test Early Concepts → Create High-Fidelity Designs and Prototypes in Figma. **Chưa học** khóa 6 (*Build Dynamic User
Interfaces (UI) for Websites*) và khóa 7 (*Design a User Experience for Social Good & Prepare for Jobs*).

> **Dữ liệu của tài khoản này đã được chỉnh để minh họa (26/12/2026).** Trong bộ dữ liệu gốc, người này học chuỗi lộn
> xộn: khóa 6 học năm 2018, trước cả khóa 1; khóa 1 và khóa 5 cùng một ngày; thiếu khóa 4. Nhóm chỉ sửa riêng tài khoản
> demo này: bỏ 2 lượt học khóa 6 và 7, thêm lượt học khóa 4, xếp lại ngày học 09/04 → 05/05 → 20/05 → 10/06 → 01/07/2020.
> Lịch sử gốc được lưu ở `backend/backups/demo_ux_series_order_20261226_094509.json`. Những người học khác không đổi.
> Mô hình và nDCG@10 của notebook cũng không đổi, vì notebook đọc file dữ liệu chứ không đọc DB.

**Top-10:**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Điểm nhấn trong Why |
|---|---|---:|---:|---|---|
| 1 | **Build Dynamic User Interfaces (UI) for Websites** | 0,6829 | 0,998 | 0,361 / 0,445 | **Khóa 6/7 chuỗi Google UX Design**, khóa 5 đã học; "Sau *Create High-Fidelity Designs…*, **111/277 lượt (40%)**, đứng thứ 1 trong 35 khóa được học tiếp"; đủ **20/20** kỹ năng đầu vào |
| 2 | Fundamentals of Graphic Design | 0,0896 | 0,015 | 0,144 / 0,168 | Nghề Graphic Designers gần kỹ năng đạt được (cosine 0.64, top 1%); ngành khớp *visual, instruction*; 2/277 lượt |
| 3 | Surface Pattern Design: Key Principles for Amazing Patterns (Udemy) | 0,0858 | −0,008 | 0,133 / 0,205 | Nghề khớp từ khóa *promotional, artistic, design*; nội dung gần *Create High-Fidelity Designs…* (top 3%); không có lượt chuyển tiếp |
| 4 | Design Thinking for Innovation | 0,0790 | −0,008 | 0,135 / 0,177 | Nghề gần nội dung chương trình (cosine 0.52, top 4%) |
| 5 | Introduction to Front-End Development | 0,0774 | 0,019 | 0,188 / 0,070 | Mô tả gần *Create High-Fidelity Designs…* (cosine 0.62); "Sau *Conduct UX Research…*, 6/292 lượt" |
| 6 | Programming Foundations with JavaScript, HTML and CSS | 0,0604 | −0,008 | 0,156 / 0,086 | Kỹ năng gần *Create High-Fidelity Designs…* (cosine 0.79): *interactive design, ui, user interface* |
| 7 | Understanding Research Methods | 0,0561 | −0,008 | 0,062 / 0,163 | Chung chữ *research* với tên *Conduct UX Research…* (BM25 khớp theo chữ) |
| 8 | Technical Support Fundamentals | 0,0555 | 0,016 | 0,087 / 0,094 | Khóa 1/5 chuỗi Google IT Support; 3/277 lượt |
| 9 | Wind Energy | 0,0532 | −0,007 | 0,098 / 0,115 | Nghề khớp chữ *design, achieve, effects*; không có lượt chuyển tiếp |
| 10 | Brand Management: Aligning Business, Brand and Behaviour | 0,0509 | −0,005 | 0,121 / 0,080 | Nghề gần kỹ năng đạt được (top 6%) |

**Giải thích:**

- Đây là ví dụ rõ nhất về **gợi ý theo chuỗi khóa học**. Người học đã học đúng khóa 1 → 5 của chứng chỉ Google UX Design,
  nên hệ thống đề xuất **khóa 6** ở #1. Panel Why có đủ 3 loại bằng chứng:
  - Markov: 40% người học tiếp sau khóa 5 chọn khóa này, đứng thứ 1 trong 35 khóa được học tiếp.
  - Chuỗi: "Khóa thứ 6/7… Khóa trước (thứ 5) … bạn đã học".
  - Kỹ năng tiên quyết: đủ 20/20.
- **Khóa 7 chưa xuất hiện** vì **luật chuỗi**: khóa liền trước (khóa 6) chưa học. Hệ thống gợi ý từng bước theo chuỗi,
  không nhảy cóc.
- **Trọng số của người này:** n_u = 593 → λ = 0,55 × 593 / (593 + 100) = **0,471**. BGE-M3 và BM25 mỗi bên được
  (1 − 0,471) / 2 = **0,265**; bảng Compare hiện *Markov 0.4706, Semantic (BGE-M3) 0.2647, Lexical (BM25) 0.2647*.
  Điểm khóa #1: 0,471 × 0,998 + 0,265 × 0,361 + 0,265 × 0,445 = 0,683.
- Phần nội dung kéo 3 khóa thiết kế lên **#2–#4**: *Fundamentals of Graphic Design*, *Surface Pattern Design*, *Design
  Thinking for Innovation*. Các khóa này gần như không có lượt chuyển tiếp.
- Đuôi danh sách vẫn còn khóa lệch do BM25 khớp theo chữ: *Understanding Research Methods* (#7, chữ *research*) và *Wind
  Energy* (#9, chữ *design*). Lý do: danh mục 278 khóa không còn khóa UX nào ngoài chuỗi Google UX (*Designing for User
  Experience*, *Introduction to UI Design*… chỉ có ở bản 4.114 khóa). Từ #2 trở đi điểm chỉ 0,05–0,09, chênh nhau rất nhỏ.

**Demo học tiếp theo chuỗi (~1 phút):**

1. **Recommendations** → #1 *Build Dynamic User Interfaces (UI) for Websites* → mở trang khóa học → bấm **Completed**.
   Hệ thống tạo bản ghi web mang ngày hôm nay, nên khóa 6 đứng sau khóa 5 trong lịch sử.
2. Quay lại **Recommendations** → #1 là **khóa 7** *Design a User Experience for Social Good & Prepare for Jobs*
   (điểm 0,6593; #2 *Programming Foundations with JavaScript, HTML and CSS* chỉ 0,0890; λ = 0,467). Why gồm:
   - "Sau *Build Dynamic User Interfaces…*, **144/264 lượt (55%)**, đứng thứ 1 trong 35 khóa được học tiếp";
   - "Khóa thứ 7/7… Khóa trước (thứ 6) … bạn đã học";
   - đủ 18/18 kỹ năng đầu vào.
3. **Khôi phục:** **Learning History** → dòng khóa 6 → menu → **Remove**. Cách khác: trên trang khóa học, menu → **Remove
   from history**. Chỉ bản ghi tạo trên web mới xóa được; lịch sử gốc thì không. Danh sách gợi ý trở lại đúng bảng Top-10
   ở trên.

**Kiểm chứng (bỏ khóa cuối):** bỏ *Create High-Fidelity Designs and Prototypes in Figma* (khóa 5/7) → khóa này quay lại
**#1** (điểm 0,667; #2 *Introduction to Front-End Development* chỉ 0,076). Why có câu "Sau *Conduct UX Research and Test
Early Concepts*, **151/291** lượt (52%) học tiếp khóa này, đứng thứ 1 trong 25 khóa được học tiếp".

Test tự động `test_demo_ux_learner_follows_series_order` giữ đúng kịch bản này:
- lịch sử là khóa 1 → 5 theo ngày;
- #1 là khóa 6;
- học khóa 6 thì #1 là khóa 7;
- xóa khóa 6 thì danh sách trở lại như cũ.

### 2.3 Người học 3 – Public Health (`learner217905947`)

**Lịch sử học:** Speak English Professionally → Stanford Introduction to Food and Health → English for Career
Development → Indigenous Canada → COVID-19 Contact Tracing → Psychological First Aid → **The Science of Well-Being**.
Không khóa nào thuộc chuỗi, nên thứ tự do Markov và nội dung quyết định, không có luật chuỗi hỗ trợ.

**Top-10:**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Điểm nhấn trong Why |
|---|---|---:|---:|---|---|
| 1 | **Introduction to Psychology** | 0,590 | 0,998 | 0,211 / 0,273 | "Sau *The Science of Well-Being*, 16/225 lượt (7,1%), đứng thứ 1 trong 82 khóa được học tiếp"; "Sau *Psychological First Aid*, 30/327 lượt (9,2%)" |
| 2 | Positive Psychology: Martin E. P. Seligman's Visionary Science | 0,336 | 0,531 | 0,147 / 0,194 | Khóa 1/5 chuỗi *Foundations of Positive Psychology*; "Sau *The Science of Well-Being*, 13/225 lượt" |
| 3 | Learning How to Learn | 0,313 | 0,486 | 0,164 / 0,166 | "Sau *The Science of Well-Being*, 14/225 lượt (6,2%)"; trùng chủ đề *sleep, living* |
| 4 | Mindshift: Break Through Obstacles to Learning | 0,258 | 0,373 | 0,199 / 0,121 | Mô tả gần *The Science of Well-Being* (cosine 0.64, top 1%) |
| 5 | Successful Negotiation: Essential Strategies and Skills | 0,233 | 0,305 | 0,122 / 0,223 | "Sau *The Science of Well-Being*, 8/225 lượt" |
| 6 | Introduction to Philosophy | 0,146 | 0,107 | 0,113 / 0,247 | "Sau *Psychological First Aid*, 9/327 lượt" |
| 7 | Brand Management: Aligning Business, Brand and Behaviour | 0,140 | 0,115 | 0,137 / 0,184 | Nghề gần kỹ năng đạt được (top 12%) |
| 8 | Financial Markets | 0,133 | 0,159 | 0,099 / 0,122 | Ngành khớp từ khóa *public, health, agencies* – khớp theo chữ |
| 9 | Grammar and Punctuation | 0,124 | 0,160 | 0,070 / 0,117 | Gần yêu cầu đầu vào của *Speak English Professionally* |
| 10 | Municipal Solid Waste Management in Developing Countries | 0,123 | 0,118 | 0,106 / 0,149 | "Sau *COVID-19 Contact Tracing*, 13/357 lượt"; ngành khớp *health care, public* |

**Giải thích:**

- λ = 0,55 × 511 / (511 + 100) = **0,460**; mỗi thành phần nội dung 0,270. Người học chuyển từ tiếng Anh nghề nghiệp sang
  sức khỏe cộng đồng và tâm lý; hai khóa gần nhất (*Psychological First Aid*, *The Science of Well-Being*) cùng dẫn tới
  *Introduction to Psychology* ở #1. Khóa #2–#5 là các khóa tâm lý / kỹ năng học tập mà người học *The Science of
  Well-Being* hay học tiếp.
- **Nói trung thực:** danh mục 278 khóa chỉ có 1 khóa Public Health và 1 khóa Patient Care, nên đuôi danh sách có khóa
  lệch (*Financial Markets*, *Brand Management*), một phần do BM25 khớp theo chữ (*public*, *health*).
- **Kiểm chứng (bỏ 1 khóa → #2):** bỏ *The Science of Well-Being* → khóa này ở **#2** (điểm 0,327), sau *Introduction to
  Psychology* (0,572). λ = 0,468.

| Sau khi bỏ khóa cuối | Điểm | z Markov | z BGE-M3 / z BM25 | Bằng chứng trong Why |
|---|---:|---:|---|---|
| #1 Introduction to Psychology | 0,572 | 0,998 | 0,164 / 0,229 | "Sau *Psychological First Aid*, **30/326** lượt (9,2%), đứng thứ 3" |
| **#2 The Science of Well-Being** | **0,327** | 0,514 | 0,182 / 0,143 | "Sau *Psychological First Aid*, 9/326 lượt"; "Sau *Indigenous Canada*, 7/72 lượt (9,7%), **đứng thứ 1**"; nghề Health Education Specialists gần kỹ năng đạt được (top 1%) |
| #3 Municipal Solid Waste Management in Developing Countries | 0,203 | 0,286 | 0,095 / 0,166 | "Sau *COVID-19 Contact Tracing*, 13/357 lượt" |

- **Vì sao không phải #1:** khóa học gần nhất còn lại là *Psychological First Aid*. Sau khóa này, người học đi tiếp
  *Introduction to Psychology* (30 lượt) nhiều gấp hơn 3 lần *The Science of Well-Being* (9 lượt). Bằng chứng mạnh nhất cho
  khóa thật (đứng thứ 1 sau *Indigenous Canada*) đến từ một khóa học xa hơn, nên trọng số nhỏ hơn. Khóa thật vẫn cách xa
  #3 (0,327 so với 0,203).

### 2.4 Bỏ 2 khóa cuối liền kề

Bỏ khóa cuối và khóa liền trước (2 lần *Mark as Not Learned*). Khóa **gần khóa còn lại nhất** là khóa bị bỏ học sớm hơn
(liền sau khóa cuối còn lại trong lịch sử). Kết quả thật (top 3):

| Người học | Bỏ (theo thứ tự học) | #1 | #2 | #3 |
|---|---|---|---|---|
| 1 – Data Science | Data Science Methodology → Databases and SQL for Data Science with Python | **Data Science Methodology** 0,626 – "Sau *Tools for Data Science*, 540/1.064 lượt (51%), đứng thứ 1" | **Databases and SQL…** 0,187 – "Sau *Tools for Data Science*, 73/1.064 lượt" | SQL for Data Science 0,086 |
| 2 – UX Design | Conduct UX Research (khóa 4/7) → Create High-Fidelity Designs (khóa 5/7) | **Conduct UX Research and Test Early Concepts** 0,663 – "Sau *Build Wireframes…*, 187/348 lượt (54%), đứng thứ 1" | Fundamentals of Graphic Design 0,074 | Surface Pattern Design 0,072 |
| 3 – Public Health | Psychological First Aid → The Science of Well-Being | **Psychological First Aid** 0,559 – "Sau *COVID-19 Contact Tracing*, 57/356 lượt (16%)" | **The Science of Well-Being** 0,286 | Introduction to Psychology 0,283 |

- Cả 3 người: khóa gần khóa còn lại nhất lên **#1**. Người 1 và 3: **cả 2 khóa bị bỏ** nằm ở #1 và #2, đúng thứ tự đã học.
- Người 2: *Create High-Fidelity Designs* (khóa 5/7) **không** xuất hiện, vì **luật chuỗi**: khóa 4/7 vừa bị bỏ nên chưa
  được gợi ý khóa 5. Đây là hành vi đúng: hệ thống gợi ý khóa 4 trước. Học lại khóa 4 (*Mark completed*) thì khóa 5 quay
  lại #1.
- Trên 462 người, khi khóa gần nhất không vào top 3 thì phần lớn là do luật lọc (chuỗi 103, kỹ năng 43), không phải do
  điểm (43 người). Luật kỹ năng chặn những người thật đã học khóa khi **chưa** có kỹ năng đầu vào (ví dụ học *Excel
  Skills for Business: Essentials* khi chưa có Microsoft Excel). Hệ thống cố ý không khuyên như vậy.

### 2.5 Điểm cần nói trung thực

- **Trần λmax = 0,55:** khi đã có lịch sử dài, λ ≈ 0,46–0,52 nên hồ sơ và nội dung giữ 48–54% trọng số. Khóa #1 có
  bằng chứng Markov mạnh ở cả 3 người; đuôi danh sách sát hồ sơ hơn bản không trần nhưng vẫn có khóa lệch khi danh
  mục hết khóa đúng chủ đề, hoặc khi BM25 khớp theo chữ.
- **Vì sao trần 0,55 và μ = 100:** trần do nhóm chọn để hành vi không lấn át hồ sơ; μ và β chọn lại trên validation với
  trần đó (cùng giao thức ô 25 của notebook). Test nDCG@10 0,5548, hơn bản không trần μ = 150 +0,0015 [+0,0004; +0,0025]
  và hơn lưới gốc của notebook μ = 50 +0,0041 [+0,0027; +0,0055]. Đổi lại HR@10 giảm 0,7022 → 0,6973.
- **Điểm (−1; 1) là thang tương đối:** mỗi lần gợi ý chia cho |z| lớn nhất của chính lần đó; 0,998 là mức cao nhất. Thứ
  hạng giống hệt khi dùng z gốc (có test tự động kiểm tra).
- **Phép "bỏ khóa cuối" không rò rỉ lượt học của chính người đó:** Markov và độ phổ biến dựng lại không còn lượt bị bỏ
  (số đếm giảm 1, ví dụ 154/858 → 153/857), kể cả khi bỏ 2 khóa liền kề. Tuy vậy nó **khác giao thức test của notebook**: bảng `interactions` của web
  có cả lượt val / test của **những người khác**, còn notebook chỉ đếm Markov trên tập train. Thước đo khái quát hóa đúng
  nghĩa vẫn là nDCG@10 / HR@10 trên tập test của notebook (xem [CATALOG_278.md](CATALOG_278.md) §2).

---

## Phần 3 – Compare (tùy chọn, nếu hội đồng hỏi về công thức)

Ở bất kỳ tài khoản nào: **Recommendations → Compare**. Bốn cột Hybrid, Markov, Lexical (BM25), Semantic (BGE-M3) cạnh
nhau; bảng **λ formula · z-score blend** liệt kê z của từng thành phần (đã chuẩn hóa về (−1; 1)) và điểm Hybrid cho từng
khóa (cùng phép tính với câu "Xếp hạng" trong Why this course).
Gợi ý: mở Compare ở tài khoản Phần 1 sau bước 4 và sau bước 5:

| Thời điểm | λ | Số khóa cột Hybrid trùng với Markov / Lexical (BM25) / Semantic (BGE-M3) |
|---|---:|---|
| Sau bước 4 (chỉ có hồ sơ) | 0 | 3 / **8** / 6 – Markov chưa có dữ liệu (cột Markov xếp theo độ phổ biến), Hybrid là pha trộn hai thành phần nội dung |
| Sau bước 5 (thêm 1 khóa) | 0,503 | 7 / **9** / **9** – Hybrid giữ thứ tự đầu của Markov, phần đuôi lấy các khóa nội dung xếp cao |

## Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Sao web chỉ có 278 khóa? | Bản này giữ đúng danh mục, dữ liệu, công thức và giao thức chọn tham số của notebook để số đo trên web và báo cáo so được với nhau (test nDCG@10 0,5548). Bản 4.114 khóa ở nhánh `main` ([CATALOG_278.md](CATALOG_278.md)) |
| Số `#N` trên thẻ là gì? | Thứ hạng trong Top-10 sau khi loại khóa không đủ điều kiện; thứ tự đúng bằng thứ tự điểm Hybrid |
| Vì sao điểm không bao giờ bằng 1? | z của ba thành phần được chia cho cùng một số (trị tuyệt đối lớn nhất của z trong lần gợi ý) rồi nhân 0,998, nên mọi giá trị nằm trong (−1; 1). Chỉ đổi thang hiển thị: thứ hạng, λ và tỉ lệ đóng góp giữ nguyên |
| Vì sao thêm 1 khóa học mà danh sách đổi gần hết? | λ = 0,55 · n_u/(n_u + μ): khóa đã học có 1.065 lượt chuyển tiếp nên λ = 0,55 × 1.065/1.165 = 0,503. Các bước tiếp theo có z Markov cao (tới 0,998) trong khi phần lớn khóa khác ≈ 0, nên chúng lên đầu. Khóa ít dữ liệu thì λ nhỏ và hồ sơ chiếm ưu thế |
| Vì sao có trần λmax = 0,55? | Nhóm chọn để hành vi học không lấn át hồ sơ: Markov tối đa 55%, nội dung luôn ≥ 45%. Với trần này test nDCG@10 0,5548, cao hơn bản không trần (0,5533; +0,0015 [+0,0004; +0,0025]); HR@10 giảm nhẹ 0,7022 → 0,6973. Notebook không có trần (λ = n/(n + μ)) |
| μ, β lấy ở đâu? | Chọn trên 5.000 người validation không dùng để huấn luyện, lấy TB nDCG@10 qua 6 mức dữ liệu Markov như ô 25 của notebook, trên lưới μ 1–1.000 × β 0–1 với trần 0,55 → **μ = 100, β = 0,5** (val 0,5384; μ = 50 và 150 cho 0,5383 và 0,5382 – vùng đỉnh phẳng). Tập test chỉ dùng để xác nhận sau khi chọn |
| Vì sao chỉ chọn ngành *Computer Science* mà kết quả còn lẫn khóa lệch? | Ngành được biểu diễn bằng định nghĩa CIP 2020; định nghĩa của các ngành "General" rất rộng (nhắc tới *design*, *user interfaces*…) và danh mục 278 khóa ít khóa đúng chủ đề, nên Top-10 lẫn *Graphic Design*, *Philosophy*, *Psychology*. Mục tiêu nghề (mô tả O*NET) cụ thể hơn nên làm danh sách sát hẳn. Ba chip ngành *Suggested* dùng văn bản ngắn, nêu đúng lĩnh vực, nên cho kết quả sạch – xem mục 1.7–1.8 |
| Rê chuột lên ngành thấy chữ *expanded* là gì? | Mã CIP "Other" (ví dụ 30.7099) trong NCES chỉ có câu rỗng *"Any instructional program in … not listed above."*. Hệ thống bổ sung định nghĩa ghép từ **chính dữ liệu NCES / O\*NET** (chương trình cùng nhóm, task và Hot Technologies của nghề), giữ nguyên bản gốc và ghi nguồn ngay dưới định nghĩa. Áp cho 234 mã "Other" và 5 chip *Suggested* (3 ngành, 2 nghề); khóa đúng lĩnh vực trong Top-10 của các mã "Other" tăng 32,7% → 42,8%, khóa khớp nhầm chữ 578 → 13 ([TAXONOMY.md](TAXONOMY.md) §9) |
| Chip *Suggested* ở Field of Study / Career Goal là gì? | 3 ngành + 3 nghề đã kiểm thử trên engine (quét 559 ngành, 349 nghề): người dùng mới chỉ chọn 1 mục là Top-10 đúng chủ đề. Là danh sách chọn có chủ đích nên ghi *Suggested*, không ghi *Popular*; có test tự động giữ chất lượng |
| Học thêm một khóa ở lĩnh vực khác thì gợi ý có đổi theo không? | Có. Khóa học gần nhất có trọng số Markov lớn nhất (1; khóa trước 0,5; trước nữa 0,25), và nội dung của khóa đã học cũng được so khớp. Ví dụ hồ sơ Marketing học thêm *What is Data Science?* → #1 *Tools for Data Science*, #2 *Data Science Methodology*; hồ sơ vẫn giữ các khóa kinh doanh ở phần sau danh sách nhờ trần λmax = 0,55 (Phần 1B) |
| Knowledge & Skills lấy từ đâu? | Từ kỹ năng đạt được của các khóa Completed; người dùng không tự khai báo. Dùng để kiểm tra kỹ năng tiên quyết |
| Không chấm sao thì có ảnh hưởng không? | Không. Gợi ý chỉ dùng trạng thái đã học và thứ tự thời gian, không dùng số sao |
| Not Learned khác xóa lịch sử thế nào? | Về kết quả thì **như nhau**: lượt học bị loại khỏi lịch sử, kỹ năng, **bộ đếm Markov và độ phổ biến của cả hệ thống** (dựng lại ngay ở lần gợi ý kế tiếp). Khác ở chỗ bản ghi (ngày, rating, nguồn) được giữ để truy vết, và *Mark completed* khôi phục đúng ngày học cũ |
