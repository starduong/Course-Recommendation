# Kịch bản demo trước hội đồng

> Cập nhật 25/12/2026 · **nhánh `catalog-278`** · phiên bản mô hình `hybrid-lambda-20261225-141451` (công thức λ có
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
  hàng nghìn lượt chuyển tiếp cho λ ≈ 0,48–0,53 (trên tập test λ trung vị 0,46).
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
| Markov | 77.174 lượt chuyển tiếp đếm từ bảng `interactions` |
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
  *Business English: Networking* ở người học 3).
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
| Field of Study | **Data Science, General** (CIP 30.7001) |
| Career Goal | **Data Scientists** (O*NET 15-2051.00) |
| Interests | **Machine Learning**, **Data Analysis** |
| Khóa đã học | **Tools for Data Science** (IBM) – bấm *Completed* |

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
| 5 | Foundations of Project Management | 1.004 |
| 6 | Crash Course on Python | 995 |
| 7 | Data Science Methodology | 944 |
| 8 | What is Data Science? | 795 |
| 9 | Introduction to Data Science in Python | 771 |
| 10 | Foundations of Digital Marketing and E-commerce | 754 |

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

**Thao tác:** **User Profile** → *Field of Study* gõ `data science` → chọn **Data Science, General** → *Save* →
**Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 |
|---|---|---:|---:|---:|
| 1 | Algorithmic Toolbox | 0,773 | 0,818 | 0,727 |
| 2 | Fundamentals of Graphic Design | 0,595 | 0,452 | 0,738 |
| 3 | The Data Scientist's Toolbox | 0,590 | 0,669 | 0,512 |
| 4 | Algorithms, Part I | 0,562 | 0,495 | 0,629 |
| 5 | Python for Data Science, AI & Development | 0,560 | 0,438 | 0,681 |
| 6 | Build Data Lakes and Data Warehouses on Google Cloud | 0,525 | 0,455 | 0,595 |
| 7 | Technical Support Fundamentals | 0,524 | 0,495 | 0,554 |
| 8 | Data Science Math Skills | 0,518 | 0,540 | 0,496 |
| 9 | Medical Neuroscience | 0,508 | 0,455 | 0,561 |
| 10 | Python Basics | 0,503 | 0,452 | 0,554 |

**Giải thích:**

- Nhãn Cold start biến mất; λ vẫn = 0 (chưa học khóa nào) nên điểm = 0,5·z_BGE-M3 + 0,5·z_BM25. Ví dụ #1:
  0,5 × 0,818 + 0,5 × 0,727 = 0,773.
- Ngành được biểu diễn bằng **định nghĩa CIP 2020** của mã 30.7001 (thống kê, khoa học máy tính, mô hình toán, thuật
  toán…), nên hệ thống kéo lên các khóa **thuật toán – toán – khoa học dữ liệu**: Algorithmic Toolbox, Algorithms Part I,
  The Data Scientist's Toolbox, Data Science Math Skills.
- Why của khóa #1, câu *Ngành học*: "rất sát – kỹ năng đạt được của khóa gần ngành của bạn hơn 96% số khóa chưa học (hạng
  11/278, cosine BGE-M3 0.70); từ khóa chung: computer science, computer programming, program, algorithms".
- **So với bước 1:** chỉ giữ 2/10 khóa. Từ #2 trở đi điểm sát nhau (0,50–0,60) vì chỉ có một tín hiệu (ngành) và định
  nghĩa ngành rất rộng; danh mục 278 khóa lại ít khóa đúng chủ đề, nên còn khóa lệch như *Fundamentals of Graphic Design*,
  *Medical Neuroscience* (Why ghi "có liên quan – hạng 109/278"). Đây là lý do cần thêm mục tiêu nghề.

### Bước 3 – Thêm mục tiêu nghề nghiệp

**Thao tác:** *Career Goal* gõ `data scientist` → chọn **Data Scientists** → *Save* → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 |
|---|---|---:|---:|---:|
| 1 | Data Analytics Course with Generative AI (Udemy) | 0,513 | 0,427 | 0,599 |
| 2 | Python for Data Science, AI & Development | 0,432 | 0,393 | 0,471 |
| 3 | Algorithmic Toolbox | 0,383 | 0,407 | 0,360 |
| 4 | Tools for Data Science | 0,375 | 0,205 | 0,545 |
| 5 | Data Science Methodology | 0,372 | 0,241 | 0,502 |
| 6 | Introduction to Data Science in Python | 0,371 | 0,336 | 0,407 |
| 7 | SQL for Data Science | 0,336 | 0,352 | 0,321 |
| 8 | Programming Foundations with JavaScript, HTML and CSS | 0,311 | 0,349 | 0,274 |
| 9 | Excel Fundamentals for Data Analysis | 0,310 | 0,328 | 0,293 |
| 10 | Technical Support Fundamentals | 0,303 | 0,320 | 0,285 |

**Giải thích:**

- Mục tiêu nghề được biểu diễn bằng **mô tả nghề O*NET** của *Data Scientists* ("…transform raw data into meaningful
  information using data-oriented programming languages and visualization software. Apply data mining, data modeling,
  natural language processing, and machine learning…"). Các từ khóa này khớp trực tiếp với khóa học nên **BM25 dẫn dắt**:
  khóa #1, #4, #5 có z BM25 cao hơn hẳn z BGE-M3 (ví dụ *Tools for Data Science* 0,545 so với 0,205).
- Why của khóa #1, câu *Mục tiêu nghề*: "khá sát – … hạng 17/278, cosine BGE-M3 0.71; từ khóa chung: analytics, data,
  transform, extract".
- Danh sách chuyển sang lộ trình **khoa học dữ liệu / Python / SQL**: Tools for Data Science, Data Science Methodology,
  Introduction to Data Science in Python, SQL for Data Science. Các khóa lệch (Graphic Design, Medical Neuroscience) rơi
  khỏi Top-10.
- **So với bước 2:** giữ 3/10 khóa. (Điểm thấp hơn bước 2 không có nghĩa là kém hơn: mỗi lần gợi ý được chia cho |z| lớn
  nhất của chính lần đó.)
- Khóa hợp hơn nữa bị **luật lọc** chặn: *Introduction to Data Analytics* (vị trí 1 theo điểm) và *Data Analysis with
  Python* (vị trí 4) thiếu kỹ năng đầu vào; *Share Data Through the Art of Visualization* (vị trí 2) là khóa giữa chuỗi
  Google Data Analytics.

### Bước 4 – Thêm sở thích

**Thao tác:** *Interests* chọn 2 chip **Machine Learning** và **Data Analysis** → *Save* → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 / z BM25 | Hạng ở bước 3 |
|---|---|---:|---|---|
| 1 | Data Analytics Course with Generative AI | 0,7232 | 0,646 / 0,800 | 1 |
| 2 | Python for Data Science, AI & Development | 0,6518 | 0,582 / 0,721 | 2 |
| 3 | Introduction to Data Science in Python | 0,5979 | 0,557 / 0,638 | 6 ↑ |
| 4 | Tools for Data Science | 0,5860 | 0,422 / 0,750 | 4 |
| 5 | Data Science Methodology | 0,5533 | 0,385 / 0,721 | 5 |
| 6 | **AI For Everyone** | 0,5230 | 0,564 / 0,482 | mới |
| 7 | SQL for Data Science | 0,4895 | 0,472 / 0,507 | 7 |
| 8 | **Algorithms, Part I** | 0,4891 | 0,541 / 0,437 | mới |
| 9 | Excel Fundamentals for Data Analysis | 0,4567 | 0,382 / 0,531 | 9 |
| 10 | Algorithmic Toolbox | 0,4485 | 0,508 / 0,389 | 3 ↓ |

**Giải thích:**

- Sở thích là phần hồ sơ thứ 3; khóa có chủ đề trùng sở thích được cộng điểm ở cả BGE-M3 lẫn BM25.
- *AI For Everyone* vào Top-10 nhờ sở thích Machine Learning (Why: "khá sát – hạng 46/278; từ khóa chung: machine,
  data"). *Introduction to Data Science in Python* lên từ #6 → #3.
- Rời Top-10: *Programming Foundations with JavaScript, HTML and CSS*, *Technical Support Fundamentals* (không khớp
  sở thích).
- **So với bước 3:** **giữ 8/10 khóa**, chỉ thay 2 khóa và sắp xếp lại. Sở thích là tín hiệu **tinh chỉnh** chứ không đổi
  hướng. Đây cũng là lúc hồ sơ đạt 100% trong *Profile checklist*.

### Bước 5 – Thêm lịch sử học 1 khóa

**Thao tác:** **Courses** → tìm `Tools for Data Science` (khóa #4 ở danh sách bước 4) → mở khóa → bấm **Completed** →
**Recommendations**. Không cần chấm sao: số sao không ảnh hưởng đến gợi ý. (Có thể mở **User Profile → Knowledge &
Skills** trước để thấy các kỹ năng vừa đạt: Python Programming, Jupyter, Data Science, GitHub…)

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Bằng chứng chuyển tiếp |
|---|---|---:|---:|---|---|
| 1 | Data Science Methodology | 0,6159 | **0,998** | 0,222 / 0,237 | 541/1.065 lượt (**51%**) |
| 2 | Python for Data Science, AI & Development | 0,2978 | 0,364 | 0,224 / 0,236 | 200/1.065 (19%) |
| 3 | Data Visualization with Python | 0,1131 | 0,047 | 0,150 / 0,210 | 29/1.065 (2,7%) |
| 4 | Data Analysis with Python | 0,1130 | 0,063 | 0,177 / 0,149 | 38/1.065 (3,6%) |
| 5 | What is Data Science? | 0,0875 | 0,049 | 0,109 / 0,144 | 30/1.065 (2,8%) |
| 6 | The Data Scientist's Toolbox | 0,0828 | 0,002 | 0,170 / 0,159 | 5/1.065 |
| 7 | SQL for Data Science | 0,0811 | 0,000 | 0,182 / 0,143 | 4/1.065 |
| 8 | Introduction to Data Science in Python | 0,0698 | −0,007 | 0,153 / 0,142 | 0 – nghề "rất sát – hạng 4/277", ngành hạng 1/277 |
| 9 | Introduction to Programming with MATLAB | 0,0524 | −0,007 | 0,124 / 0,101 | 0 – ngành "rất sát – hạng 3/277" |
| 10 | Data Science Math Skills | 0,0439 | 0,000 | 0,104 / 0,072 | 4/1.065 |

**Giải thích:**

- Trên hệ thống có **1.065 lượt học tiếp** sau *Tools for Data Science* → n_u = 1.065 → **λ = 0,55 × 1.065 / (1.065 + 100)
  = 0,503**. Trọng số Markov từ 0 lên 0,503; mỗi thành phần nội dung còn 0,249. Thông điệp: *khi đã có hành vi học thật
  của hàng nghìn người, hành vi trở thành tín hiệu lớn nhất, nhưng hồ sơ vẫn giữ gần một nửa trọng số.*
- Why của khóa #1: câu *Xếp hạng* "Điểm Hybrid = 0.6159; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1" và câu
  *Lịch sử* "Sau *Tools for Data Science*, **541/1.065 lượt học tiếp (51%)** trên hệ thống đã chọn khóa này." Nếu hội đồng
  hỏi điểm tính thế nào: tab **Compare** → bảng *λ formula · z-score blend*: 0,503 × 0,998 + 0,249 × 0,222 +
  0,249 × 0,237 = 0,502 + 0,055 + 0,059 = 0,616.
- **Đọc z:** z Markov 0,998 = mức cao nhất có thể trong lần gợi ý này (z gốc 15,38: khóa được chọn tiếp nhiều hơn trung
  bình 15 độ lệch chuẩn; mọi z được nhân cùng hệ số 0,998 / 15,38). Khoảng cách điểm đọc được trực tiếp: #1 (0,616) gấp
  đôi #2 (0,298) và gấp 5 lần #3 (0,113).
- 5 khóa đầu là các khóa của chương trình **IBM Data Science** (What is Data Science? → Tools for Data Science → Data
  Science Methodology → Python for Data Science → Data Analysis with Python → Data Visualization with Python).
- **Nội dung có tiếng nói thật:** *Data Analysis with Python* có nhiều lượt chuyển tiếp hơn (38 so với 29) nhưng *Data
  Visualization with Python* khớp từ khóa hồ sơ hơn (z BM25 0,210 so với 0,149), nên hai khóa gần như hòa (0,1131 và
  0,1130).
- **Kỹ năng tiên quyết được mở khóa:** *Data Analysis with Python* yêu cầu **Python Programming, Jupyter**. Why ghi "bạn
  đã đáp ứng đủ 2/2 (theo kỹ năng của các khóa bạn đã học)" – các kỹ năng này đến từ khóa vừa hoàn thành. Trước bước 5
  khóa này bị luật kỹ năng chặn. Why của khóa này còn ghi nghề "rất sát – hạng 1/277".
- **Luật lọc vẫn chặn** các bước tiếp theo khác: *Databases and SQL for Data Science with Python* (73 lượt học tiếp, vị
  trí 3 theo điểm), *Machine Learning with Python* (vị trí 6), *Introduction to Data Analytics* (vị trí 10), *Applied Data
  Science Capstone* (vị trí 12) thiếu kỹ năng đầu vào; *Getting and Cleaning Data* (vị trí 13) là khóa giữa chuỗi.
- **Đuôi danh sách:** từ #6 trở đi Markov gần như hòa (0–5 lượt, z ≈ 0), nên thứ tự do phần nội dung (≈ 50% trọng số)
  quyết định: cả 10 khóa đều thuộc khoa học dữ liệu / lập trình / toán. *Introduction to Data Science in Python* (khớp
  ngành và nghề nhất) ở #8; *Introduction to Programming with MATLAB* vào #9 nhờ ngành (định nghĩa CIP 30.7001 nhắc tới
  lập trình, mô hình toán).
- **So với bước 4:** giữ 4/10 khóa nhưng thứ tự đổi hẳn. *Tools for Data Science* biến mất khỏi danh sách (đã học → bị
  loại).

### 1.6 Tóm tắt thay đổi qua 5 bước

| Bước | Dữ liệu người dùng | λ | Tín hiệu dẫn dắt | Điểm #1 | Giữ lại so với bước trước |
|---|---|---:|---|---:|---|
| 1 | Không có gì | 0 | Độ phổ biến (cold start) | 0 | – |
| 2 | + Ngành học | 0 | BGE-M3 + BM25 (định nghĩa ngành) | 0,773 | 2/10 |
| 3 | + Mục tiêu nghề | 0 | BM25 (từ khóa nghề) | 0,513 | 3/10 |
| 4 | + Sở thích | 0 | BM25 + BGE-M3 | 0,723 | 8/10 |
| 5 | + 1 khóa đã học | 0,503 | Markov (chuỗi học) + nội dung | 0,616 | 4/10 |

Điểm #1 nằm trong (−1; 1) ở mọi bước; mỗi bước có thang riêng (chia cho |z| lớn nhất của bước đó), nên cột này chỉ để
đọc khoảng cách trong từng danh sách, không để so giữa các bước.

Câu chốt: *ngành* định hướng lĩnh vực, *nghề* làm danh sách sát mục tiêu, *sở thích* tinh chỉnh thứ tự, *lịch sử học*
chuyển sang gợi ý "bước tiếp theo" dựa trên hành vi của hàng nghìn người học thật, trong khi hồ sơ vẫn giữ ít nhất 45%.

> **Lưu ý khi demo bước 5:** khóa lịch sử phải là khóa **có nhiều dữ liệu chuyển tiếp**. Khóa ít người học tiếp cho λ nhỏ
> (ví dụ 2 lượt → λ = 0,55 × 2/102 ≈ 0,011), danh sách gần như chỉ dựa vào hồ sơ và thay đổi ít.

---

## Phần 2 – Ba người học có sẵn trong hệ thống

**Cách chọn:** chấm tự động **toàn bộ 462 người học** của bộ dữ liệu có đủ 3 trường hồ sơ (đã mã hóa CIP/O*NET) và 4–9
khóa đã học. Với mỗi người: **ẩn khóa học cuối cùng** rồi xem hệ thống có đoán lại đúng khóa đó không. Trên bản 278 khóa:
**232/462 người (50%) được đoán đúng ở #1**, 282/462 (61%) nằm trong Top-10 (bản không trần μ = 150: 234 và 284). Giữ
3 người học của các bản trước (hồ sơ khớp lịch sử, 3 lĩnh vực khác nhau); cả 3 vẫn được đoán đúng ở **#1**.

**Đăng nhập:** trang *Log in* → khung **Demo accounts** bên phải liệt kê đúng 3 tài khoản này → nhấn vào thẻ là đăng nhập
ngay (chỉ khi `ENV=development`). Cách khác: nhập email bên dưới + mật khẩu `DEMO_PASSWORD` (trong `backend/.env`). Danh
sách cố định ở `DEMO_ACCOUNTS`, `backend/app/api/routes/auth.py`.

| | Người học 1 | Người học 2 | Người học 3 |
|---|---|---|---|
| Email | `learner217905228@dataset.local` | `learner217905611@dataset.local` | `learner217907663@dataset.local` |
| User ID | 11651 | 12034 | 14086 |
| Lĩnh vực | Data Science | UX / Graphic Design | IT Support |
| Field of Study | Mathematics, General | Art/Art Studies, General | Computer Engineering, General |
| Career Goal | Data Scientists | Graphic Designers | Computer User Support Specialists |
| Interests | Data Analysis; Data Management; Personal Development | Design and Product; Personal Development; Software Development | Security; Support and Operations |
| Số khóa đã học | 9 | 6 | 4 |
| n_u → λ | 1.587 → 0,517 | 717 → 0,483 | 3.205 → 0,533 |
| Ẩn khóa cuối → hạng của khóa đó | **#1** | **#1** | **#1** |

### 2.1 Người học 1 – Data Science (`learner217905228`)

**Lịch sử học** (theo thời gian): Introduction to Data Analytics → Python for Data Science, AI & Development → Data
Analysis with Python → Data Visualization with Python → Machine Learning with Python → What is Data Science? → Tools for
Data Science → Data Science Methodology → Databases and SQL for Data Science with Python.

**Top-10:**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Điểm nhấn trong Why |
|---|---|---:|---:|---|---|
| 1 | **Applied Data Science Capstone** | 0,607 | 0,998 | 0,149 / 0,228 | Khóa capstone kết thúc chương trình IBM Data Science; "Sau *Databases and SQL…*, 30/704 lượt học tiếp"; **đủ 6/6 kỹ năng đầu vào** (Data Analysis, Model Evaluation, Python Programming…); nghề "rất sát – hạng 1/269" |
| 2 | SQL for Data Science | 0,147 | 0,092 | 0,205 / 0,208 | Nội dung gần *Databases and SQL…* đã học (cosine 0.90); 4/704 lượt |
| 3 | Introduction to Data Science in Python | 0,146 | 0,152 | 0,127 / 0,153 | Nghề "rất sát – hạng 2/269"; 5/704 lượt |
| 4 | The Data Scientist's Toolbox | 0,137 | 0,132 | 0,181 / 0,103 | Khóa 1/4 chuỗi *Data Science: Foundations using R* |
| 5 | Data Science Math Skills | 0,100 | 0,078 | 0,132 / 0,116 | Ngành Mathematics "rất sát – hạng 4/269" |
| 6 | Crash Course on Python | 0,093 | 0,104 | 0,076 / 0,086 | Khóa 1/6 chuỗi *Google IT Automation with Python*; 6/704 lượt |
| 7 | **Excel Fundamentals for Data Analysis** | 0,071 | 0,005 | 0,155 / 0,130 | Sở thích "khá sát – hạng 21/269"; nội dung gần *Introduction to Data Analytics* đã học |
| 8 | Business Analytics with Excel: Elementary to Advanced | 0,060 | 0,041 | 0,085 / 0,077 | Đủ 1/1 kỹ năng đầu vào (Microsoft Excel) |
| 9 | **Data Analytics Course with Generative AI** (Udemy) | 0,059 | −0,018 | 0,091 / 0,194 | Nghề "rất sát – hạng 13/269"; gần như không có lượt chuyển tiếp |
| 10 | Excel Skills for Business: Essentials | 0,057 | 0,038 | 0,078 / 0,078 | Khóa 1/4 chuỗi *Excel Skills for Business* |

**Giải thích:**

- Người học đã đi gần hết chương trình IBM Data Science → hệ thống đề xuất **khóa tổng kết (Capstone)** ở #1. Capstone chỉ
  được gợi ý vì người học đã có đủ 6/6 kỹ năng đầu vào từ các khóa đã học (xem **User Profile → Knowledge & Skills**).
  Điểm #1 (0,607) gấp hơn 4 lần #2 (0,147): bằng chứng chuỗi rất rõ.
- λ = 0,55 × 1.587 / (1.587 + 100) = 0,517: mỗi thành phần nội dung còn 0,241. Từ #2 trở đi Markov chỉ còn vài lượt
  chuyển tiếp, nên nội dung quyết định thứ tự: hai khóa khớp hồ sơ dữ liệu (*Excel Fundamentals for Data Analysis*, *Data
  Analytics Course with Generative AI*) vào Top-10, thay cho các khóa ít liên quan nhưng có vài lượt chuyển tiếp ở bản
  không trần (*Introduction to Generative AI*, *AI For Everyone*).
- **Kiểm chứng:** ẩn khóa cuối *Databases and SQL for Data Science with Python* → hệ thống xếp đúng khóa này **#1** (điểm
  0,625; #2 Capstone chỉ 0,233), bằng chứng: "Sau *Data Science Methodology*, 154/858 lượt học tiếp (18%) đã chọn khóa
  này".

### 2.2 Người học 2 – UX / Graphic Design (`learner217905611`)

**Lịch sử học:** Build Dynamic User Interfaces (UI) for Websites → Design a User Experience for Social Good & Prepare
for Jobs → Foundations of User Experience (UX) Design → Create High-Fidelity Designs and Prototypes in Figma → Start the
UX Design Process: Empathize, Define, and Ideate → Build Wireframes and Low-Fidelity Prototypes.

**Top-10:**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Điểm nhấn trong Why |
|---|---|---:|---:|---|---|
| 1 | **Conduct UX Research and Test Early Concepts** | 0,6688 | 0,998 | 0,350 / 0,373 | **Khóa 4/7 chuỗi Google UX Design**, khóa 3 đã học; "Sau *Build Wireframes…*, **187/348 lượt (54%)**"; đủ **14/14** kỹ năng đầu vào |
| 2 | Fundamentals of Graphic Design | 0,0784 | 0,011 | 0,153 / 0,129 | Ngành "rất sát – hạng 1/272", nghề Graphic Designers "rất sát – hạng 2/272"; 2/348 lượt |
| 3 | Surface Pattern Design: Key Principles for Amazing Patterns (Udemy) | 0,0710 | −0,005 | 0,116 / 0,168 | Sở thích "rất sát – hạng 1/272", nghề "rất sát – hạng 4/272"; không có lượt chuyển tiếp |
| 4 | Design Thinking for Innovation | 0,0683 | −0,005 | 0,121 / 0,153 | Nghề "rất sát – hạng 1/272"; cùng kỹ năng Design Thinking với khóa đã học |
| 5 | Programming Foundations with JavaScript, HTML and CSS | 0,0567 | −0,005 | 0,143 / 0,086 | Ngành "rất sát – hạng 10/272" |
| 6 | Brand Management: Aligning Business, Brand and Behaviour | 0,0566 | 0,003 | 0,122 / 0,090 | 1/348 lượt; nghề "khá sát" |
| 7 | Foundations of Digital Marketing and E-commerce | 0,0560 | 0,011 | 0,070 / 0,126 | Khóa 1/7 chuỗi Google Digital Marketing; 4/449 lượt |
| 8 | Technical Support Fundamentals | 0,0511 | 0,003 | 0,090 / 0,101 | Khóa 1/5 chuỗi Google IT Support; 3/278 lượt |
| 9 | Wind Energy | 0,0404 | −0,003 | 0,052 / 0,110 | 1/449 lượt; nghề "khá sát – hạng 49/272", sở thích "chỉ liên quan thấp" |
| 10 | Introduction to HTML5 | 0,0403 | −0,005 | 0,097 / 0,068 | Nghề "rất sát – hạng 14/272" |

**Giải thích:**

- Ví dụ rõ nhất về **gợi ý theo chuỗi khóa học**: người học đã học khóa 1, 2, 3, 5, 6, 7 của chứng chỉ Google UX Design,
  chỉ còn thiếu **khóa 4** → hệ thống đề xuất đúng khóa 4 ở #1. Hơn một nửa người học đi đúng con đường này (54%). Panel
  Why có đủ 3 loại bằng chứng: Markov, Chuỗi (khóa trước đã học) và Kỹ năng tiên quyết (14/14).
- **Trọng số của người này:** n_u = 717 → λ = 0,55 × 717 / (717 + 100) = **0,483**; BGE-M3 và BM25 mỗi bên
  (1 − 0,483) / 2 = **0,259** (bảng Compare hiện *z Markov × 0.4827, z Semantic × 0.2587, z Lexical × 0.2587*). Khóa #1: 0,483 × 0,998 + 0,259 × 0,350 + 0,259 × 0,373 = 0,669.
- Phần nội dung kéo 3 khóa thiết kế không có (hoặc gần như không có) lượt chuyển tiếp lên **#2–#4**: *Fundamentals of
  Graphic Design*, *Surface Pattern Design*, *Design Thinking for Innovation*. Đuôi danh sách vẫn còn khóa lệch (*Wind
  Energy* ở #9, điểm 0,040) vì danh mục 278 khóa không còn khóa UX nào khác (Designing for User Experience, Introduction
  to UI Design… chỉ có ở bản 4.114 khóa): từ #2 trở đi điểm chỉ 0,04–0,08, chênh nhau rất nhỏ.
- **Kiểm chứng:** ẩn khóa cuối *Build Wireframes and Low-Fidelity Prototypes* → hệ thống xếp đúng khóa này **#1** (điểm
  0,657; #2 chỉ 0,081): khóa 3/7 của chuỗi, "Sau *Start the UX Design Process…*, 251/449 lượt (56%) học tiếp khóa này".

### 2.3 Người học 3 – IT Support (`learner217907663`)

**Lịch sử học:** System Administration and IT Infrastructure Services → Technical Support Fundamentals → The Bits and
Bytes of Computer Networking → Operating Systems and You: Becoming a Power User (khóa 4, 1, 2, 3 của chứng chỉ Google
IT Support).

**Top-10:**

| # | Khóa học | Điểm | z Markov | z BGE-M3 / z BM25 | Điểm nhấn trong Why |
|---|---|---:|---:|---|---|
| 1 | **IT Security: Defense against the digital dark arts** | 0,679 | 0,998 | 0,312 / 0,316 | **Khóa 5/5 – khóa cuối chuỗi Google IT Support**; "Sau *Operating Systems and You*, **447/1.654 lượt (27%)**"; đủ **17/17** kỹ năng đầu vào |
| 2 | Introduction to the Internet of Things and Embedded Systems | 0,086 | 0,011 | 0,130 / 0,216 | Nội dung gần *The Bits and Bytes of Computer Networking* (cosine 0.77); 8/1.654 lượt |
| 3 | Crash Course on Python | 0,056 | 0,030 | 0,100 / 0,073 | Khóa 1/6 chuỗi **Google IT Automation with Python** (chứng chỉ tiếp theo); 12/1.654 lượt; ngành "rất sát – hạng 5/274" |
| 4 | AI Agents 101: Foundations of AI Agents | 0,050 | −0,006 | 0,070 / 0,158 | 1/2.077 lượt; ngành, sở thích "chỉ liên quan thấp" – BM25 khớp từ khóa với khóa đã học |
| 5 | Foundations of Cybersecurity | 0,047 | 0,005 | 0,153 / 0,040 | Sở thích Security "rất sát – hạng 14/274"; "Sau *Technical Support Fundamentals*, 10/1.468 lượt" |
| 6 | Information & Digital Literacy for University Success | 0,046 | −0,006 | 0,141 / 0,071 | Khóa 1/5 chuỗi *Academic Skills for University Success*; nội dung gần *Operating Systems and You* (cosine 0.70) |
| 7 | Introduction to Programming with MATLAB | 0,044 | 0,001 | 0,100 / 0,087 | Ngành "rất sát – hạng 1/274", nghề "rất sát – hạng 7/274" |
| 8 | Programming Foundations with JavaScript, HTML and CSS | 0,042 | 0,000 | 0,111 / 0,071 | 2/1.654 lượt |
| 9 | Business English: Networking | 0,041 | −0,006 | 0,131 / 0,056 | Nghề "rất sát – hạng 3/274" (trùng chữ *networking*) |
| 10 | Tools for Data Science | 0,037 | 0,004 | 0,080 / 0,067 | 5/1.654 lượt |

**Giải thích:**

- Khóa #1 hoàn tất chứng chỉ Google IT Support; *Crash Course on Python* (#3) mở đầu chứng chỉ kế tiếp thường gặp.
- λ = 0,55 × 3.205 / (3.205 + 100) = 0,533 (nhiều lượt chuyển tiếp nhất trong 3 người, gần trần 0,55): nội dung vẫn giữ
  46,7%. Từ #2 trở đi điểm ≤ 0,09 và thứ tự do nội dung quyết định: *Foundations of Cybersecurity* (khớp sở thích
  Security) lên #5, các khóa ngoài lĩnh vực của bản không trần (*Municipal Solid Waste Management*, *Social Media
  Marketing*) rơi khỏi Top-10.
- **Nói trung thực:** phần nội dung cũng có thể khớp theo chữ. *Business English: Networking* (#9) được nghề xếp "rất sát"
  vì trùng chữ *networking*; *AI Agents 101* (#4) có z BM25 cao nhờ từ khóa trùng với khóa đã học dù hồ sơ "chỉ liên quan
  thấp". Điểm của các khóa này rất nhỏ (0,04–0,05), cách xa khóa #1.
- **Kiểm chứng:** ẩn khóa cuối *Operating Systems and You* → hệ thống xếp đúng khóa này **#1** (điểm 0,703; khóa 3/5,
  "Sau *The Bits and Bytes of Computer Networking*, **1.104/1.849 lượt (60%)** học tiếp khóa này"), *IT Security* lùi
  xuống #2 (0,307).

#### Kiểm chứng trực tiếp trên giao diện (tùy chọn, ~1 phút)

1. **Learning History** → dòng *Operating Systems and You: Becoming a Power User* → menu → **Mark as Not Learned**.
2. **Recommendations** → khóa này lên **#1** (điểm ≈ 0,70), *IT Security* xuống #2 (≈ 0,31).
3. Quay lại **Learning History** → **Mark completed** để khôi phục (bản ghi gốc – ngày học, đánh giá – vẫn giữ nguyên vì
   Not Learned không xóa dữ liệu).

### 2.4 Điểm cần nói trung thực

- **Trần λmax = 0,55:** khi đã có lịch sử dài, λ ≈ 0,48–0,53 nên hồ sơ và nội dung giữ 47–52% trọng số. Khóa #1 (có bằng
  chứng chuỗi mạnh) vẫn đúng ở cả 3 người; đuôi danh sách sát hồ sơ hơn bản không trần nhưng vẫn có khóa lệch khi danh
  mục hết khóa đúng chủ đề, hoặc khi BM25 khớp theo chữ.
- **Vì sao trần 0,55 và μ = 100:** trần do nhóm chọn để hành vi không lấn át hồ sơ; μ và β chọn lại trên validation với
  trần đó (cùng giao thức ô 25 của notebook). Test nDCG@10 0,5548, hơn bản không trần μ = 150 +0,0015 [+0,0004; +0,0025]
  và hơn lưới gốc của notebook μ = 50 +0,0041 [+0,0027; +0,0055]. Đổi lại HR@10 giảm 0,7022 → 0,6973 và phép "ẩn khóa
  cuối" đúng ở #1 giảm 234 → 232/462 người.
- **Điểm (−1; 1) là thang tương đối:** mỗi lần gợi ý chia cho |z| lớn nhất của chính lần đó; 0,998 là mức cao nhất. Thứ
  hạng giống hệt khi dùng z gốc (có test tự động kiểm tra).
- Phép kiểm chứng "ẩn khóa cuối" có **rò rỉ dữ liệu**: bộ đếm Markov đã đếm cả lượt chuyển tiếp của chính người học
  này. Thước đo khái quát hóa đúng nghĩa là nDCG@10 / HR@10 trên tập test của notebook (xem
  [CATALOG_278.md](CATALOG_278.md) §2).

---

## Phần 3 – Compare (tùy chọn, nếu hội đồng hỏi về công thức)

Ở bất kỳ tài khoản nào: **Recommendations → Compare**. Bốn cột Hybrid, Markov, Lexical (BM25), Semantic (BGE-M3) cạnh
nhau; bảng **λ formula · z-score blend** liệt kê z của từng thành phần (đã chuẩn hóa về (−1; 1)) và điểm Hybrid cho từng
khóa (cùng phép tính với câu "Xếp hạng" trong Why this course).
Gợi ý: mở Compare ở tài khoản Phần 1 sau bước 4 và sau bước 5:

| Thời điểm | λ | Số khóa cột Hybrid trùng với Markov / Lexical (BM25) / Semantic (BGE-M3) |
|---|---:|---|
| Sau bước 4 (chỉ có hồ sơ) | 0 | 4 / **8** / 6 – Markov chưa có dữ liệu (cột Markov xếp theo độ phổ biến), Hybrid là pha trộn hai thành phần nội dung |
| Sau bước 5 (thêm 1 khóa) | 0,503 | 8 / 9 / **10** – Hybrid giữ thứ tự đầu của Markov, phần đuôi lấy các khóa nội dung xếp cao |

## Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Sao web chỉ có 278 khóa? | Bản này giữ đúng danh mục, dữ liệu, công thức và giao thức chọn tham số của notebook để số đo trên web và báo cáo so được với nhau (test nDCG@10 0,5548). Bản 4.114 khóa ở nhánh `main` ([CATALOG_278.md](CATALOG_278.md)) |
| Số `#N` trên thẻ là gì? | Thứ hạng trong Top-10 sau khi loại khóa không đủ điều kiện; thứ tự đúng bằng thứ tự điểm Hybrid |
| Vì sao điểm không bao giờ bằng 1? | z của ba thành phần được chia cho cùng một số (trị tuyệt đối lớn nhất của z trong lần gợi ý) rồi nhân 0,998, nên mọi giá trị nằm trong (−1; 1). Chỉ đổi thang hiển thị: thứ hạng, λ và tỉ lệ đóng góp giữ nguyên |
| Vì sao thêm 1 khóa học mà danh sách đổi gần hết? | λ = 0,55 · n_u/(n_u + μ): khóa đã học có 1.065 lượt chuyển tiếp nên λ = 0,55 × 1.065/1.165 = 0,503. Các bước tiếp theo có z Markov cao (tới 0,998) trong khi phần lớn khóa khác ≈ 0, nên chúng lên đầu. Khóa ít dữ liệu thì λ nhỏ và hồ sơ chiếm ưu thế |
| Vì sao có trần λmax = 0,55? | Nhóm chọn để hành vi học không lấn át hồ sơ: Markov tối đa 55%, nội dung luôn ≥ 45%. Với trần này test nDCG@10 0,5548, cao hơn bản không trần (0,5533; +0,0015 [+0,0004; +0,0025]); HR@10 giảm nhẹ 0,7022 → 0,6973. Notebook không có trần (λ = n/(n + μ)) |
| μ, β lấy ở đâu? | Chọn trên 5.000 người validation không dùng để huấn luyện, lấy TB nDCG@10 qua 6 mức dữ liệu Markov như ô 25 của notebook, trên lưới μ 1–1.000 × β 0–1 với trần 0,55 → **μ = 100, β = 0,5** (val 0,5384; μ = 50 và 150 cho 0,5383 và 0,5382 – vùng đỉnh phẳng). Tập test chỉ dùng để xác nhận sau khi chọn |
| Vì sao chỉ thêm ngành mà kết quả còn lẫn khóa lệch? | Ngành được biểu diễn bằng định nghĩa CIP 2020, vốn rất rộng; danh mục 278 khóa lại ít khóa đúng chủ đề. Mục tiêu nghề (mô tả O*NET) cụ thể hơn nên làm danh sách sát hẳn |
| Knowledge & Skills lấy từ đâu? | Từ kỹ năng đạt được của các khóa Completed; người dùng không tự khai báo. Dùng để kiểm tra kỹ năng tiên quyết |
| Không chấm sao thì có ảnh hưởng không? | Không. Gợi ý chỉ dùng trạng thái đã học và thứ tự thời gian, không dùng số sao |
| Not Learned khác xóa lịch sử thế nào? | Not Learned giữ nguyên bản ghi (ngày, rating, nguồn) để truy vết và khôi phục, nhưng loại khỏi mọi tính toán "đã học" |
