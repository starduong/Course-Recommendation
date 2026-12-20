# TỔNG QUAN WEB HỆ THỐNG GỢI Ý KHÓA HỌC – CourseRec AI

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
|               | **PyTorch**                                      | Suy luận NCF (NeuMF) và fold-in cho người dùng mới                                                       |
|               | NumPy, SciPy, pandas                             | Xử lý ma trận, ma trận thưa (Markov, BM25), dữ liệu bảng                                                 |
| Cơ sở dữ liệu | **PostgreSQL 17** + **pgvector 0.8**             | Lưu dữ liệu quan hệ cùng vector dense (`vector(1024)`) và vector thưa BM25 (`sparsevec`)               |
| Nghiên cứu    | Jupyter Notebook, Google Colab, Kaggle           | Thực nghiệm, so sánh thuật toán; huấn luyện NCF trên GPU                                                 |
| Môi trường    | Visual Studio Code, Windows 11                   | Phát triển và chạy thử                                                                                   |

```mermaid
flowchart LR
  U([Người dùng]) --> FE["Frontend<br/>React + TypeScript"]
  FE -- "REST API + JWT" --> BE["Backend<br/>FastAPI"]
  BE --> ENG["Recommendation Engine<br/>Markov + BGE-M3 + BM25 (công thức λ)<br/>NCF (chế độ CF)"]
  BE --> DB[("PostgreSQL + pgvector")]
  ENG --> DB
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
| **Tổng lượt học** (gồm 2 lượt tạo trên web)                   |                            **359.642** |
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

Ngoài mô hình lai (chế độ mặc định), ứng dụng còn cho xem riêng từng thành phần (Markov, Lexical, Semantic) và **lọc cộng tác NCF** (NeuMF). NCF là một chế độ riêng, không nằm trong công thức λ.

### 1.4. Các chức năng chính

**Bảng 1.2. Các trang của website**

| Trang             | Chức năng                                                                                                       |
| ----------------- | --------------------------------------------------------------------------------------------------------------- |
| Trang chủ         | Giới thiệu hệ thống, duyệt theo lĩnh vực, đăng ký / đăng nhập / dùng tài khoản demo                             |
| Courses           | Tìm kiếm, lọc (lĩnh vực, lĩnh vực con, cấp độ, chuỗi, kỹ năng), sắp xếp 4.114 khóa học                          |
| Chi tiết khóa học | Thông tin đầy đủ, đề cương, yêu cầu đầu vào, chuỗi khóa học; đánh dấu _Completed_                               |
| User Profile      | Khai báo ngành (CIP 2020), mục tiêu nghề (O\*NET-SOC), sở thích; xem Knowledge & Skills tích lũy                |
| Learning History  | Danh sách khóa đã học                                                                                           |
| Recommendations   | Gợi ý Top-5 / 10 / 20 theo 5 chế độ (Hybrid, CF, Markov, Lexical, Semantic), tab Compare, giải thích từng gợi ý |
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
| **Field of Study** (ngành học)  | Gõ tên ngành, chọn từ danh sách gợi ý        | Mã **CIP 2020** của NCES (2.143 mã 6 chữ số chọn được)                          |
| **Career Goal** (mục tiêu nghề) | Gõ chức danh hoặc duyệt 23 nhóm nghề SOC     | Mã nghề **O\*NET-SOC** (1.016 nghề, tra được qua 58.575 chức danh thay thế)     |
| **Interests** (sở thích)        | Nhập dạng thẻ (tag)                          | Gợi ý theo lĩnh vực của catalog                                                 |

Ngành và nghề được chuẩn hóa theo danh mục quốc tế vì hai lý do:

- Cùng một ngành / nghề có nhiều cách gọi. Chuẩn hóa giúp các cách gọi đó có chung một biểu diễn. Ví dụ "Computer Science" ứng với mã CIP `11.0701`.
- Mỗi mã có **văn bản mô tả** giàu từ khóa hơn nhiều so với tên chỉ có 2–3 từ: định nghĩa ngành của CIP, mô tả công việc của O\*NET. Ví dụ "Software Developers" (`15-1252.00`) có mô tả _"Research, design, and develop computer and network software…"_. Chính đoạn mô tả này được đưa vào mô hình.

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

Lịch sử học là **đầu vào quan trọng nhất** của bộ máy gợi ý. Mỗi bản ghi lưu:

- khóa học và trạng thái;
- đánh giá của người học (1–5 sao);
- ngày học;
- nguồn (dữ liệu gốc hoặc tạo trên web).

Người học bổ sung lịch sử bằng nút _Completed_ ở trang chi tiết khóa học, hoặc đổi trạng thái ngay trong trang Learning History.

![Trang Learning History](images/05_learning_history.png)

_Hình 2.2. Trang Learning History: danh sách khóa đã học_

### 2.3. Lưu trữ hồ sơ, lịch sử học và embedding trong cơ sở dữ liệu

Dữ liệu được lưu trong **PostgreSQL 17** với tiện ích **pgvector**. Hệ thống lưu vector trực tiếp cạnh dữ liệu quan hệ, không cần một cơ sở dữ liệu vector riêng.

```mermaid
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  users ||--o{ interactions : "lịch sử học"
  courses ||--o{ interactions : ""
  users ||--o{ learner_profile_chunks : "3 chunk hồ sơ"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector BGE-M3 1.024-d"
  courses ||--o{ course_chunks : "6 chunk / khóa"
  course_chunks ||--o{ course_chunk_embeddings : "vector BGE-M3 1.024-d"
  course_chunks ||--o{ course_chunk_lexical : "sparsevec BM25"
  embedding_models ||--o{ course_chunk_embeddings : ""
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
  rec_model_versions ||--o{ course_chunk_lexical : "theo phiên bản"
```

_Hình 2.3. Sơ đồ quan hệ các bảng lưu hồ sơ, lịch sử học và embedding_

**a) Hồ sơ người học: chia chunk rồi mới nhúng.** Hồ sơ không được ghép thành một câu dài để mã hóa thành một vector. Mỗi trường được tách thành một **chunk** riêng:

**Bảng 2.2. Các chunk hồ sơ**

| `chunk_key` | Nội dung đưa vào mô hình                                         |
| ----------- | ---------------------------------------------------------------- |
| `field`     | **Định nghĩa CIP 2020** của mã ngành đã chọn                     |
| `career`    | **Mô tả nghề O\*NET** của mã nghề đã chọn (không phải tên nghề)  |
| `interests` | Danh sách sở thích                                               |

- Bảng `learner_profile_chunks` lưu văn bản của chunk kèm mã băm `content_sha1`.
- Bảng `learner_profile_chunk_embeddings` lưu vector **BGE-M3 1.024 chiều** cho từng chunk. Vector đã chuẩn hóa L2, nên cosine bằng tích vô hướng.
- Mỗi khi người học lưu hồ sơ, hệ thống dựng lại các chunk. **Chỉ chunk có nội dung thay đổi** (mã băm khác) mới được mã hóa lại; các chunk khác dùng lại vector cũ.
- Ngành / nghề không thuộc danh mục chuẩn thì không tạo chunk, để tránh đưa dữ liệu nhiễu vào mô hình.

**b) Lịch sử học: lưu dạng quan hệ.** Bảng `interactions` có các cột `user_id`, `course_id`, `status`, `rating`, `date`, `source`, với ràng buộc duy nhất theo cặp (người học, khóa học).

- Trạng thái `completed` được tính là **đã học** (ứng dụng chỉ có một trạng thái này).
- Trạng thái `not_learned` giữ lại bản ghi để truy vết nhưng không đưa vào gợi ý.

Lịch sử học **không cần một vector riêng**. Khi gợi ý, hệ thống dùng chính **các vector chunk của những khóa đã học** (mục c) để so với khóa ứng viên. Ma trận Markov cũng được đếm từ bảng này. Vì vậy, thêm một khóa vào lịch sử thì lần gợi ý tiếp theo phản ánh ngay, không phải mã hóa lại gì.

**c) Khóa học: 6 chunk, hai loại biểu diễn.** Mỗi khóa được tách thành 6 chunk, lưu trong bảng `course_chunks`: _tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, đề cương_. Chunk rỗng không được lưu; ví dụ chỉ 2.207 / 4.114 khóa có yêu cầu đầu vào. Mỗi chunk có hai biểu diễn:

- **Vector dense** BGE-M3 1.024 chiều (bảng `course_chunk_embeddings`). Engine nạp toàn bộ vào bộ nhớ và tính cosine chính xác, nên không cần chỉ mục láng giềng gần (ANN).
- **Vector thưa** trọng số BM25 kiểu `sparsevec` (bảng `course_chunk_lexical`, k1 = 0,9, b = 0,75), kèm từ điển 210.215 thuật ngữ (unigram + bigram).

Hai bảng quản lý mô hình:

- **`embedding_models`** quản lý mô hình mã hóa và số chiều. Trigger trong cơ sở dữ liệu kiểm tra mọi vector phải đúng số chiều của mô hình.
- **`rec_model_versions`**: mỗi lần huấn luyện tạo một phiên bản mô hình, lưu tham số (μ, β, λmax, BM25), đường dẫn và mã băm của mô hình XGBoost / NCF, cùng kết quả đánh giá. Tại mỗi thời điểm chỉ một phiên bản được kích hoạt để phục vụ (hiện là `hybrid-lambda-20261220-213451`).

---

## 3. Luồng xử lý thuật toán gợi ý của ứng dụng

### 3.1. Tổng quan luồng

```mermaid
flowchart TD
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

Trang Recommendations (Hình 3.2) hiển thị danh sách gợi ý với thứ hạng #1, #2, … và cho phép chọn Top-5 / 10 / 20. Trang có 5 chế độ:

- **Hybrid** (mặc định, công thức λ);
- **CF** (NCF);
- **Markov**;
- **Lexical** (BM25);
- **Semantic** (BGE-M3).

Ngoài ra có tab **Compare** để so các chế độ (mục 3.5). Nếu người học chưa có hồ sơ hoặc lịch sử, trang hiện thông báo nhắc cập nhật hồ sơ.

Hình 3.2 là Top-10 của mô hình lai cho người học ở Hình 2.1. Người học này đã học nhiều khóa có đông người đi tiếp, nên n_u ≈ 1.349 và λ_u = 0,964. Do đó Markov chiếm phần lớn điểm, và danh sách gồm những khóa thường được học tiếp sau các khóa lập trình, khoa học dữ liệu, IoT mà họ đã học.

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

Hình 3.3 là giải thích cho khóa #1 _Introduction to HTML5_. Dòng **Xếp hạng** ghi gọn điểm và vị trí:

```
Điểm Hybrid = 33,10; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.
```

Phân rã điểm (xem ở bảng z của tab Compare) là 0,964 × 34,30 (z_Markov) + 0,018 × 1,01 (z_BGE-M3) + 0,018 × 0,52
(z_BM25) = 33,10, nên hầu hết điểm đến từ Markov. Các dòng tiếp theo là bằng chứng cụ thể:

- Mô tả của khóa gần ngành _Computer Science_ hơn 68% số khóa chưa học.
- Khóa gần sở thích của người học hơn 87% số khóa chưa học.
- Khóa có nội dung gần với _Using Python to Access Web Data_ mà người học đã học (cosine 0,74).
- Sau _Introduction to the Internet of Things and Embedded Systems_, 20 / 246 lượt học tiếp (8,1%) chọn khóa này.
- Khóa không yêu cầu kỹ năng tiên quyết.

![Giải thích gợi ý](images/07_recommendation_why.png)

_Hình 3.3. Phần "Why this course": đóng góp của từng mô hình và bằng chứng giải thích_

### 3.5. Chế độ Compare

Tab **Compare** (Hình 3.4) gồm hai phần, tính cho cùng một người học và cùng giá trị K.

**a) Các danh sách cạnh nhau.** Top-K của Hybrid, CF, Markov, Lexical và Semantic được đặt cạnh nhau:

- Dưới mỗi khóa của cột Hybrid có thanh màu thể hiện tỉ lệ đóng góp dương của các thành phần: Markov (tím), từ vựng (xanh dương), ngữ nghĩa (cam).
- Ở các cột còn lại, khóa có dấu ✓ là khóa cũng nằm trong Top-K của Hybrid. Tiêu đề mỗi cột ghi số khóa trùng với Hybrid.

**b) Bảng "λ formula · z-score blend".** Bảng dùng **cùng phép tính** với danh sách Hybrid và dòng Xếp hạng của panel Why:

- liệt kê mọi khóa chưa học theo thứ tự điểm, từ vị trí 1 đến khóa cuối của Top-K;
- với mỗi khóa: z của Markov, BGE-M3, BM25 (trọng số ghi dưới tên cột) và điểm Hybrid;
- cột kết quả ghi đúng hạng **#r** trên danh sách, hoặc **lý do bị loại**.

Nhờ vậy người xem thấy vì sao danh sách cuối có thể khác thứ tự điểm thuần: một khóa điểm cao nhưng chưa đủ điều kiện bị loại, các khóa sau tiến lên một bậc.

Ví dụ trong Hình 3.4:

- Top-10 của Hybrid trùng **10/10** với Markov, 6/10 với CF, 2/10 với Lexical và 0/10 với Semantic. Điều này đúng với λ_u = 0,964: người học này có nhiều bằng chứng chuỗi nên Markov quyết định thứ hạng.
- Trong bảng, khóa ở vị trí điểm 2 (_Databases and SQL for Data Science with Python_, điểm 27,13) bị loại vì thiếu kỹ năng đầu vào. Vì vậy _The Arduino Platform and C Programming_ (vị trí 3) trở thành #2.
- Để lấp đủ Top-10, hệ thống duyệt đến vị trí 16 và loại 6 khóa: 3 khóa thiếu kỹ năng đầu vào, 3 khóa chưa học khóa trước trong chuỗi.

![Chế độ Compare](images/08_recommendations_compare.png)

_Hình 3.4. Chế độ Compare: Top-10 của Hybrid, CF, Markov, Lexical và Semantic, kèm bảng công thức λ_
