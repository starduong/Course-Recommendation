# TỔNG QUAN WEB HỆ THỐNG GỢI Ý KHÓA HỌC – CourseRec AI

> **Nhánh `catalog-278`:** các ví dụ số và số đo trong tài liệu này được đo trên bản **4.114 khóa** (nhánh `main`,
> công thức λ có trần λmax = 0,4). Cách tính không đổi; trên bản 278 khóa (công thức notebook, không trần) các con số
> khác. Số liệu của bản 278 khóa: [CATALOG_278.md](../CATALOG_278.md) và [DEMO.md](../DEMO.md).

## 0. Công cụ xây dựng hệ thống

Hệ thống được xây dựng theo mô hình **client – server** gồm ba tầng:

- giao diện web (Frontend);
- máy chủ ứng dụng kèm bộ máy gợi ý (Backend + Recommendation Engine);
- cơ sở dữ liệu quan hệ có hỗ trợ vector.

**Bảng 0.1. Công cụ và thư viện sử dụng**

| Tầng          | Công cụ / thư viện                               | Vai trò trong hệ thống                                                                                   |
| ------------- | ------------------------------------------------ | -------------------------------------------------------------------------------------------------------- |
| Frontend      | **React 18** + **TypeScript 5**                  | Xây dựng giao diện theo component, kiểm tra kiểu dữ liệu khi biên dịch                                   |
|               | **Vite 5**                                       | Công cụ build và máy chủ phát triển                                                                      |
|               | **Tailwind CSS 3**                               | Thiết kế giao diện theo hướng tiện ích (utility-first), đồng bộ màu sắc và khoảng cách                    |
|               | React Router 6                                   | Điều hướng giữa các trang (SPA)                                                                          |
|               | TanStack React Query 5, Axios                    | Gọi REST API, lưu đệm (cache) và tự làm mới dữ liệu                                                      |
|               | lucide-react                                     | Bộ biểu tượng                                                                                            |
| Backend       | **Python** + **FastAPI**, Uvicorn                | Xây dựng REST API (`/api/...`), tự sinh tài liệu OpenAPI                                                 |
|               | SQLAlchemy 2, Pydantic 2, psycopg 3              | Ánh xạ đối tượng – quan hệ (ORM), kiểm tra dữ liệu vào/ra, kết nối PostgreSQL                            |
|               | PyJWT, bcrypt                                    | Xác thực bằng JSON Web Token, băm mật khẩu                                                               |
| Mô hình AI    | **sentence-transformers** (`BAAI/bge-m3`)        | Mã hóa văn bản thành vector ngữ nghĩa 1.024 chiều                                                        |
|               | **XGBoost** (LambdaMART, `rank:ndcg`)            | Ghép 54 ô điểm so khớp thành một điểm cho mỗi họ nội dung (BM25, BGE-M3)                                 |
|               | scikit-learn                                     | Tách từ (unigram + bigram) để tính BM25                                                                  |
|               | **PyTorch**                                      | Chạy mô hình BGE-M3 trên CPU                                                                             |
|               | NumPy, SciPy, pandas                             | Xử lý ma trận, ma trận thưa (Markov, BM25), dữ liệu bảng                                                 |
| Cơ sở dữ liệu | **PostgreSQL 17** + **pgvector 0.8**             | Lưu dữ liệu quan hệ cùng vector dense (`vector(1024)`) và vector thưa BM25 (`sparsevec`)               |
| Nghiên cứu    | Jupyter Notebook, Google Colab, Kaggle           | Thực nghiệm, so sánh thuật toán                                                                          |
| Môi trường    | Visual Studio Code, Windows 11                   | Phát triển và chạy thử                                                                                   |

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG1[" "]
    direction LR
    U([Người dùng]) --> FE["Frontend<br/>React + TypeScript"]
    FE -- "REST API + JWT" --> BE["Backend<br/>FastAPI"]
    BE --> ENG["Recommendation Engine<br/>Markov + BGE-M3 + BM25 (công thức λ)"]
    BE --> DB[("PostgreSQL + pgvector")]
    ENG --> DB
  end
  style BG1 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

_Hình 0.1. Kiến trúc tổng quát của hệ thống_

---

## 1. Ý tưởng hệ thống

### 1.1. Bài toán

Trên các nền tảng học trực tuyến như Coursera, người học phải chọn trong hàng nghìn khóa học. Vì vậy họ khó biết **nên học gì tiếp theo** để phù hợp với ngành học, mục tiêu nghề nghiệp và những gì đã học.

Đề tài xây dựng một **website gợi ý khóa học cá nhân hóa** để giải quyết vấn đề này. Website đưa phương pháp tốt nhất trong phần thực nghiệm (công thức lai λ, Chương 3) vào một hệ thống chạy thực tế, có giải thích cho từng gợi ý.

### 1.2. Dữ liệu

Ứng dụng dùng đúng **tập dữ liệu đánh giá** của đồ án (Coursera kết hợp Udemy) làm dữ liệu người học. Danh mục khóa học được mở rộng thêm các khóa Coursera phổ biến để người dùng có nhiều lựa chọn hơn.

**Bảng 1.1. Dữ liệu trong cơ sở dữ liệu của ứng dụng**

| Thành phần                                                    |                              Số lượng |
| ------------------------------------------------------------- | ------------------------------------: |
| Khóa học của tập dữ liệu đánh giá                             |        278 (178 Coursera + 100 Udemy) |
| Khóa học Coursera phổ biến bổ sung                            |                                 3.836 |
| **Tổng catalog phục vụ trên web**                             |                             **4.114** |
| Người học của tập dữ liệu đánh giá                            | 20.544 (14.237 Coursera + 6.307 Udemy) |
| Người học bổ sung (review Coursera, ≥ 3 khóa, hồ sơ trống)     |                                57.968 |
| **Tổng người học**                                            |                             **78.512** |
| Lượt học của tập dữ liệu đánh giá (train / val / test)         |                                97.719 |
| Lượt học bổ sung (dữ liệu CF `data_cf_4114`)                  |                               261.921 |
| **Tổng lượt học** (gồm 3 lượt tạo trên web)                   |                            **359.643** |
| Số khóa đã có lượt học                                        |                          4.095 / 4.114 |
| Chuỗi khóa học (specialization)                               |                 280 chuỗi, 1.184 khóa |

Mỗi khóa học có đầy đủ thông tin như trên nền tảng gốc:

- tên, đơn vị giảng dạy, lĩnh vực và lĩnh vực con;
- cấp độ (Beginner / Intermediate / Advanced / Mixed), đánh giá, thời lượng;
- **kỹ năng đạt được**, **mục tiêu học tập**, **yêu cầu đầu vào**;
- mô tả, đề cương (module, bài học) và vị trí trong chuỗi khóa học.

### 1.3. Ý tưởng gợi ý

Mô hình lai kết hợp ba nguồn tín hiệu bằng **công thức λ**:

1. **Chuỗi học (Markov bậc 1):** khóa nào thường được học ngay sau những khóa người học đã học. Tín hiệu này đếm từ lượt học của mọi người học.
2. **Ngữ nghĩa (BGE-M3):** so khớp theo nghĩa giữa nội dung khóa ứng viên với khóa đã học và với hồ sơ người học.
3. **Từ vựng (BM25):** so khớp theo từ khóa trên cùng các cặp nội dung đó.

```
điểm(u, i) = λ_u · z_Markov + (1 − λ_u) · [ β · z_BGE-M3 + (1 − β) · z_BM25 ],   λ_u = λmax · n_u / (n_u + μ)
```

Ý nghĩa của các đại lượng:

- `n_u` đo lượng bằng chứng chuỗi đứng sau lịch sử của người học, tức số lượt học tiếp từ các khóa họ đã học, có trọng số theo thời gian.
- Khi `n_u` lớn, λ_u tăng dần nhưng không vượt λmax, nên nội dung và hồ sơ luôn giữ ít nhất 1 − λmax của điểm. Với người mới hoặc lịch sử ít người đi tiếp, λ_u tiến về 0 và điểm dựa vào nội dung.
- μ = 50, β = 0,5 và λmax = 0,4 được chọn trên tập validation. Trần λmax được thêm ngày 20/12/2026: với dạng gốc không trần, λ trung vị là 0,91 nên Markov gần như quyết định toàn bộ xếp hạng. Có trần, λ trung vị là 0,36 và nDCG@10 trên test tăng từ 0,5507 lên 0,5548 (KTC 95% của chênh lệch: [+0,0026; +0,0056]).

Sau khi tính điểm, hệ thống **loại** các khóa người học chưa đủ điều kiện: chưa học khóa trước trong chuỗi, hoặc thiếu kỹ năng đầu vào. Các khóa còn lại **giữ nguyên thứ tự điểm**, nên khóa #1 luôn là khóa có điểm cao nhất. Mọi gợi ý đều có **bằng chứng giải thích** lấy trực tiếp từ phép tính xếp hạng.

Ngoài mô hình lai (chế độ mặc định), ứng dụng còn cho xem riêng từng thành phần của công thức: Markov, Lexical (BM25) và Semantic (BGE-M3).

### 1.4. Các chức năng chính

**Bảng 1.2. Các trang của website**

| Trang             | Chức năng                                                                                                       |
| ----------------- | --------------------------------------------------------------------------------------------------------------- |
| Trang chủ         | Giới thiệu hệ thống, duyệt theo lĩnh vực, đăng ký / đăng nhập / dùng tài khoản demo                             |
| Courses           | Tìm kiếm, lọc (lĩnh vực, lĩnh vực con, cấp độ, chuỗi, kỹ năng), sắp xếp 4.114 khóa học                          |
| Chi tiết khóa học | Thông tin đầy đủ, đề cương, yêu cầu đầu vào, chuỗi khóa học; đánh dấu _Completed_                               |
| User Profile      | Khai báo ngành (CIP 2020), mục tiêu nghề (O\*NET-SOC), sở thích; xem Knowledge & Skills tích lũy                |
| Learning History  | Danh sách khóa đã học                                                                                           |
| Recommendations   | Gợi ý Top-5 / 10 / 20 theo 4 chế độ (Hybrid, Markov, Lexical, Semantic), tab Compare, giải thích từng gợi ý     |
| Admin             | Quản trị người dùng, khóa học, tình trạng mô hình                                                               |

![Trang chủ](images/01_home.png)

_Hình 1.1. Trang chủ (Home)_

![Trang Courses](images/02_courses.png)

_Hình 1.2. Trang Courses: duyệt 4.114 khóa học với bộ lọc và sắp xếp_

![Trang chi tiết khóa học](images/03_course_detail.png)

_Hình 1.3. Trang chi tiết khóa học_

---

## 2. Thông tin người dùng và lịch sử học

### 2.1. User Profile

Hồ sơ người học (Hình 2.1) gồm hai nhóm thông tin.

**a) Thông tin do người học khai báo**

**Bảng 2.1. Các trường hồ sơ**

| Trường                          | Cách nhập                                    | Chuẩn hóa                                                                       |
| ------------------------------- | -------------------------------------------- | ------------------------------------------------------------------------------- |
| Full Name, Email                | Nhập tự do / theo tài khoản                  | –                                                                               |
| **Field of Study** (ngành học)  | Gõ tên ngành hoặc duyệt 50 nhóm CIP          | Mã **CIP 2020** của NCES (2.143 mã 6 chữ số chọn được; Bảng 2.2–2.4)            |
| **Career Goal** (mục tiêu nghề) | Gõ chức danh hoặc duyệt 23 nhóm nghề SOC     | Mã nghề **O\*NET-SOC 2019** (1.016 nghề, tra qua 58.575 chức danh; Bảng 2.5–2.6) |
| **Interests** (sở thích)        | Nhập dạng thẻ (tag)                          | Gợi ý theo lĩnh vực của catalog                                                 |

Ngành và nghề được chuẩn hóa theo danh mục quốc tế vì hai lý do:

- Cùng một ngành / nghề có nhiều cách gọi. Chuẩn hóa giúp các cách gọi đó có chung một biểu diễn. Ví dụ "Computer Science" ứng với mã CIP `11.0701`.
- Mỗi mã có **văn bản mô tả** giàu từ khóa hơn nhiều so với tên chỉ có 2–3 từ: định nghĩa ngành của CIP, mô tả công việc của O\*NET. Ví dụ "Software Developers" (`15-1252.00`) có mô tả _"Research, design, and develop computer and network software…"_. Chính đoạn mô tả này được đưa vào mô hình.

**Danh mục ngành học (Field of Study): CIP 2020**

CIP (_Classification of Instructional Programs_) là danh mục chương trình đào tạo do Trung tâm Thống kê Giáo dục Quốc gia Hoa Kỳ (NCES) ban hành. Ứng dụng dùng phiên bản **CIP 2020**. Mỗi ngành có mã dạng `NN.NNNN`, đọc theo 3 cấp từ rộng đến hẹp (Bảng 2.2).

**Bảng 2.2. Cấu trúc mã CIP 2020**

| Cấp                    | Dạng mã           | Ví dụ                                                        | Số lượng | Chọn được trên web |
| ---------------------- | ----------------- | ------------------------------------------------------------ | -------: | -----------------: |
| Nhóm (_family_)        | `NN` (2 chữ số)   | `11` Computer and Information Sciences and Support Services  |       50 |                 48 |
| Series                 | `NN.NN` (4 chữ số) | `11.07` Computer Science                                     |      473 |                462 |
| Ngành (_program_)      | `NN.NNNN` (6 chữ số) | `11.0701` Computer Science                                |    2.325 |          **2.143** |

- Người học chỉ chọn ở cấp **ngành 6 chữ số**. Nhóm và series dùng để duyệt danh mục (chọn 1 trong 50 nhóm, rồi chọn ngành trong nhóm, xếp theo series) và để hiển thị thứ bậc _nhóm › series_ trên hồ sơ.
- Mỗi mã 6 chữ số có tên, **định nghĩa** (_CIPDefinition_), ví dụ và tham chiếu chéo. Định nghĩa là văn bản đưa vào mô hình (chunk `field`). Ví dụ định nghĩa của `11.0701` _Computer Science_: _"A program that focuses on computer theory, computing problems and solutions, and the design of computer systems and user interfaces from a scientific perspective…"_. Cả 2.143 mã chọn được đều có định nghĩa.
- 182 mã không chọn được là các mã đã chuyển, đã bỏ hoặc để dành (Bảng 2.3). Chúng vẫn nằm trong bảng `cip_programs` để tra cứu nhưng không xuất hiện khi tìm kiếm. Hai nhóm `21` và `55` chỉ gồm mã để dành nên không chọn được, còn lại 48 nhóm.

**Bảng 2.3. Trạng thái mã CIP 2020 so với CIP 2010 (cột _Action_ của NCES)**

| Trạng thái              | Ý nghĩa                                              | Số mã | Chọn được |
| ----------------------- | ---------------------------------------------------- | ----: | --------: |
| No substantive changes  | Giữ nguyên từ CIP 2010                               | 1.568 |     1.568 |
| New                     | Mã mới của CIP 2020 (gồm 30 mã _Reserved_ để dành)    |   460 |       430 |
| Moved from              | Mã nhận ngành được chuyển đến từ mã khác             |   145 |       145 |
| Moved to                | Mã cũ, ngành đã chuyển sang mã khác                  |   145 |         0 |
| Deleted                 | Mã đã bỏ                                             |     7 |         0 |
| **Tổng**                |                                                      | **2.325** | **2.143** |

**Bảng 2.4. Số series và số ngành CIP 2020 theo 50 nhóm**

| Nhóm | Tên nhóm (CIP 2020) | Series | Mã 6 chữ số | Chọn được |
| :--: | ------------------- | -----: | ----------: | --------: |
| `01` | Agricultural/Animal/Plant/Veterinary Science and Related Fields | 19 | 95 | 76 |
| `03` | Natural Resources and Conservation | 6 | 24 | 24 |
| `04` | Architecture and Related Services | 9 | 20 | 20 |
| `05` | Area, Ethnic, Cultural, Gender, and Group Studies | 3 | 50 | 50 |
| `09` | Communication, Journalism, and Related Programs | 6 | 27 | 27 |
| `10` | Communications Technologies/Technicians and Support Services | 4 | 16 | 16 |
| `11` | Computer and Information Sciences and Support Services | 11 | 35 | 35 |
| `12` | Culinary, Entertainment, and Personal Services | 5 | 34 | 33 |
| `13` | Education | 15 | 109 | 109 |
| `14` | Engineering | 41 | 60 | 60 |
| `15` | Engineering/Engineering-Related Technologies/Technicians | 19 | 79 | 77 |
| `16` | Foreign Languages, Literatures, and Linguistics | 19 | 87 | 85 |
| `19` | Family and Consumer Sciences/Human Sciences | 10 | 37 | 36 |
| `21` | Reserved | 1 | 1 | 0 |
| `22` | Legal Professions and Studies | 5 | 36 | 36 |
| `23` | English Language and Literature/Letters | 4 | 13 | 13 |
| `24` | Liberal Arts and Sciences, General Studies and Humanities | 1 | 4 | 4 |
| `25` | Library Science | 3 | 6 | 6 |
| `26` | Biological and Biomedical Sciences | 15 | 92 | 92 |
| `27` | Mathematics and Statistics | 5 | 18 | 18 |
| `28` | Military Science, Leadership and Operational Art | 8 | 25 | 24 |
| `29` | Military Technologies and Applied Sciences | 6 | 29 | 28 |
| `30` | Multi/Interdisciplinary Studies | 51 | 66 | 66 |
| `31` | Parks, Recreation, Leisure, Fitness, and Kinesiology | 5 | 12 | 12 |
| `32` | Basic Skills and Developmental/Remedial Education | 2 | 16 | 16 |
| `33` | Citizenship Activities | 1 | 7 | 7 |
| `34` | Health-Related Knowledge and Skills | 1 | 5 | 5 |
| `35` | Interpersonal and Social Skills | 1 | 5 | 5 |
| `36` | Leisure and Recreational Activities | 2 | 30 | 29 |
| `37` | Personal Awareness and Self-Improvement | 1 | 7 | 7 |
| `38` | Philosophy and Religious Studies | 4 | 17 | 16 |
| `39` | Theology and Religious Vocations | 8 | 25 | 25 |
| `40` | Physical Sciences | 9 | 45 | 45 |
| `41` | Science Technologies/Technicians | 5 | 9 | 9 |
| `42` | Psychology | 4 | 31 | 31 |
| `43` | Homeland Security, Law Enforcement, Firefighting and Related Protective Services | 5 | 44 | 39 |
| `44` | Public Administration and Social Service Professions | 6 | 17 | 16 |
| `45` | Social Sciences | 15 | 41 | 40 |
| `46` | Construction Trades | 7 | 26 | 26 |
| `47` | Mechanic and Repair Technologies/Technicians | 8 | 44 | 44 |
| `48` | Precision Production | 6 | 20 | 20 |
| `49` | Transportation and Materials Moving | 4 | 20 | 20 |
| `50` | Visual and Performing Arts | 11 | 69 | 69 |
| `51` | Health Professions and Related Programs | 35 | 281 | 272 |
| `52` | Business, Management, Marketing, and Related Support Services | 22 | 108 | 106 |
| `53` | High School/Secondary Diplomas and Certificates | 2 | 10 | 10 |
| `54` | History | 1 | 9 | 9 |
| `55` | Reserved | 4 | 12 | 0 |
| `60` | Health Professions Residency/Fellowship Programs | 9 | 261 | 254 |
| `61` | Medical Residency/Fellowship Programs | 29 | 191 | 76 |
| | **Tổng** | **473** | **2.325** | **2.143** |

Nhóm có nhiều ngành chọn được nhất là `51` Health Professions (272), `60` Health Professions Residency (254), `13` Education (109) và `52` Business (106). Ngành gần với danh mục khóa học thường nằm ở `11` Computer and Information Sciences (35 ngành), `27` Mathematics and Statistics (18) và `30` Multi/Interdisciplinary Studies (66 ngành, có `30.7001` Data Science, General). Trong bộ dữ liệu, 2.294 hồ sơ có mã ngành, thuộc 39 mã CIP khác nhau.

**Danh mục mục tiêu nghề (Career Goal): O\*NET-SOC 2019**

O\*NET (_Occupational Information Network_) là cơ sở dữ liệu nghề nghiệp của Bộ Lao động Hoa Kỳ. Ứng dụng dùng **O\*NET 31.0** với hệ mã **O\*NET-SOC 2019**. Hệ mã này xây trên **SOC 2018** (_Standard Occupational Classification_ của Cục Thống kê Lao động Hoa Kỳ – BLS). Mã nghề có dạng `NN-NNNN.NN`, gồm 4 cấp của SOC 2018 và một cấp riêng của O\*NET (Bảng 2.5).

**Bảng 2.5. Cấu trúc mã SOC 2018 và O\*NET-SOC 2019**

| Cấp                                   | Dạng mã       | Ví dụ                                                              | Số lượng  | Trong ứng dụng                                  |
| ------------------------------------- | ------------- | ------------------------------------------------------------------ | --------: | ----------------------------------------------- |
| Nhóm lớn SOC (_major group_)          | `NN-0000`     | `15-0000` Computer and Mathematical Occupations                    |        23 | Bảng `soc_major_groups`; dùng để duyệt danh mục |
| Nhóm nhỏ SOC (_minor group_)          | `NN-NN00`     | `15-1200` Computer Occupations                                     |        98 | Không lưu                                       |
| Nhóm nghề SOC (_broad occupation_)    | `NN-NNN0`     | `15-1250` Software and Web Developers, Programmers, and Testers     |       459 | Không lưu                                       |
| Nghề chi tiết SOC (_detailed occupation_) | `NN-NNNN` | `15-1252` Software Developers                                      |       867 | Cột `soc_detailed`                              |
| Nghề O\*NET (_O\*NET-SOC occupation_) | `NN-NNNN.NN`  | `15-1252.00` Software Developers                                   | **1.016** | Bảng `onet_occupations`: **giá trị người học chọn** |

- **1.016 nghề O\*NET = 867 nghề gốc + 149 nghề con.** Nghề gốc có đuôi `.00` và trùng một nghề chi tiết SOC. O\*NET tách thêm 76 nghề chi tiết thành 149 nghề con (đuôi `.01`, `.02`…). Ví dụ nghề gốc `15-2051.00` _Data Scientists_ có hai nghề con `15-2051.01` _Business Intelligence Analysts_ và `15-2051.02` _Clinical Data Managers_.
- Người học chọn **đúng một nghề** ở cấp `NN-NNNN.NN`. Nhóm lớn chỉ dùng để thu hẹp danh sách khi duyệt (chọn 1 trong 23 nhóm, rồi chọn nghề trong nhóm); hệ thống tự suy nhóm lớn từ 2 chữ số đầu của mã nghề. Nhóm nhỏ và nhóm nghề không suy được chắc chắn bằng cách cắt mã nên không lưu.
- Mỗi nghề có tên và **mô tả công việc** (1.016 / 1.016 nghề có mô tả). Mô tả là văn bản đưa vào mô hình (chunk `career`).
- Để tra mã từ chữ người học gõ, bảng `onet_alt_titles` có **58.575 chức danh** (sau khi bỏ trùng), gộp từ 54.269 tên gọi khác (_Job Titles_), tên ngắn (_Short Title_) và 8.189 chức danh thực tế (_Sample of Reported Titles_). Cả 1.016 nghề đều có chức danh tra cứu.
- O\*NET 31.0 còn 18.838 nhiệm vụ (_Task Statements_) và 31.821 phần mềm, công cụ (_Software Skills_); ứng dụng không dùng hai phần này.

**Bảng 2.6. Số nghề O\*NET-SOC theo 23 nhóm nghề lớn SOC 2018**

| Nhóm lớn | Tên nhóm (SOC 2018) | Nghề gốc (`.00`) | Nghề con (`.01`, `.02`…) | Tổng nghề |
| :------: | ------------------- | ---------------: | -----------------------: | --------: |
| `11-0000` | Management Occupations | 38 | 21 | 59 |
| `13-0000` | Business and Financial Operations Occupations | 35 | 15 | 50 |
| `15-0000` | Computer and Mathematical Occupations | 21 | 17 | 38 |
| `17-0000` | Architecture and Engineering Occupations | 36 | 23 | 59 |
| `19-0000` | Life, Physical, and Social Science Occupations | 48 | 18 | 66 |
| `21-0000` | Community and Social Service Occupations | 18 | 0 | 18 |
| `23-0000` | Legal Occupations | 8 | 0 | 8 |
| `25-0000` | Educational Instruction and Library Occupations | 67 | 1 | 68 |
| `27-0000` | Arts, Design, Entertainment, Sports, and Media Occupations | 41 | 4 | 45 |
| `29-0000` | Healthcare Practitioners and Technical Occupations | 72 | 24 | 96 |
| `31-0000` | Healthcare Support Occupations | 18 | 2 | 20 |
| `33-0000` | Protective Service Occupations | 24 | 4 | 28 |
| `35-0000` | Food Preparation and Serving Related Occupations | 17 | 1 | 18 |
| `37-0000` | Building and Grounds Cleaning and Maintenance Occupations | 10 | 0 | 10 |
| `39-0000` | Personal Care and Service Occupations | 33 | 1 | 34 |
| `41-0000` | Sales and Related Occupations | 22 | 1 | 23 |
| `43-0000` | Office and Administrative Support Occupations | 54 | 1 | 55 |
| `45-0000` | Farming, Fishing, and Forestry Occupations | 14 | 0 | 14 |
| `47-0000` | Construction and Extraction Occupations | 61 | 4 | 65 |
| `49-0000` | Installation, Maintenance, and Repair Occupations | 51 | 1 | 52 |
| `51-0000` | Production Occupations | 107 | 7 | 114 |
| `53-0000` | Transportation and Material Moving Occupations | 53 | 4 | 57 |
| `55-0000` | Military Specific Occupations | 19 | 0 | 19 |
| | **Tổng** | **867** | **149** | **1.016** |

Nhóm có nhiều nghề nhất là `51-0000` Production (114), `29-0000` Healthcare Practitioners (96) và `25-0000` Educational Instruction and Library (68). Nhóm `15-0000` Computer and Mathematical Occupations có 38 nghề (21 nghề gốc, 17 nghề con). Trong bộ dữ liệu, 2.213 hồ sơ có mã nghề, thuộc 41 nghề O\*NET khác nhau.

**b) Thông tin hệ thống tự tổng hợp: Knowledge & Skills**

- Đây là hợp các **kỹ năng đạt được** của mọi khóa người học đã học.
- Hệ thống không lưu thông tin này thành bảng riêng mà tính lại mỗi khi đọc, nên kết quả luôn khớp với lịch sử học.
- Giao diện hiển thị số kỹ năng, số khóa đã học và nhóm **kỹ năng chính** (Core skills), là những kỹ năng xuất hiện ở nhiều khóa đã học nhất. Các kỹ năng còn lại được thu gọn.
- Tập kỹ năng này dùng để kiểm tra **yêu cầu đầu vào** của khóa được gợi ý (mục 3.2, bước 5).

Hình 2.1 là hồ sơ của một người học trong bộ dữ liệu:

- ngành _Computer Science_ (CIP `11.0701`);
- mục tiêu nghề _Software Developers_ (O\*NET-SOC `15-1252.00`);
- ba sở thích;
- 12 khóa đã học, tích lũy 142 kỹ năng.

Cột bên phải là checklist mức hoàn thiện hồ sơ và khối Knowledge & Skills.

![Trang User Profile](images/04_user_profile.png)

_Hình 2.1. Trang User Profile: thông tin hồ sơ (ngành CIP 2020, mục tiêu nghề O\*NET-SOC, sở thích), checklist và Knowledge & Skills_

### 2.2. Lịch sử học

Lịch sử học là **đầu vào quan trọng nhất** của bộ máy gợi ý. Trang Learning History (Hình 2.2) liệt kê các khóa của người học trong một bảng gồm:

- **Course**: tên khóa (liên kết tới trang chi tiết), cấp độ, đơn vị cung cấp; khóa đã chuyển sang _Not Learned_ hiện mờ kèm nhãn trạng thái;
- **Rating**: đánh giá của người học (1–5 sao);
- **Date**: ngày học;
- menu thao tác: _Mark completed_, _Mark as Not Learned_, và _Remove_ (chỉ có với khóa người học tự thêm trên web).

Người học bổ sung lịch sử bằng nút _Completed_ ở trang chi tiết khóa học, hoặc đổi trạng thái ngay trong trang Learning History. Lịch sử gốc của bộ dữ liệu không xóa được; muốn bỏ một khóa khỏi lịch sử gợi ý thì đánh dấu _Not Learned_. Nguồn của bản ghi (dữ liệu gốc hay tạo trên web) vẫn được lưu trong cơ sở dữ liệu để kiểm soát thao tác xóa (mục 2.3), nhưng không hiển thị trên giao diện.

![Trang Learning History](images/05_learning_history.png)

_Hình 2.2. Trang Learning History: danh sách khóa đã học_

### 2.3. Lưu trữ hồ sơ, lịch sử học và embedding trong cơ sở dữ liệu

Dữ liệu được lưu trong **PostgreSQL 17** với tiện ích **pgvector**. Hệ thống lưu vector trực tiếp cạnh dữ liệu quan hệ, không cần một cơ sở dữ liệu vector riêng.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "fontSize": "13px", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "lineColor": "#64748B", "textColor": "#0F172A", "tertiaryColor": "#FFFFFF", "relationLabelBackground": "#FFFFFF", "relationLabelColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "attributeBackgroundColorOdd": "#FFFFFF", "attributeBackgroundColorEven": "#F1F5F9"}, "themeCSS": "& { background-color: #FFFFFF !important; border: 1px solid #CBD5E1; border-radius: 6px; } .labelBkg { background-color: #FFFFFF !important; } .relationshipLabelBox { opacity: 1 !important; }"}}%%
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  users ||--o{ interactions : "lịch sử học"
  courses ||--o{ interactions : ""
  users ||--o{ learner_profile_chunks : "chunk hồ sơ + vector BGE-M3"
  courses ||--o{ course_chunks : "6 chunk + vector BGE-M3 + BM25"
  courses ||--o{ course_tags : "kỹ năng, lĩnh vực"
  rec_model_versions ||..o{ course_chunks : "từ điển BM25 (vocab)"
  learner_profile_chunks {
    int user_id PK, FK
    varchar chunk_key PK "field, career, interests"
    text content
    varchar content_sha1
    vector(1024) embedding "BGE-M3"
  }
  course_chunks {
    int id PK
    int course_id FK
    varchar chunk_key "title ... syllabus"
    text content
    vector(1024) embedding "BGE-M3"
    sparsevec bm25 "trọng số BM25"
  }
```

_Hình 2.3. Sơ đồ quan hệ các bảng lưu hồ sơ, lịch sử học và embedding_

**a) Hồ sơ người học: chia chunk rồi mới nhúng.** Hồ sơ không được ghép thành một câu dài để mã hóa thành một vector. Mỗi trường được tách thành một **chunk** riêng:

**Bảng 2.7. Các chunk hồ sơ**

| `chunk_key` | Nội dung đưa vào mô hình                                         |
| ----------- | ---------------------------------------------------------------- |
| `field`     | **Định nghĩa CIP 2020** của mã ngành đã chọn                     |
| `career`    | **Mô tả nghề O\*NET** của mã nghề đã chọn (không phải tên nghề)  |
| `interests` | Danh sách sở thích                                               |

- Bảng `learner_profile_chunks` lưu văn bản của chunk kèm mã băm `content_sha1`, và cột `embedding` là vector **BGE-M3 1.024 chiều** (`vector(1024)`) của chính văn bản đó. Vector đã chuẩn hóa L2, nên cosine bằng tích vô hướng.
- Mỗi khi người học lưu hồ sơ, hệ thống dựng lại các chunk. **Chỉ chunk có nội dung thay đổi** (mã băm khác) mới được mã hóa lại; các chunk khác dùng lại vector cũ.
- Ngành / nghề không thuộc danh mục chuẩn thì không tạo chunk, để tránh đưa dữ liệu nhiễu vào mô hình.

**b) Lịch sử học: lưu dạng quan hệ.** Bảng `interactions` có các cột `user_id`, `course_id`, `status`, `rating`, `date`, `source`, với ràng buộc duy nhất theo cặp (người học, khóa học).

- Trạng thái `completed` được tính là **đã học** (ứng dụng chỉ có một trạng thái này).
- Trạng thái `not_learned` giữ lại bản ghi để truy vết nhưng không đưa vào gợi ý.

Lịch sử học **không cần một vector riêng**. Khi gợi ý, hệ thống dùng chính **các vector chunk của những khóa đã học** (mục c) để so với khóa ứng viên. Ma trận Markov cũng được đếm từ bảng này. Vì vậy, thêm một khóa vào lịch sử thì lần gợi ý tiếp theo phản ánh ngay, không phải mã hóa lại gì.

**c) Khóa học: 6 chunk, hai loại biểu diễn.** Mỗi khóa được tách thành 6 chunk, lưu trong bảng `course_chunks`: _tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, đề cương_. Chunk rỗng không được lưu; ví dụ chỉ 175 / 278 khóa có yêu cầu đầu vào. Mỗi chunk có hai biểu diễn, là hai cột của cùng dòng:

- **Vector dense** BGE-M3 1.024 chiều (cột `embedding`). Engine nạp toàn bộ vào bộ nhớ và tính cosine chính xác, nên không cần chỉ mục láng giềng gần (ANN).
- **Vector thưa** trọng số BM25 kiểu `sparsevec` (cột `bm25`, k1 = 0,9, b = 0,75), theo từ điển 17.041 thuật ngữ (unigram + bigram) của phiên bản mô hình.

**`rec_model_versions`** quản lý mô hình: mỗi lần huấn luyện tạo một phiên bản, lưu mô hình mã hóa (`BAAI/bge-m3`, 1.024 chiều), tham số (μ, β, λmax, BM25), từ điển BM25, 54 ô của hai mô hình XGBoost, đường dẫn và mã băm file mô hình, cùng kết quả đánh giá. Tại mỗi thời điểm chỉ một phiên bản phục vụ (hiện là `hybrid-lambda-20261225-141451`). Kiểu `vector(1024)` và một trigger bảo đảm mọi vector đúng số chiều. Toàn bộ cơ sở dữ liệu gồm 19 bảng ([DATABASE.md](../DATABASE.md)).

---

## 3. Luồng xử lý thuật toán gợi ý của ứng dụng

### 3.1. Tổng quan luồng

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG3[" "]
    direction TB
    A["Người học mở trang Recommendations"] --> B["Đọc dữ liệu người học<br/>lịch sử đã học + 3 chunk hồ sơ"]
    B --> C1["Markov bậc 1<br/>xác suất học tiếp sau các khóa đã học"]
    B --> C2["Từ vựng BM25<br/>54 ô so khớp → XGBoost"]
    B --> C3["Ngữ nghĩa BGE-M3<br/>54 ô so khớp → XGBoost"]
    C1 --> D["Chuẩn hóa z-score theo từng người<br/>công thức λ: λ·z_Markov + (1−λ)·[β·z_BGE-M3 + (1−β)·z_BM25]"]
    C2 --> D
    C3 --> D
    D --> E["Xếp hạng mọi khóa chưa học (≈ 4.100 khóa)"]
    E --> F["Loại khóa chưa đủ điều kiện<br/>chuỗi khóa · kỹ năng đầu vào · ẩn · trùng tên"]
    F --> G["Top-K giữ nguyên thứ tự điểm<br/>+ bằng chứng giải thích"]
  end
  style BG3 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

_Hình 3.1. Luồng xử lý một yêu cầu gợi ý (chế độ Hybrid)_

### 3.2. Các bước chi tiết

**Bước 1. Chuẩn bị dữ liệu người học.**

- Lấy các khóa đã học, sắp theo thời gian. Khóa gần nhất có trọng số w = 1, các khóa trước giảm dần theo 0,5^k.
- Lấy 3 chunk hồ sơ cùng vector BGE-M3 đã lưu sẵn.

**Bước 2. Markov bậc 1.**

- `M[j, i]` là số lần một người học khóa `j` rồi học tiếp khóa `i`, đếm trên bảng `interactions`.
- Xác suất chuyển là `P = M / tổng hàng`.
- Điểm của khóa ứng viên là `Σ_j w_j · P[j, i]`, lấy tổng trên các khóa `j` đã học.
- Đồng thời tính `n_u = Σ_j w_j · t_j`, trong đó `t_j` là tổng lượt chuyển đi từ khóa `j`. Đại lượng này dùng để tính λ_u.

**Bước 3. Từ vựng (BM25) và ngữ nghĩa (BGE-M3).** Hai họ mô hình dùng cùng một cách so khớp theo chunk:

- **36 ô lịch sử:** mỗi chunk của khóa đã học (6) so với mỗi chunk của khóa ứng viên (6). Điểm của mỗi ô được gộp trên toàn bộ lịch sử bằng tổng hoặc max có trọng số w.
- **18 ô hồ sơ:** mỗi chunk hồ sơ (ngành, nghề, sở thích) so với từng chunk của khóa ứng viên.
- 54 ô được ghép thành một điểm bằng **XGBoost LambdaMART** (`rank:ndcg`) đã học trên 5.000 người học của tập validation.

Ví dụ: chunk _kỹ năng đạt được_ của khóa đã học so với chunk _yêu cầu đầu vào_ của khóa ứng viên cho biết khóa ứng viên có "nối tiếp" được kiến thức đã học hay không.

**Bước 4. Kết hợp bằng công thức λ.**

- Điểm của từng thành phần được chuẩn hóa z-score theo từng người học, trên các khóa họ chưa học. Nhờ vậy ba thành phần có cùng thang đo.
- Các điểm z được ghép bằng công thức ở mục 1.3. Trọng số λ_u thay đổi theo từng người học.
- Hệ thống xếp hạng **toàn bộ** khóa chưa học, khoảng 4.100 khóa. Khi hai khóa bằng điểm, khóa có nhiều lượt học hơn đứng trước.
- Tài khoản chưa có lịch sử lẫn hồ sơ không có tín hiệu cá nhân. Khi đó mọi điểm bằng 0 và danh sách xếp theo số lượt học.

**Bước 5. Loại khóa chưa đủ điều kiện.** Hệ thống duyệt các khóa theo điểm giảm dần và chỉ **loại**, không đổi thứ tự:

**Bảng 3.1. Luật loại khóa**

| Luật               | Nội dung                                                                                   |
| ------------------ | ------------------------------------------------------------------------------------------ |
| Đã học / trùng tên | Loại khóa đã học và khóa trùng tên với khóa đã có trong danh sách                          |
| Khóa đang ẩn       | Loại khóa bị quản trị viên tạm ẩn                                                          |
| Chuỗi khóa học     | Khóa thứ n > 1 của chuỗi chỉ được gợi ý khi đã học khóa thứ n − 1                          |
| Kỹ năng đầu vào    | Knowledge & Skills phải phủ đủ yêu cầu đầu vào của khóa (áp dụng cả với khóa trong chuỗi)  |

K khóa đầu tiên còn lại là Top-K. Vì luật không đổi thứ tự, **khóa #1 luôn có điểm cao nhất trong các khóa đủ điều kiện**, khóa #2 cao thứ hai, và cứ thế tiếp tục.

**Bước 6. Giải thích.** Với mỗi khóa trong Top-K, engine sinh các câu bằng chứng từ chính phép tính (mục 3.4).

### 3.3. Trang Recommendations

Trang Recommendations (Hình 3.2) hiển thị danh sách gợi ý với thứ hạng #1, #2, … và cho phép chọn Top-5 / 10 / 20. Trang có 4 chế độ:

- **Hybrid** (mặc định, công thức λ);
- **Markov**;
- **Lexical** (BM25);
- **Semantic** (BGE-M3).

Ngoài ra có tab **Compare** để so các chế độ (mục 3.5). Nếu người học chưa có hồ sơ hoặc lịch sử, trang hiện thông báo nhắc cập nhật hồ sơ.

Hình 3.2 là Top-10 của mô hình lai cho người học ở Hình 2.1. Người học này đã học nhiều khóa có đông người đi tiếp, nên n_u ≈ 2.567 và λ_u = 0,392, sát trần λmax = 0,4. Trọng số của Markov là 0,392, của BGE-M3 và BM25 mỗi thành phần 0,304. Khóa #1 có z_Markov rất cao nên Markov quyết định; từ khóa #2 trở đi z của các thành phần gần nhau hơn và nội dung góp phần đáng kể vào thứ tự.

![Trang Recommendations](images/06_recommendations.png)

_Hình 3.2. Trang Recommendations: Top-10 gợi ý của mô hình lai_

### 3.4. Phần "Why this course"

Nút _Why this course_ mở danh sách **bằng chứng của hệ thống** (System evidence). Mỗi dòng là một câu do engine sinh ra từ chính phép tính xếp hạng, không dùng mô hình ngôn ngữ để viết lại.

**Bảng 3.2. Các loại câu giải thích**

| Dòng                 | Khi nào xuất hiện                    | Nội dung                                                                                                                                       |
| -------------------- | ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| **Xếp hạng**         | Luôn có, đứng đầu                    | Điểm của chế độ (vd. "Điểm Hybrid = 1.09") và vị trí so với khóa liền trên; phân rã trọng số × z xem ở tab Compare                              |
| Ngành học            | Đã khai báo ngành                    | Mức gần giữa định nghĩa ngành và nội dung khóa: % khóa chưa học bị vượt, hạng, cosine BGE-M3, từ khóa BM25 chung                               |
| Mục tiêu nghề        | Đã khai báo mục tiêu nghề            | Như trên, với mô tả nghề O\*NET                                                                                                                |
| Sở thích             | Đã khai báo sở thích                 | Như trên, kèm chủ đề của khóa trùng với sở thích                                                                                                |
| Khóa đã học          | Có lịch sử học                       | Khóa đã học gần nhất về nội dung (cosine, kỹ năng chung); nếu có, thêm câu Markov: số lượt học tiếp từ một khóa đã học sang khóa này           |
| Kỹ năng tiên quyết   | Luôn có                              | Khóa yêu cầu những kỹ năng nào, người học đã đáp ứng bao nhiêu                                                                                  |
| Chuỗi khóa học       | Khóa thuộc một chuỗi                 | Vị trí trong chuỗi, khóa trước đã học hay chưa                                                                                                  |
| Phổ biến             | Tài khoản trống (thay cho Xếp hạng)  | Số lượt học của khóa trên hệ thống                                                                                                              |

Hình 3.3 là giải thích cho khóa #1 _The Arduino Platform and C Programming_. Dòng **Xếp hạng** ghi gọn điểm và vị trí:

```
Điểm Hybrid = 24,30; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.
```

Phân rã điểm (xem ở bảng z của tab Compare) là 0,392 × 55,87 (z_Markov) + 0,304 × 2,28 (z_BGE-M3) + 0,304 × 5,55
(z_BM25) = 21,92 + 0,69 + 1,69 = 24,30. Markov đóng góp phần lớn vì 181/741 lượt học tiếp sau một khóa người học đã học
chọn khóa này. Các dòng tiếp theo là bằng chứng cụ thể:

- Kỹ năng đạt được của khóa gần ngành _Computer Science_ hơn 99% số khóa chưa học (hạng 22/4.102, cosine 0,73).
- Gần mục tiêu nghề _Software Developers_ hơn 98% và gần sở thích hơn 96% số khóa chưa học.
- Khóa có nội dung gần với _Introduction to the Internet of Things and Embedded Systems_ mà người học đã học (cosine 0,72).
- Sau _Introduction to the Internet of Things and Embedded Systems_, 181 / 741 lượt học tiếp (24%) chọn khóa này.
- Khóa yêu cầu 10 kỹ năng đầu vào, người học đã đáp ứng đủ 10/10.
- Khóa không yêu cầu kỹ năng tiên quyết.

![Giải thích gợi ý](images/07_recommendation_why.png)

_Hình 3.3. Phần "Why this course": đóng góp của từng mô hình và bằng chứng giải thích_

### 3.5. Chế độ Compare

Tab **Compare** (Hình 3.4) gồm hai phần, tính cho cùng một người học và cùng giá trị K.

**a) Các danh sách cạnh nhau.** Top-K của Hybrid, Markov, Lexical và Semantic được đặt cạnh nhau:

- Dưới mỗi khóa của cột Hybrid có thanh màu thể hiện tỉ lệ đóng góp dương của các thành phần: Markov (tím), từ vựng (xanh dương), ngữ nghĩa (cam).
- Ở các cột còn lại, khóa có dấu ✓ là khóa cũng nằm trong Top-K của Hybrid. Tiêu đề mỗi cột ghi số khóa trùng với Hybrid.

**b) Bảng "λ formula · z-score blend".** Bảng dùng **cùng phép tính** với danh sách Hybrid và dòng Xếp hạng của panel Why:

- liệt kê mọi khóa chưa học theo thứ tự điểm, từ vị trí 1 đến khóa cuối của Top-K;
- với mỗi khóa: z của Markov, BGE-M3, BM25 (trọng số ghi dưới tên cột) và điểm Hybrid;
- cột kết quả ghi đúng hạng **#r** trên danh sách, hoặc **lý do bị loại**.

Nhờ vậy người xem thấy vì sao danh sách cuối có thể khác thứ tự điểm thuần: một khóa điểm cao nhưng chưa đủ điều kiện bị loại, các khóa sau tiến lên một bậc.

Ví dụ trong Hình 3.4:

- Top-10 của Hybrid trùng **8/10** với Markov, 2/10 với Lexical và 0/10 với Semantic. Markov vẫn là thành phần ảnh hưởng nhất (λ_u = 0,392), nhưng có trần λmax nên nội dung làm thay đổi 2 khóa so với Markov thuần.
- Trong bảng, khóa ở vị trí điểm 2 (_Interfacing with the Arduino_, điểm 8,25) bị loại vì thiếu 10/16 kỹ năng đầu vào; vị trí 3 và 4 cũng bị loại vì thiếu kỹ năng. Vì vậy _Data Analysis with Python_ (vị trí 5) trở thành #2.
- Để lấp đủ Top-10, hệ thống duyệt đến vị trí 15 và loại 5 khóa: 4 khóa thiếu kỹ năng đầu vào, 1 khóa chưa học khóa trước trong chuỗi (_Python Data Structures_).

![Chế độ Compare](images/08_recommendations_compare.png)

_Hình 3.4. Chế độ Compare: Top-10 của Hybrid, Markov, Lexical và Semantic, kèm bảng công thức λ_
