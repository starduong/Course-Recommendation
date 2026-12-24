# Kịch bản demo trước hội đồng

> Cập nhật 25/12/2026 · **nhánh `catalog-278`** · phiên bản mô hình `hybrid-lambda-20261224-234649` (công thức λ đúng
> notebook mục 3b: μ = 50, β = 0,5, không trần) · danh mục **278 khóa** · **20.544 người học, 97.719 lượt học** của
> `data_Final_can_bang`. Bản 4.114 khóa (nhánh `main`) có kịch bản riêng trong DEMO.md của nhánh đó.
> Mọi danh sách và câu giải thích dưới đây là **kết quả chạy thật** trên engine của hệ thống (Top-10, chế độ Hybrid).
> Engine là tất định: cùng hồ sơ + cùng lịch sử → cùng danh sách. Mỗi tài khoản thử bấm *Completed* đều cộng thêm lượt
> học vào Markov, nên xóa tài khoản thử sau khi tập dượt.

## Công thức cần nhớ khi giải thích

```
Điểm Hybrid = λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25        β = 0,5
λ = n_u / (n_u + μ)                                                       μ = 50
```

- **z** = điểm chuẩn hóa z-score trên các khóa chưa học (0 = mức trung bình).
- **n_u** = số lượt chuyển tiếp (khóa A → khóa B) trên hệ thống xuất phát từ các khóa người dùng đã học.
  Chưa học khóa nào → n_u = 0 → λ = 0 → chỉ dùng nội dung (BGE-M3 + BM25, mỗi bên 0,5).
- **Không có trần:** đúng như notebook. Lịch sử có hàng trăm lượt chuyển tiếp thì λ ≈ 0,9–0,98, Markov gần như quyết định
  thứ tự (trên tập test λ trung vị 0,91).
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
| Kết quả test (giao thức notebook) | nDCG@10 **0,5507**, HR@10 0,7004, MRR 0,5130 |

**Câu trả lời ngắn khi được hỏi "sao web chỉ có 278 khóa":** *bản này giữ đúng danh mục, dữ liệu và tham số của notebook
để số đo trên web và trong báo cáo là một. Mô hình không gắn vào danh sách khóa cụ thể, nên bản 4.114 khóa (nhánh `main`)
phục vụ danh mục lớn hơn mà không cần huấn luyện lại.*

**Giới hạn cần nói trung thực:**

- **Danh mục hẹp.** Một số chủ đề chỉ có 1–4 khóa (Patient Care 1, Public Health 1, Finance 3, Law 3, Economics 4). Hồ
  sơ thuộc các ngành này nhận Top-10 phần lớn là khóa không liên quan, dù mô hình đúng đến đâu.
- **Markov chiếm gần hết trọng số khi đã có lịch sử** (λ ≈ 0,93–0,98 ở 3 người học Phần 2). Khóa #1 thường đúng và có
  bằng chứng mạnh, nhưng đuôi danh sách có thể lẫn khóa phổ biến ngoài lĩnh vực vì chỉ cần vài lượt chuyển tiếp là vượt
  phần nội dung. Bản `main` thêm trần λmax = 0,4 để khắc phục điểm này.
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
| 1 | Algorithmic Toolbox | 1,66 | 1,76 | 1,57 |
| 2 | Fundamentals of Graphic Design | 1,28 | 0,97 | 1,59 |
| 3 | The Data Scientist's Toolbox | 1,27 | 1,44 | 1,10 |
| 4 | Algorithms, Part I | 1,21 | 1,07 | 1,35 |
| 5 | Python for Data Science, AI & Development | 1,20 | 0,94 | 1,47 |
| 6 | Build Data Lakes and Data Warehouses on Google Cloud | 1,13 | 0,98 | 1,28 |
| 7 | Technical Support Fundamentals | 1,13 | 1,07 | 1,19 |
| 8 | Data Science Math Skills | 1,12 | 1,16 | 1,07 |
| 9 | Medical Neuroscience | 1,09 | 0,98 | 1,21 |
| 10 | Python Basics | 1,08 | 0,97 | 1,19 |

**Giải thích:**

- Nhãn Cold start biến mất; λ vẫn = 0 (chưa học khóa nào) nên điểm = 0,5·z_BGE-M3 + 0,5·z_BM25.
- Ngành được biểu diễn bằng **định nghĩa CIP 2020** của mã 30.7001 (thống kê, khoa học máy tính, mô hình toán, thuật
  toán…), nên hệ thống kéo lên các khóa **thuật toán – toán – khoa học dữ liệu**: Algorithmic Toolbox, Algorithms Part I,
  The Data Scientist's Toolbox, Data Science Math Skills.
- Why của khóa #1, câu *Ngành học*: "rất sát – kỹ năng đạt được của khóa gần ngành của bạn hơn 96% số khóa chưa học (hạng
  11/278, cosine BGE-M3 0.70); từ khóa chung: computer science, computer programming, program, algorithms".
- **So với bước 1:** chỉ giữ 2/10 khóa. Điểm thấp (≈1,1–1,7) và sát nhau vì chỉ có một tín hiệu (ngành) và định nghĩa
  ngành rất rộng; danh mục 278 khóa lại ít khóa đúng chủ đề, nên còn khóa lệch như *Fundamentals of Graphic Design*,
  *Medical Neuroscience* (Why ghi "có liên quan – hạng 109/278"). Đây là lý do cần thêm mục tiêu nghề.

### Bước 3 – Thêm mục tiêu nghề nghiệp

**Thao tác:** *Career Goal* gõ `data scientist` → chọn **Data Scientists** → *Save* → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | z BGE-M3 | z BM25 |
|---|---|---:|---:|---:|
| 1 | Data Analytics Course with Generative AI (Udemy) | 2,03 | 1,69 | 2,37 |
| 2 | Python for Data Science, AI & Development | 1,71 | 1,56 | 1,87 |
| 3 | Algorithmic Toolbox | 1,52 | 1,61 | 1,43 |
| 4 | Tools for Data Science | 1,48 | 0,81 | 2,16 |
| 5 | Data Science Methodology | 1,47 | 0,96 | 1,99 |
| 6 | Introduction to Data Science in Python | 1,47 | 1,33 | 1,61 |
| 7 | SQL for Data Science | 1,33 | 1,39 | 1,27 |
| 8 | Programming Foundations with JavaScript, HTML and CSS | 1,23 | 1,38 | 1,08 |
| 9 | Excel Fundamentals for Data Analysis | 1,23 | 1,30 | 1,16 |
| 10 | Technical Support Fundamentals | 1,20 | 1,27 | 1,13 |

**Giải thích:**

- Mục tiêu nghề được biểu diễn bằng **mô tả nghề O*NET** của *Data Scientists* ("…transform raw data into meaningful
  information using data-oriented programming languages and visualization software. Apply data mining, data modeling,
  natural language processing, and machine learning…"). Các từ khóa này khớp trực tiếp với khóa học nên **BM25 tăng**
  (z tới 2,37) và dẫn dắt danh sách.
- Why của khóa #1, câu *Mục tiêu nghề*: "khá sát – … hạng 17/278, cosine BGE-M3 0.71; từ khóa chung: analytics, data,
  transform, extract".
- Danh sách chuyển sang lộ trình **khoa học dữ liệu / Python / SQL**: Tools for Data Science, Data Science Methodology,
  Introduction to Data Science in Python, SQL for Data Science. Các khóa lệch (Graphic Design, Medical Neuroscience) rơi
  khỏi Top-10.
- **So với bước 2:** giữ 3/10 khóa, điểm #1 tăng 1,66 → 2,03.
- Khóa hợp hơn nữa bị **luật lọc** chặn: *Introduction to Data Analytics* (vị trí 1 theo điểm) và *Data Analysis with
  Python* (vị trí 4) thiếu kỹ năng đầu vào; *Share Data Through the Art of Visualization* (vị trí 2) là khóa giữa chuỗi
  Google Data Analytics.

### Bước 4 – Thêm sở thích

**Thao tác:** *Interests* chọn 2 chip **Machine Learning** và **Data Analysis** → *Save* → **Recommendations**.

**Kết quả (Top-10):**

| # | Khóa học | Điểm | Hạng ở bước 3 |
|---|---|---:|---|
| 1 | Data Analytics Course with Generative AI | 2,21 | 1 |
| 2 | Python for Data Science, AI & Development | 1,99 | 2 |
| 3 | Introduction to Data Science in Python | 1,83 | 6 ↑ |
| 4 | Tools for Data Science | 1,79 | 4 |
| 5 | Data Science Methodology | 1,69 | 5 |
| 6 | **AI For Everyone** | 1,60 | mới |
| 7 | SQL for Data Science | 1,49 | 7 |
| 8 | **Algorithms, Part I** | 1,49 | mới |
| 9 | Excel Fundamentals for Data Analysis | 1,39 | 9 |
| 10 | Algorithmic Toolbox | 1,37 | 3 ↓ |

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

| # | Khóa học | Điểm | z Markov | Bằng chứng chuyển tiếp |
|---|---|---:|---:|---|
| 1 | Data Science Methodology | 14,85 | 15,38 | 541/1.065 lượt (**51%**) |
| 2 | Python for Data Science, AI & Development | 5,52 | 5,62 | 200/1.065 (19%) |
| 3 | Data Analysis with Python | 1,05 | 0,98 | 38/1.065 (3,6%) |
| 4 | Data Visualization with Python | 0,81 | 0,72 | 29/1.065 (2,7%) |
| 5 | What is Data Science? | 0,80 | 0,75 | 30/1.065 (2,8%) |
| 6 | The Data Scientist's Toolbox | 0,15 | 0,03 | 5/1.065 |
| 7 | SQL for Data Science | 0,12 | 0,00 | 4/1.065 |
| 8 | Data Science Math Skills | 0,07 | 0,00 | 4/1.065 |
| 9 | Algorithmic Toolbox | 0,00 | −0,05 | 0 – vào nhờ nội dung |
| 10 | Introduction to Data Science in Python | 0,00 | −0,11 | 0 – vào nhờ nghề "rất sát – hạng 4/277" |

**Giải thích:**

- Trên hệ thống có **1.065 lượt học tiếp** sau *Tools for Data Science* → n_u = 1.065 → **λ = 1.065 / (1.065 + 50) =
  0,955**. Trọng số Markov từ 0 lên 0,955; mỗi thành phần nội dung chỉ còn 0,022. Thông điệp: *khi đã có hành vi học thật
  của hàng nghìn người, công thức notebook gần như chỉ dựa vào hành vi.*
- Why của khóa #1: câu *Xếp hạng* "Điểm Hybrid = 14.847; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1" và câu
  *Lịch sử* "Sau *Tools for Data Science*, **541/1.065 lượt học tiếp (51%)** trên hệ thống đã chọn khóa này." Nếu hội đồng
  hỏi điểm tính thế nào: tab **Compare** → bảng *λ formula · z-score blend*: 0,955×15,38 + 0,022×3,42 + 0,022×3,66 =
  14,85.
- 5 khóa đầu là các khóa của chương trình **IBM Data Science** (What is Data Science? → Tools for Data Science → Data
  Science Methodology → Python for Data Science → Data Analysis with Python → Data Visualization with Python).
- **Kỹ năng tiên quyết được mở khóa:** *Data Analysis with Python* yêu cầu **Python Programming, Jupyter**. Why ghi "bạn
  đã đáp ứng đủ 2/2 (theo kỹ năng của các khóa bạn đã học)" – các kỹ năng này đến từ khóa vừa hoàn thành. Trước bước 5
  khóa này bị luật kỹ năng chặn.
- **Luật lọc vẫn chặn** các bước tiếp theo khác: *Databases and SQL for Data Science with Python* (73 lượt học tiếp, vị
  trí 3 theo điểm), *Machine Learning with Python*, *Applied Data Science Capstone* thiếu kỹ năng đầu vào.
- **Đuôi danh sách:** từ #6 trở đi Markov gần như hòa (0–5 lượt), điểm chỉ còn ≈ 0–0,15 và thứ tự do nội dung quyết định
  với trọng số rất nhỏ.
- **So với bước 4:** giữ 5/10 khóa nhưng thứ tự đổi hẳn; điểm #1 tăng từ 2,21 lên 14,85 vì z_Markov lớn (khóa này được
  chọn tiếp nhiều hơn trung bình 15 độ lệch chuẩn). *Tools for Data Science* biến mất khỏi danh sách (đã học → bị loại).

### 1.6 Tóm tắt thay đổi qua 5 bước

| Bước | Dữ liệu người dùng | λ | Tín hiệu dẫn dắt | Điểm #1 | Giữ lại so với bước trước |
|---|---|---:|---|---:|---|
| 1 | Không có gì | 0 | Độ phổ biến (cold start) | 0 | – |
| 2 | + Ngành học | 0 | BGE-M3 + BM25 (định nghĩa ngành) | 1,66 | 2/10 |
| 3 | + Mục tiêu nghề | 0 | BM25 (từ khóa nghề) | 2,03 | 3/10 |
| 4 | + Sở thích | 0 | BM25 + BGE-M3 | 2,21 | 8/10 |
| 5 | + 1 khóa đã học | 0,955 | Markov (chuỗi học) | 14,85 | 5/10 |

Câu chốt: *ngành* định hướng lĩnh vực, *nghề* làm danh sách sát mục tiêu, *sở thích* tinh chỉnh thứ tự, *lịch sử học*
chuyển sang gợi ý "bước tiếp theo" dựa trên hành vi của hàng nghìn người học thật.

> **Lưu ý khi demo bước 5:** khóa lịch sử phải là khóa **có nhiều dữ liệu chuyển tiếp**. Khóa ít người học tiếp cho λ nhỏ
> (ví dụ 2 lượt → λ = 2/52 ≈ 0,04), danh sách gần như chỉ dựa vào hồ sơ và thay đổi ít.

---

## Phần 2 – Ba người học có sẵn trong hệ thống

**Cách chọn:** chấm tự động **toàn bộ 462 người học** của bộ dữ liệu có đủ 3 trường hồ sơ (đã mã hóa CIP/O*NET) và 4–9
khóa đã học. Với mỗi người: **ẩn khóa học cuối cùng** rồi xem hệ thống có đoán lại đúng khóa đó không. Trên bản 278 khóa:
**234/462 người (51%) được đoán đúng ở #1**, 284/462 (61%) nằm trong Top-10. Giữ 3 người học của các bản trước (hồ sơ
khớp lịch sử, 3 lĩnh vực khác nhau); cả 3 vẫn được đoán đúng ở **#1**.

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
| n_u → λ | 1.587 → 0,970 | 717 → 0,935 | 3.205 → 0,985 |
| Ẩn khóa cuối → hạng của khóa đó | **#1** | **#1** | **#1** |

### 2.1 Người học 1 – Data Science (`learner217905228`)

**Lịch sử học** (theo thời gian): Introduction to Data Analytics → Python for Data Science, AI & Development → Data
Analysis with Python → Data Visualization with Python → Machine Learning with Python → What is Data Science? → Tools for
Data Science → Data Science Methodology → Databases and SQL for Data Science with Python.

**Top-10:**

| # | Khóa học | Điểm | z Markov | Điểm nhấn trong Why |
|---|---|---:|---:|---|
| 1 | **Applied Data Science Capstone** | 14,27 | 14,63 | Khóa capstone kết thúc chương trình IBM Data Science; "Sau *Databases and SQL…*, 30/704 lượt học tiếp"; **đủ 6/6 kỹ năng đầu vào** (Data Analysis, Model Evaluation, Python Programming…) |
| 2 | Introduction to Data Science in Python | 2,22 | 2,22 | Nghề "rất sát"; 5/704 lượt |
| 3 | The Data Scientist's Toolbox | 1,94 | 1,93 | Khóa 1/4 chuỗi *Data Science: Foundations using R* |
| 4 | Crash Course on Python | 1,52 | 1,53 | Khóa 1/6 chuỗi *Google IT Automation with Python* |
| 5 | SQL for Data Science | 1,40 | 1,35 | Nghề "khá sát"; z BGE-M3 3,00, z BM25 3,05 |
| 6 | Introduction to Generative AI | 1,37 | 1,42 | 6/704 lượt; nghề "chỉ liên quan thấp" |
| 7 | Data Science Math Skills | 1,16 | 1,14 | Ngành Mathematics |
| 8 | Business Analytics with Excel: Elementary to Advanced | 0,62 | 0,60 | Đủ 1/1 kỹ năng đầu vào (Microsoft Excel) |
| 9 | Excel Skills for Business: Essentials | 0,57 | 0,55 | Khóa 1/4 chuỗi *Excel Skills for Business* |
| 10 | AI For Everyone | 0,37 | 0,35 | "Sau *Data Science Methodology*, 3/858 lượt" |

**Giải thích:**

- Người học đã đi gần hết chương trình IBM Data Science → hệ thống đề xuất **khóa tổng kết (Capstone)** ở #1. Capstone chỉ
  được gợi ý vì người học đã có đủ 6/6 kỹ năng đầu vào từ các khóa đã học (xem **User Profile → Knowledge & Skills**).
- λ = 0,970: điểm gần như bằng z_Markov (cột Điểm ≈ cột z Markov). Khóa *Introduction to Generative AI* vào #6 chỉ nhờ 6
  lượt chuyển tiếp dù hồ sơ "chỉ liên quan thấp" – ví dụ cho giới hạn của công thức không trần.
- **Kiểm chứng:** ẩn khóa cuối *Databases and SQL for Data Science with Python* → hệ thống xếp đúng khóa này **#1** (điểm
  15,18), bằng chứng: "Sau *Data Science Methodology*, 154/858 lượt học tiếp (18%) đã chọn khóa này".

### 2.2 Người học 2 – UX / Graphic Design (`learner217905611`)

**Lịch sử học:** Build Dynamic User Interfaces (UI) for Websites → Design a User Experience for Social Good & Prepare
for Jobs → Foundations of User Experience (UX) Design → Create High-Fidelity Designs and Prototypes in Figma → Start the
UX Design Process: Empathize, Define, and Ideate → Build Wireframes and Low-Fidelity Prototypes.

**Top-10:**

| # | Khóa học | Điểm | z Markov | Điểm nhấn trong Why |
|---|---|---:|---:|---|
| 1 | **Conduct UX Research and Test Early Concepts** | 15,76 | 16,44 | **Khóa 4/7 chuỗi Google UX Design**, khóa 3 đã học; "Sau *Build Wireframes…*, **187/348 lượt (54%)**"; đủ **14/14** kỹ năng đầu vào |
| 2 | Fundamentals of Graphic Design | 0,33 | 0,19 | Nghề Graphic Designers "rất sát"; 2/348 lượt |
| 3 | Foundations of Digital Marketing and E-commerce | 0,27 | 0,18 | Khóa 1/7 chuỗi Google Digital Marketing; 4/449 lượt |
| 4 | Brand Management: Aligning Business, Brand and Behaviour | 0,16 | 0,05 | 1/348 lượt |
| 5 | Technical Support Fundamentals | 0,15 | 0,05 | Khóa 1/5 chuỗi Google IT Support; 3/278 lượt |
| 6 | Introduction to Social Media Marketing | 0,13 | 0,09 | 2/348 lượt |
| 7 | Surface Pattern Design: Key Principles for Amazing Patterns (Udemy) | 0,08 | −0,08 | Nghề "rất sát", không có lượt chuyển tiếp |
| 8 | Design Thinking for Innovation | 0,07 | −0,08 | Nghề "rất sát" |
| 9 | Programming Foundations with JavaScript, HTML and CSS | 0,05 | −0,08 | Nghề "khá sát" |
| 10 | Tools for Data Science | 0,04 | 0,01 | 1/348 lượt; nghề "chỉ liên quan thấp" |

**Giải thích:**

- Ví dụ rõ nhất về **gợi ý theo chuỗi khóa học**: người học đã học khóa 1, 2, 3, 5, 6, 7 của chứng chỉ Google UX Design,
  chỉ còn thiếu **khóa 4** → hệ thống đề xuất đúng khóa 4 ở #1. Hơn một nửa người học đi đúng con đường này (54%). Panel
  Why có đủ 3 loại bằng chứng: Markov, Chuỗi (khóa trước đã học) và Kỹ năng tiên quyết (14/14).
- #2–#10 có điểm rất thấp (≤ 0,33) vì λ = 0,935: khóa có 1–4 lượt chuyển tiếp (Digital Marketing, Technical Support…)
  đứng trên khóa thiết kế khớp nghề nhưng không có lượt chuyển tiếp (Surface Pattern Design, Design Thinking). Đây là
  hạn chế cần nói của công thức không trần; bản `main` (λmax = 0,4) cho đuôi danh sách toàn khóa thiết kế / UX.
- Danh mục 278 khóa không có các khóa UX khác (Designing for User Experience, Introduction to UI Design… chỉ có ở bản
  4.114 khóa).
- **Kiểm chứng:** ẩn khóa cuối *Build Wireframes and Low-Fidelity Prototypes* → hệ thống xếp đúng khóa này **#1** (điểm
  15,25): khóa 3/7 của chuỗi, "Sau *Start the UX Design Process…*, 251/449 lượt (56%) học tiếp khóa này".

### 2.3 Người học 3 – IT Support (`learner217907663`)

**Lịch sử học:** System Administration and IT Infrastructure Services → Technical Support Fundamentals → The Bits and
Bytes of Computer Networking → Operating Systems and You: Becoming a Power User (khóa 4, 1, 2, 3 của chứng chỉ Google
IT Support).

**Top-10:**

| # | Khóa học | Điểm | z Markov | Điểm nhấn trong Why |
|---|---|---:|---:|---|
| 1 | **IT Security: Defense against the digital dark arts** | 16,27 | 16,45 | **Khóa 5/5 – khóa cuối chuỗi Google IT Support**; "Sau *Operating Systems and You*, **447/1.654 lượt (27%)**"; đủ **17/17** kỹ năng đầu vào |
| 2 | Crash Course on Python | 0,51 | 0,50 | Khóa 1/6 chuỗi **Google IT Automation with Python** (chứng chỉ tiếp theo); 12/1.654 lượt |
| 3 | Introduction to the Internet of Things and Embedded Systems | 0,22 | 0,17 | Ngành Computer Engineering (z BM25 3,56); 8/1.654 lượt |
| 4 | What is Data Science? | 0,14 | 0,14 | 5/1.654 lượt |
| 5 | Foundations of Project Management | 0,14 | 0,13 | Khóa 1/6 chuỗi Google Project Management |
| 6 | Foundations of Cybersecurity | 0,10 | 0,08 | "Sau *Technical Support Fundamentals*, 10/1.468 lượt"; z BGE-M3 2,52 |
| 7 | Municipal Solid Waste Management in Developing Countries | 0,10 | 0,09 | 7/1.654 lượt |
| 8 | Introduction to Social Media Marketing | 0,10 | 0,10 | 5/1.654 lượt |
| 9 | Introduction to HTML5 | 0,09 | 0,09 | 6/1.654 lượt |
| 10 | Tools for Data Science | 0,08 | 0,07 | 5/1.654 lượt |

**Giải thích:**

- Khóa #1 hoàn tất chứng chỉ Google IT Support; #2 *Crash Course on Python* mở đầu chứng chỉ kế tiếp thường gặp.
- λ = 0,985 (n_u = 3.205 – nhiều nhất trong 3 người): từ #3 trở đi điểm ≤ 0,22 và thứ tự gần như theo số lượt chuyển
  tiếp 5–8, nên đuôi danh sách lẫn khóa ngoài lĩnh vực (*Municipal Solid Waste Management*, *Social Media Marketing*).
  Đây là ví dụ rõ nhất cho đánh đổi của công thức notebook; chỉ *Foundations of Cybersecurity* và *IoT* khớp hồ sơ.
- **Kiểm chứng:** ẩn khóa cuối *Operating Systems and You* → hệ thống xếp đúng khóa này **#1** (điểm 15,63; khóa 3/5,
  "Sau *The Bits and Bytes of Computer Networking*, **1.104/1.849 lượt (60%)** học tiếp khóa này"), *IT Security* lùi
  xuống #2 (4,88).

#### Kiểm chứng trực tiếp trên giao diện (tùy chọn, ~1 phút)

1. **Learning History** → dòng *Operating Systems and You: Becoming a Power User* → menu → **Mark as Not Learned**.
2. **Recommendations** → khóa này lên **#1** (điểm ≈ 15,6), *IT Security* xuống #2.
3. Quay lại **Learning History** → **Mark completed** để khôi phục (bản ghi gốc – ngày học, đánh giá – vẫn giữ nguyên vì
   Not Learned không xóa dữ liệu).

### 2.4 Điểm cần nói trung thực

- **Công thức notebook không có trần:** λ ≈ 0,93–0,98 nên hồ sơ chỉ còn 1–3% trọng số khi đã có lịch sử dài; đuôi danh
  sách của người học 2 và 3 lẫn khóa phổ biến ngoài lĩnh vực. Khóa #1 (có bằng chứng chuỗi mạnh) vẫn đúng ở cả 3 người.
  Bản `main` thêm trần λmax = 0,4 (chọn trên validation): test nDCG@10 0,5507 → 0,5548, HR@10 0,7004 → 0,6942.
- Phép kiểm chứng "ẩn khóa cuối" có **rò rỉ dữ liệu**: bộ đếm Markov đã đếm cả lượt chuyển tiếp của chính người học
  này. Thước đo khái quát hóa đúng nghĩa là nDCG@10 / HR@10 trên tập test của notebook (xem
  [CATALOG_278.md](CATALOG_278.md) §2).

---

## Phần 3 – Compare (tùy chọn, nếu hội đồng hỏi về công thức)

Ở bất kỳ tài khoản nào: **Recommendations → Compare**. Bốn cột Hybrid, Markov, Lexical (BM25), Semantic (BGE-M3) cạnh
nhau; bảng **λ formula · z-score blend** liệt kê z của từng thành phần và điểm Hybrid cho từng khóa (cùng phép tính với
câu "Xếp hạng" trong Why this course). Gợi ý: mở Compare ở tài khoản Phần 1 sau bước 4 và sau bước 5:

| Thời điểm | λ | Số khóa cột Hybrid trùng với Markov / Lexical (BM25) / Semantic (BGE-M3) |
|---|---:|---|
| Sau bước 4 (chỉ có hồ sơ) | 0 | 4 / **8** / 6 – Markov chưa có dữ liệu (cột Markov xếp theo độ phổ biến), Hybrid là pha trộn hai thành phần nội dung |
| Sau bước 5 (thêm 1 khóa) | 0,955 | **9** / 8 / 9 – Hybrid gần như trùng Markov |

## Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| Sao web chỉ có 278 khóa? | Bản này giữ đúng danh mục, dữ liệu và tham số của notebook để số đo trên web và báo cáo là một (test nDCG@10 0,5507). Bản 4.114 khóa ở nhánh `main` ([CATALOG_278.md](CATALOG_278.md)) |
| Số `#N` trên thẻ là gì? | Thứ hạng trong Top-10 sau khi loại khóa không đủ điều kiện; thứ tự đúng bằng thứ tự điểm Hybrid |
| Vì sao thêm 1 khóa học mà danh sách đổi gần hết? | λ = n_u/(n_u + μ): khóa đã học có 1.065 lượt chuyển tiếp nên λ = 0,955. z_Markov của các bước tiếp theo lớn (tới 15) nên chúng lên đầu. Khóa ít dữ liệu thì λ nhỏ và hồ sơ chiếm ưu thế |
| Sao không có trần λmax? | Bản này giữ đúng công thức notebook mục 3b. Trần λmax = 0,4 là cải tiến của bản `main`, chọn trên validation cùng giao thức (test nDCG@10 0,5507 → 0,5548) |
| μ, β lấy ở đâu? | Chọn trên tập validation, đúng lưới ô 25 của notebook (μ ∈ {1, 2, 5, 10, 20, 50}, β ∈ {0; 0,1; …; 1}): μ = 50, β = 0,5 – trùng notebook |
| Vì sao chỉ thêm ngành mà kết quả còn lẫn khóa lệch? | Ngành được biểu diễn bằng định nghĩa CIP 2020, vốn rất rộng; danh mục 278 khóa lại ít khóa đúng chủ đề. Mục tiêu nghề (mô tả O*NET) cụ thể hơn nên làm danh sách sát hẳn |
| Knowledge & Skills lấy từ đâu? | Từ kỹ năng đạt được của các khóa Completed; người dùng không tự khai báo. Dùng để kiểm tra kỹ năng tiên quyết |
| Không chấm sao thì có ảnh hưởng không? | Không. Gợi ý chỉ dùng trạng thái đã học và thứ tự thời gian, không dùng số sao |
| Not Learned khác xóa lịch sử thế nào? | Not Learned giữ nguyên bản ghi (ngày, rating, nguồn) để truy vết và khôi phục, nhưng loại khỏi mọi tính toán "đã học" |
