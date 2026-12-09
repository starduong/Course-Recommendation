# TỔNG QUAN WEB HỆ THỐNG GỢI Ý KHÓA HỌC – CourseRec AI

## 0. Công cụ xây dựng hệ thống

Hệ thống được xây dựng theo mô hình **client – server** gồm ba tầng: giao diện web (Frontend), máy chủ ứng dụng kèm bộ máy gợi ý (Backend + Recommendation Engine) và cơ sở dữ liệu có hỗ trợ vector.

**Bảng 0.1. Công cụ và thư viện sử dụng**

| Tầng          | Công cụ / thư viện                                | Vai trò trong hệ thống                                                                         |
| ------------- | ------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Frontend      | **React 18** + **TypeScript 5**                   | Xây dựng giao diện theo component, kiểm tra kiểu dữ liệu khi biên dịch                         |
|               | **Vite 5**                                        | Công cụ build và máy chủ phát triển                                                            |
|               | **Tailwind CSS 3**                                | Thiết kế giao diện theo hệ thống tiện ích (utility-first), đồng bộ màu sắc và khoảng cách      |
|               | React Router 6                                    | Điều hướng giữa các trang (SPA)                                                                |
|               | TanStack React Query 5, Axios                     | Gọi REST API, lưu đệm (cache) và tự làm mới dữ liệu                                            |
|               | Recharts, lucide-react                            | Biểu đồ và bộ biểu tượng                                                                       |
| Backend       | **Python** + **FastAPI**, Uvicorn                 | Xây dựng REST API (`/api/...`), tự sinh tài liệu OpenAPI                                       |
|               | SQLAlchemy 2, Pydantic 2                          | Ánh xạ đối tượng – quan hệ (ORM), kiểm tra dữ liệu vào/ra                                      |
|               | PyJWT, bcrypt                                     | Xác thực bằng JSON Web Token, băm mật khẩu                                                     |
| Mô hình AI    | **PyTorch**                                       | Huấn luyện và suy luận BPR-MF, NCF (NeuMF)                                                     |
|               | **sentence-transformers** (`intfloat/e5-base-v2`) | Mã hóa văn bản thành vector ngữ nghĩa 768 chiều                                                |
|               | scikit-learn                                      | Tách từ (CountVectorizer) cho BM25, hồi quy logistic để ghép điểm                              |
|               | NumPy, pandas, SciPy                              | Xử lý ma trận, dữ liệu bảng, ma trận thưa                                                      |
| Cơ sở dữ liệu | **PostgreSQL 17** + **pgvector 0.8**              | Lưu dữ liệu quan hệ cùng vector dense (`vector`), vector thưa BM25 (`sparsevec`), chỉ mục HNSW |
| Nghiên cứu    | Jupyter Notebook / Google Colab                   | Thực nghiệm, so sánh thuật toán trước khi đưa vào ứng dụng                                     |
| Môi trường    | Visual Studio Code, Windows 11                    | Phát triển và chạy thử                                                                         |

```mermaid
flowchart LR
  U([Người dùng]) --> FE["Frontend<br/>React + TypeScript"]
  FE -- "REST API + JWT" --> BE["Backend<br/>FastAPI"]
  BE --> ENG["Recommendation Engine<br/>CF + BM25 + e5"]
  BE --> DB[("PostgreSQL + pgvector")]
  ENG --> DB
```

_Hình 0.1. Kiến trúc tổng quát của hệ thống_

---

## 1. Ý tưởng hệ thống

### 1.1. Bài toán

Người học trên các nền tảng học trực tuyến như Coursera phải chọn trong hàng nghìn khóa học, nên khó biết **nên học gì tiếp theo** cho phù hợp với ngành học, mục tiêu nghề nghiệp và những gì đã học. Đề tài xây dựng một **website gợi ý khóa học cá nhân hóa** để giải quyết vấn đề này. Website đưa các thuật toán đã nghiên cứu và đánh giá trong phần thực nghiệm vào một hệ thống chạy thực tế.

### 1.2. Dữ liệu: tập dữ liệu đánh giá và catalog 4.114 khóa

Ứng dụng dùng đúng **tập dữ liệu đánh giá** của đồ án (Chương 4: Coursera trộn với Udemy) làm dữ liệu người học và lượt học, và mở rộng danh mục khóa học bằng các khóa Coursera phổ biến để người dùng có nhiều lựa chọn hơn.

| Thành phần                                                   |                      Số lượng |
| ------------------------------------------------------------ | ----------------------------: |
| Khóa học có lượt học (tập dữ liệu đánh giá)                  | 278 (178 Coursera + 100 Udemy) |
| Khóa học Coursera phổ biến bổ sung (chưa có lượt học)        |                         3.836 |
| **Tổng catalog phục vụ trên web**                            |                     **4.114** |
| Người học trong bộ dữ liệu                                   | 20.544 (14.237 Coursera + 6.307 Udemy) |
| Lượt học (lịch sử)                                           |                        97.719 |
| Chuỗi khóa học (specialization)                              |         280 chuỗi, 1.184 khóa |

Mỗi khóa học có đầy đủ thông tin như trên nền tảng gốc: tên, đơn vị giảng dạy, lĩnh vực và lĩnh vực con, cấp độ (Beginner / Intermediate / Advanced / Mixed), đánh giá, thời lượng, **kỹ năng đạt được**, **mục tiêu học tập**, **yêu cầu đầu vào**, mô tả, đề cương (module, bài học) và vị trí trong chuỗi khóa học.

### 1.3. Ý tưởng gợi ý

Hệ thống kết hợp ba nguồn tín hiệu theo hướng **lai (hybrid)**:

1. **Lọc cộng tác (Collaborative Filtering – CF):** học từ hành vi của cộng đồng ("những người học giống bạn đã học gì"), gồm ItemKNN, BPR-MF và NCF.
2. **Từ vựng (Lexical – BM25):** so khớp từ khóa giữa nội dung khóa học với khóa đã học và với hồ sơ người học.
3. **Ngữ nghĩa (Semantic – e5-base-v2):** so khớp theo nghĩa bằng vector nhúng (embedding), không phụ thuộc trùng từ.

Điểm của 5 thành phần được chuẩn hóa z-score rồi **cộng đều (CombSUM)**. Sau đó hệ thống áp các **luật sư phạm**: học đúng thứ tự chuỗi, đủ kỹ năng đầu vào, ưu tiên cấp độ phù hợp. Cuối cùng hệ thống **đa dạng hóa** danh sách gợi ý. Mọi gợi ý đều có **bằng chứng giải thích** lấy trực tiếp từ phép tính xếp hạng.

### 1.4. Các chức năng chính

| Trang             | Chức năng                                                                                      |
| ----------------- | ---------------------------------------------------------------------------------------------- |
| Trang chủ         | Giới thiệu hệ thống, duyệt theo lĩnh vực, đăng ký / đăng nhập / dùng tài khoản demo            |
| Courses           | Tìm kiếm, lọc (lĩnh vực, cấp độ, lĩnh vực con, chuỗi, kỹ năng), sắp xếp 4.114 khóa học         |
| Chi tiết khóa học | Thông tin đầy đủ, đề cương, yêu cầu đầu vào, chuỗi khóa học; đánh dấu đang học / đã hoàn thành |
| User Profile      | Khai báo ngành, mục tiêu nghề, sở thích; thêm khóa đã hoàn thành; xem kỹ năng tích lũy         |
| Learning History  | Danh sách khóa đã hoàn thành                                                                   |
| Recommendations   | Danh sách gợi ý Top-5/10/20, 4 chế độ mô hình, giải thích từng gợi ý                           |
| Pipeline Insights | Trình bày từng bước xử lý của thuật toán cho người dùng hiện tại                               |
| Admin             | Quản trị người dùng, khóa học, tình trạng mô hình                                              |

![Trang chủ](images/01_home.png)

_Hình 1.1. Trang chủ (Home)_

![Trang Courses](images/02_courses.png)

_Hình 1.2. Trang Courses: duyệt 4.114 khóa học với bộ lọc và sắp xếp_

![Trang chi tiết khóa học](images/03_course_detail.png)

_Hình 1.3. Trang chi tiết khóa học_

---

## 2. Thông tin người dùng và lịch sử khóa học đã hoàn thành

### 2.1. User Profile

Hồ sơ người học (Hình 2.1) gồm hai nhóm thông tin.

**a) Thông tin do người học khai báo:**

| Trường                          | Cách nhập                             | Chuẩn hóa                                                                 |
| ------------------------------- | ------------------------------------- | ------------------------------------------------------------------------- |
| Full Name, Email                | Nhập tự do / theo tài khoản           | –                                                                         |
| **Field of Study** (ngành học)  | Gõ tên ngành, chọn từ danh sách gợi ý | Mã **ISCED-F 2013** của UNESCO (109 ngành)                                |
| **Career Goal** (mục tiêu nghề) | Gõ chức danh, chọn từ danh sách gợi ý | Mã nghề **O\*NET-SOC 2019** (1.016 nghề, 58.575 chức danh thay thế) |
| **Interests** (sở thích)        | Nhập dạng thẻ (tag)                   | Gợi ý theo lĩnh vực của catalog                                           |

Ngành và nghề được chuẩn hóa theo danh mục quốc tế vì hai lý do. Thứ nhất, cùng một ngành / nghề có nhiều cách gọi; chuẩn hóa giúp các cách gọi đó có chung một biểu diễn. Thứ hai, với mục tiêu nghề, hệ thống lấy được **mô tả công việc O\*NET** (ví dụ "Software Developers" → _"Research, design, and develop computer and network software…"_). Đoạn mô tả này giàu từ khóa và kỹ năng hơn nhiều so với tên nghề chỉ có 2–3 từ.

**b) Thông tin hệ thống tự tổng hợp: Knowledge & Skills.** Đây là hợp các **kỹ năng đạt được** của mọi khóa người học đã học. Hệ thống không lưu thông tin này thành bảng riêng mà tính lại mỗi khi đọc, nên kết quả luôn khớp với lịch sử học. Giao diện hiển thị nhóm **kỹ năng chính** (Core skills), là những kỹ năng xuất hiện ở nhiều khóa đã học nhất. Các kỹ năng còn lại được thu gọn. Tập kỹ năng này cũng được dùng để kiểm tra **điều kiện đầu vào** của khóa được gợi ý (mục 3).

![Trang User Profile](images/04_user_profile.png)

_Hình 2.1. Trang User Profile: thông tin hồ sơ, thêm khóa đã hoàn thành, checklist và Knowledge & Skills_

### 2.2. Lịch sử khóa học đã hoàn thành

Lịch sử học là **đầu vào quan trọng nhất** của bộ máy gợi ý. Mỗi bản ghi lưu khóa học, trạng thái, đánh giá của người học (1–5 sao), ngày học và nguồn (dữ liệu gốc hoặc tạo trên web). Người học có ba cách bổ sung lịch sử:

- thêm khóa đã hoàn thành ở trang User Profile;
- bấm _Start learning_ / _Completed_ ở trang chi tiết khóa học;
- đánh dấu hoàn thành một khóa đang học.

![Trang Learning History](images/05_learning_history.png)

_Hình 2.2. Trang Learning History: danh sách khóa đã hoàn thành_

### 2.3. Lưu trữ User Profile, lịch sử học và embedding trong cơ sở dữ liệu

Dữ liệu được lưu trong **PostgreSQL 17** với tiện ích **pgvector**. Hệ thống lưu vector trực tiếp cạnh dữ liệu quan hệ, không cần một cơ sở dữ liệu vector riêng.

```mermaid
erDiagram
  users ||--o| learner_profiles : "1 hồ sơ"
  users ||--o{ interactions : "lịch sử học"
  courses ||--o{ interactions : ""
  users ||--o{ learner_profile_chunks : "3 chunk hồ sơ"
  learner_profile_chunks ||--o{ learner_profile_chunk_embeddings : "vector e5 768-d"
  courses ||--o{ course_chunks : "6 chunk / khóa"
  course_chunks ||--o{ course_chunk_embeddings : "vector e5 768-d"
  course_chunks ||--o{ course_chunk_lexical : "sparsevec BM25"
  embedding_models ||--o{ course_chunk_embeddings : ""
  embedding_models ||--o{ learner_profile_chunk_embeddings : ""
```

_Hình 2.3. Sơ đồ quan hệ các bảng lưu hồ sơ, lịch sử học và embedding_

**a) Hồ sơ người học: chia chunk rồi mới nhúng.** Hồ sơ không được ghép thành một câu dài để mã hóa thành một vector. Mỗi trường được tách thành một **chunk** riêng:

| `chunk_key` | Nội dung đưa vào mô hình                                        |
| ----------- | --------------------------------------------------------------- |
| `field`     | Tên ngành đã chuẩn hóa ISCED                                    |
| `career`    | **Mô tả nghề O\*NET** của mã nghề đã chọn (không phải tên nghề) |
| `interests` | Danh sách sở thích                                              |

- Bảng `learner_profile_chunks` lưu văn bản của chunk kèm mã băm `content_sha1`.
- Bảng `learner_profile_chunk_embeddings` lưu vector **e5-base-v2 768 chiều** (đã chuẩn hóa L2, nên cosine bằng tích vô hướng) cho từng chunk.
- Mỗi khi người học lưu hồ sơ, hệ thống dựng lại các chunk. **Chỉ chunk có nội dung thay đổi** (mã băm khác) mới được mã hóa lại; các chunk khác dùng lại vector cũ.
- Ngành / nghề chưa thuộc danh mục chuẩn thì không tạo chunk, tránh đưa dữ liệu nhiễu vào mô hình.

**b) Lịch sử học: lưu dạng quan hệ.** Bảng `interactions` có các cột (`user_id`, `course_id`, `status`, `rating`, `date`, `source`), ràng buộc duy nhất theo cặp (người học, khóa học).

- Trạng thái `completed` / `in_progress` được tính là **đã học**.
- Trạng thái `not_learned` giữ lại bản ghi để truy vết nhưng không đưa vào gợi ý.

Lịch sử học **không cần một vector riêng**. Khi gợi ý, hệ thống dùng chính **các vector chunk của những khóa đã học** (mục c) để so với khóa ứng viên. Vì vậy thêm một khóa vào lịch sử thì lần gợi ý tiếp theo phản ánh ngay, không phải mã hóa lại gì.

**c) Khóa học: 6 chunk, hai loại biểu diễn.** Mỗi khóa được tách thành 6 chunk: _tên, kỹ năng, mục tiêu học, yêu cầu đầu vào, mô tả, đề cương_ (bảng `course_chunks`). Mỗi chunk có hai biểu diễn:

- **Vector dense** e5-base-v2 768 chiều (bảng `course_chunk_embeddings`), có chỉ mục **HNSW** để truy vấn láng giềng gần;
- **Vector thưa** trọng số BM25 kiểu `sparsevec` (bảng `course_chunk_lexical`), kèm từ điển thuật ngữ (unigram + bigram).

Bảng `embedding_models` quản lý mô hình mã hóa và số chiều. Trigger trong cơ sở dữ liệu kiểm tra mọi vector phải đúng số chiều của mô hình. Mỗi lần huấn luyện tạo một phiên bản mô hình (`rec_model_versions`), lưu tham số, hệ số ghép điểm (`fusion_weights`) và kết quả đánh giá. Tại mỗi thời điểm chỉ có một phiên bản được kích hoạt để phục vụ.

---

## 3. Luồng xử lý thuật toán gợi ý của ứng dụng

### 3.1. Tổng quan luồng

```mermaid
flowchart TD
  A["Người học mở trang Recommendations"] --> B["Đọc dữ liệu người học<br/>lịch sử đã học + chunk hồ sơ (vector e5, BM25)"]
  B --> C1["CF<br/>ItemKNN · BPR-MF · NCF"]
  B --> C2["Từ vựng<br/>BM25: 36 cặp chunk + chunk hồ sơ"]
  B --> C3["Ngữ nghĩa<br/>e5-base-v2: 36 cặp chunk + chunk hồ sơ"]
  C1 --> D["Chuẩn hóa z-score từng thành phần<br/>CombSUM: cộng đều 5 thành phần"]
  C2 --> D
  C3 --> D
  D --> E["Xếp hạng mọi khóa chưa học (≈ 4.100 khóa)"]
  E --> F["Tái xếp hạng theo luật<br/>chuỗi khóa · kỹ năng đầu vào · cấp độ"]
  F --> G["Đa dạng hóa MMR"]
  G --> H["Top-K + bằng chứng giải thích"]
```

_Hình 3.1. Luồng xử lý một yêu cầu gợi ý_

### 3.2. Các bước chi tiết

**Bước 1. Chuẩn bị dữ liệu người học.**

- Lấy các khóa đã học, sắp theo thời gian. Khóa gần nhất có trọng số w = 1, các khóa trước giảm dần theo 0,5^k.
- Lấy 3 chunk hồ sơ cùng vector e5 và vector BM25 đã lưu sẵn.

**Bước 2. Lọc cộng tác (CF): 3 mô hình.**

- **ItemKNN:** độ tương đồng cosine giữa các khóa, tính từ ma trận người học × khóa học trên toàn bộ lượt học trong cơ sở dữ liệu.
- **BPR-MF:** phân rã ma trận, tối ưu theo xếp hạng cặp (Bayesian Personalized Ranking).
- **NCF (NeuMF):** mạng nơ-ron kết hợp phân rã ma trận tổng quát và MLP.
- Người dùng mới đăng ký trên web chưa có trong dữ liệu huấn luyện. Hệ thống dùng kỹ thuật **fold-in**: giữ nguyên mô hình đã huấn luyện, chỉ tối ưu vector của người dùng từ lịch sử học của họ.

**Bước 3. Từ vựng (BM25) và ngữ nghĩa (e5-base-v2).** Hai họ mô hình này dùng cùng một cách so khớp theo chunk:

- **36 ô lịch sử:** mỗi chunk của khóa đã học (6) so với mỗi chunk của khóa ứng viên (6). Điểm của mỗi ô được gộp trên toàn bộ lịch sử bằng tổng hoặc max có trọng số w.
- **Ô hồ sơ:** mỗi chunk hồ sơ (ngành, nghề, sở thích) so với từng chunk của khóa ứng viên.
- Mỗi ô được chuẩn hóa z-score, rồi ghép bằng **hệ số hồi quy logistic** đã học trên tập validation:
  `điểm(i) = Σₚ coefₚ · zₚ(i)`

Ví dụ: chunk _kỹ năng đạt được_ của khóa đã học so với chunk _yêu cầu đầu vào_ của khóa ứng viên cho biết khóa ứng viên có "nối tiếp" được kiến thức đã học hay không.

**Bước 4. Kết hợp lai CombSUM.** Điểm của 5 thành phần (ItemKNN, BPR-MF, NCF, từ vựng, ngữ nghĩa) được chuẩn hóa z-score theo từng người học trên các khóa chưa học, rồi **cộng với trọng số bằng nhau**. Hệ thống xếp hạng **toàn bộ** khóa chưa học, khoảng 4.100 khóa.

- BPR-MF và NCF được huấn luyện trên 278 khóa có lượt học của tập dữ liệu đánh giá. 3.836 khóa bổ sung chưa có lượt học nên không có điểm CF. Thành phần CF của các khóa này nhận z = 0 (trung lập, không bị phạt), và khóa vẫn được gợi ý nhờ tín hiệu từ vựng / ngữ nghĩa.

**Bước 5. Tái xếp hạng theo luật sư phạm.** Hệ thống duyệt các khóa theo điểm giảm dần và áp các luật sau:

| Luật               | Nội dung                                                                                                         | Xử lý khi vi phạm                                |
| ------------------ | ---------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| Đã học / trùng tên | Loại khóa đã học, khóa trùng tên                                                                                 | Loại                                             |
| Chuỗi khóa học     | Khóa thứ n > 1 của chuỗi chỉ được gợi ý khi đã học khóa thứ n − 1                                                | Thay bằng **bước kế tiếp** của chuỗi             |
| Kỹ năng đầu vào    | Knowledge & Skills phải phủ đủ yêu cầu đầu vào của khóa                                                          | Thay bằng **khóa bắc cầu** dạy kỹ năng còn thiếu |
| Cấp độ             | Trong 2×K khóa hợp lệ đầu tiên, khóa vượt trình độ hiện tại xếp sau (Beginner → Mixed → Intermediate → Advanced) | Xếp sau                                          |

**Bước 6. Đa dạng hóa MMR** (Maximal Marginal Relevance, λ = 0,5) trên 30 khóa hợp lệ đầu tiên. Bước này giảm các khóa gần trùng nội dung trong cùng một danh sách. Khi thử trên catalog mở rộng, số cặp khóa gần trùng giảm khoảng 17% mà nDCG@10 không đổi.

**Bước 7. Giải thích.** Với mỗi khóa trong Top-K, hệ thống trả về:

- **đóng góp** của từng họ mô hình (CF / từ vựng / ngữ nghĩa) và từng mô hình vào điểm;
- **bằng chứng** lấy từ chính phép tính. Ví dụ:
  - _"237 người học cả 'Using Python to Access Web Data' và khóa này (cosine 0,31)"_;
  - các từ khóa BM25 chung giữa hai chunk;
  - cosine ngữ nghĩa giữa chunk của khóa đã học và chunk của khóa ứng viên.

### 3.3. Trang Recommendations

Trang Recommendations (Hình 3.2) hiển thị danh sách gợi ý với thứ hạng #1, #2… và cho phép chọn Top-5 / 10 / 20. Có 4 chế độ mô hình: **Hybrid** (mặc định), **CF**, **Lexical**, **Semantic**, cùng chế độ **Compare 4** đặt bốn danh sách cạnh nhau. Nút _Why this course_ mở phần giải thích chi tiết (Hình 3.3).

![Trang Recommendations](images/06_recommendations.png)

_Hình 3.2. Trang Recommendations: Top-10 gợi ý của mô hình lai_

![Giải thích gợi ý](images/07_recommendation_why.png)

_Hình 3.3. Phần "Why this course": đóng góp của từng mô hình và bằng chứng của engine_

Chế độ **Compare 4** (Hình 3.4) đặt Top-K của 4 chế độ cạnh nhau cho cùng một người học, giúp thấy mô hình lai lấy gì từ từng thành phần:

- Dưới mỗi khóa của cột Hybrid có thanh màu thể hiện tỉ lệ đóng góp dương của 3 họ mô hình: CF (vàng), từ vựng (xanh dương), ngữ nghĩa (cam).
- Ở các cột CF, Lexical, Semantic, khóa có dấu ✓ là khóa cũng nằm trong Top-K của Hybrid. Tiêu đề mỗi cột ghi số khóa trùng với Hybrid.

Ví dụ trong Hình 3.4, Top-10 của Hybrid trùng 8/10 khóa với CF, nhưng chỉ 2/10 với Lexical và 2/10 với Semantic. Điều này cho thấy CF đóng góp nhiều nhất cho người học này. Từ vựng và ngữ nghĩa bổ sung những khóa có nội dung gần với lịch sử và hồ sơ, chẳng hạn *The Arduino Platform and C Programming* (thanh màu chỉ gồm từ vựng và ngữ nghĩa) hay *SQL for Data Science*.

![Chế độ Compare 4](images/08_recommendations_compare.png)

_Hình 3.4. Chế độ Compare 4: so sánh Top-10 của Hybrid, CF, Lexical và Semantic_

Hình 3.5 là gợi ý cho một người học Udemy của tập dữ liệu đánh giá (9 khóa đã học, mục tiêu nghề *Software Developers*). Danh sách gồm cả khóa Udemy (Spring, Python, React, Selenium) lẫn khóa Coursera cùng chủ đề Java: vì người học Udemy và Coursera cùng nằm trong dữ liệu huấn luyện, lọc cộng tác học được mối liên hệ giữa khóa của hai nền tảng.

![Gợi ý cho người học Udemy](images/09_recommendations_udemy.png)

_Hình 3.5. Top-10 gợi ý cho một người học Udemy_
