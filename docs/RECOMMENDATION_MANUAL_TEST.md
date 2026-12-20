# Manual Recommendation Test – gợi ý lại khóa học cuối cùng đã học

> **Cập nhật 07/12/2026.** Phần mô tả / số liệu về engine Baseline (*ensemble 'lai tat ca'*: BM25, BGE, User Profile,
> NCF, **Markov Order-1**, MostPop) và chức năng **Semantic Search** (trang `/search`) trong tài liệu này là **lịch sử**
> (Semantic Search đã gỡ khỏi ứng dụng). Ứng dụng hiện phục vụ
> **Công thức λ · Markov + BGE-M3 + BM25** (mục 3b, `BaoCao54_Final_can_bang.ipynb`), NCF là chế độ CF riêng (từ 13/12/2026, phiên bản `hybrid-lambda-20261213-125022`). Số liệu và mô tả engine bên dưới có thể thuộc phương pháp cũ.
> Xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) và [VECTOR_DB.md](VECTOR_DB.md).


**Mục tiêu.** Kiểm tra Recommendation System có đề xuất lại một khóa học mà người học thật đã học, khi khóa đó được chuyển từ **Learned** sang **Not Learned**.

- Trạng thái mới dùng đúng cơ chế lưu trữ hiện tại: cột `interactions.status`, giá trị `not_learned`.
- Hệ thống không sửa thuật toán và không tạo dữ liệu giả.

| Mục | Giá trị |
|---|---|
| Thời điểm thiết lập | 15/11/2026 23:45 |
| Database | Thiết lập trên `CourseRecDB` (SQL Server 2022), đã chuyển nguyên trạng (giữ ID và trạng thái) sang `courserec` (PostgreSQL 17 + pgvector) |
| Cấu hình gợi ý | Mặc định `lai_tat_ca` (Hybrid – all components), Top-N = 10 |
| Script | [`backend/scripts/manual_rec_test.py`](../backend/scripts/manual_rec_test.py) |
| Backup | `backend/backups/manual_rec_test_20261115_234543.json` (git-ignored) |
| Kết quả đầy đủ (JSON) | `backend/backups/manual_rec_test_results.json` |

## 1. Kết quả

| Test Case | User ID | Course ID | Course | Original Status | Updated Status | Recommended? | Rank (Top-10) |
|---|---|---|---|---|---|---|---|
| User 1 | 1068 | 16 | Foundations: Data, Data, Everywhere | Learned (`completed`) | Not Learned | **Yes** | **4** |
| User 2 | 10246 | 71 | Make the Sale: Build, Launch, and Manage E-commerce Stores | Learned (`completed`) | Not Learned | **Yes** | **1** |
| User 3 | 10346 | 108 | Data Analysis with Python | Learned (`completed`) | Not Learned | **Yes** | **1** |

Thông tin chi tiết của từng tài khoản:

| Test Case | Email đăng nhập | userId gốc | Số khóa đã học (trước → sau) | Ngày học khóa cuối | `interactions.id` | `dataset_split` |
|---|---|---|---|---|---|---|
| User 1 | `learner7970114@dataset.local` | 7970114 | 4 → 3 | 2024-06-08 | 63211 | test |
| User 2 | `learner217903823@dataset.local` | 217903823 | 7 → 6 | 2020-07-01 | 72389 | test |
| User 3 | `learner217903923@dataset.local` | 217903923 | 29 → 28 | 2026-08-30 | 72489 | test |

Top-5 Recommended Courses sau khi đổi trạng thái (khóa kiểm thử in đậm):

| Test Case | Top-5 |
|---|---|
| User 1 | 1. Excel Skills for Business: Advanced · 2. Excel Skills for Business: Essentials · 3. Excel Fundamentals for Data Analysis · **4. Foundations: Data, Data, Everywhere** · 5. Ask Questions to Make Data-Driven Decisions |
| User 2 | **1. Make the Sale: Build, Launch, and Manage E-commerce Stores** · 2. Marketing in a Digital World · 3. The Strategy of Content Marketing · 4. Foundations: Data, Data, Everywhere · 5. Foundations of Project Management |
| User 3 | **1. Data Analysis with Python** · 2. Databases and SQL for Data Science with Python · 3. Tools for Data Science · 4. Data Visualization with Python · 5. What is Data Science? |

## 2. Cách chọn tài khoản

Quy tắc được cài trong `select_cases()`. Quy tắc này xác định và **không dựa vào kết quả gợi ý**:

1. Tài khoản là người học thật của bộ dữ liệu, đang hoạt động, hồ sơ có đủ Field of Study, Interests và Career Goal.
2. Toàn bộ lịch sử "đã học" là dữ liệu gốc (`source = dataset`). Điều kiện này loại một tài khoản có lượt học tạo trên web trong lúc kiểm thử giao diện trước đó.
3. Tài khoản không thuộc danh sách tài khoản demo (`/api/auth/demo-accounts`), để test tự động không dùng chung dữ liệu.
4. **Khóa học cuối cùng** là lượt học có `interaction_date` lớn nhất.
   - Chỉ nhận người có **duy nhất** một khóa ở ngày đó, để tránh mơ hồ.
   - Lượt học đó phải đang ở `completed`.
5. Đa dạng:
   - Ba nhóm độ dài lịch sử: ngắn 3–4, trung bình 6–8, dài ≥ 10 khóa.
   - Khóa cuối thuộc ba lĩnh vực khác nhau: Data Science, Business, Computer Science.
   - Trong mỗi nhóm, lấy người có `dataset_user_id` nhỏ nhất thỏa điều kiện.

## 3. Cơ chế "Not Learned"

- `interactions.status = 'not_learned'` nghĩa là bản ghi được **giữ lại**: không xóa lịch sử, `rating`, `interaction_date`, `source` và `dataset_split` giữ nguyên. Tuy vậy, khóa được xem như **chưa học** ở mọi nơi:
  - Lịch sử đầu vào của recommendation (BM25, BGE, Markov Order-1, bước loại khóa đã học).
  - Knowledge & Skills trên User Profile.
  - Bộ lọc "Hide Completed Courses" của Semantic Search.
  - Trạng thái trên thẻ khóa học.
- Định nghĩa "đã học" nằm ở `LEARNED_STATUSES = ("completed",)` (bỏ `in_progress` từ 20/12/2026; bảng số lượt bên dưới là số liệu lúc chạy test) trong `backend/app/db/models.py`.
- Tính năng này được kiểm tra bởi `test_not_learned_course_returns_to_candidates` và `test_knowledge_skills_follow_learned_courses`.

## 4. Phân tích kết quả

Đóng góp `w·z` của từng model vào hybrid score của khóa kiểm thử:

| Test Case | Markov Order-1 | NCF | BM25 | BGE | User Profile (BGE) | MostPop | Hybrid score |
|---|---|---|---|---|---|---|---|
| User 1 | 0.114 | **2.918** | 0.113 | 0.485 | 0.395 | 0.199 | 4.224 |
| User 2 | **12.985** | 2.885 | 2.045 | 0.696 | 0.044 | 0.110 | 18.766 |
| User 3 | **8.840** | 2.485 | 0.896 | 0.591 | 0.254 | 0.287 | 13.354 |

**User 2 và User 3: Markov Order-1 quyết định.**

- User 2: khóa cuối là phần 6 của chuỗi *Google Digital Marketing & E-commerce*. 37.9% người học khóa trước đó ("Assess for Success: Marketing Analytics and Measurement") học tiếp ngay khóa này.
- User 3: 24.8% người học "Python for Data Science, AI & Development" học tiếp "Data Analysis with Python".
- BM25 và BGE cũng cho z dương vì nội dung gần với khóa vừa học. Vì vậy cả hai khóa đứng **hạng 1**.

**User 1: NCF quyết định.**

- Khóa cuối "Foundations: Data, Data, Everywhere" là **khóa 1** của chuỗi *Google Data Analytics*. Khóa này không phải bước tiếp theo tự nhiên sau các khóa Excel trước đó: P(Excel Intermediate II → Foundations) chỉ 1.2%, nên Markov Order-1 đóng góp rất ít.
- Phần lớn điểm đến từ NCF (+2.92σ), kèm BGE và User Profile (BGE). Kết quả là khóa đứng **hạng 4**.

**Lưu ý về rò rỉ dữ liệu (data leakage). Cần đọc kỹ trước khi diễn giải kết quả.**

- Artifacts production (NCF, ma trận Markov, MostPop) được build trên **toàn bộ** lượt học, gồm cả chính 3 lượt học vừa đổi trạng thái (xem [ARCHITECTURE.md](ARCHITECTURE.md), mục "Khác biệt có chủ đích so với notebook"). Cả 3 lượt đều thuộc tập `test` của notebook.
- Đổi `status` trong DB chỉ thay đổi **lịch sử đầu vào**, không huấn luyện lại artifacts. Vì vậy kết quả trên là **lạc quan** so với một đánh giá sạch.
- Mức ảnh hưởng đã được đo như sau:

| Phép đo | User 1 | User 2 | User 3 |
|---|---|---|---|
| Hạng theo Markov Order-1 riêng: P dùng toàn bộ dữ liệu | 16 | 1 | 1 |
| Hạng theo Markov Order-1 riêng: P tính lại **bỏ toàn bộ lịch sử của chính người đó** | 19 | 1 | 1 |
| Hạng hybrid khi **bỏ thành phần NCF** (chỉ là phân tích độ nhạy, không phải cấu hình của hệ thống) | 10 | 1 | 1 |

- Với Markov Order-1, phần đóng góp của chính người học không đáng kể (hàng trăm người khác có cùng chuyển tiếp).
- NCF thì có "thấy" cặp (người, khóa) này khi huấn luyện. Riêng User 1 phụ thuộc NCF: bỏ NCF thì hạng tụt từ 4 xuống 10, vẫn nằm trong Top-10.
- Thước đo khái quát hóa đúng nghĩa vẫn là kết quả theo giao thức chia theo thời gian của notebook: **HR@10 = 0.7804, nDCG@10 = 0.6258** trên 14.237 người học (test). Ba trường hợp ở đây là ví dụ minh họa, không thay thế số liệu đó.

## 5. Biến môi trường

Script ghi một khối riêng vào **`backend/.env`**, file mà backend thực sự đọc qua `pydantic-settings`.

- Script giữ nguyên mọi biến khác và giữ nguyên kiểu xuống dòng.
- Khối này không chứa mật khẩu hay secret.

```env
# >>> MANUAL RECOMMENDATION TESTING (scripts/manual_rec_test.py)
RECOMMENDATION_TEST_ENABLED=true
RECOMMENDATION_TEST_TOP_N=10

# Test User 1: learner7970114@dataset.local | last course: kvb6uMbTEeqZOA5eKDHL-w – Foundations: Data, Data, Everywhere
TEST_USER_1_ID=1068
TEST_USER_1_COURSE_ID=16

# Test User 2: learner217903823@dataset.local | last course: PdDHPHsIEeyRTg6FtAvfBw – Make the Sale: ...
TEST_USER_2_ID=10246
TEST_USER_2_COURSE_ID=71

# Test User 3: learner217903923@dataset.local | last course: fYuElDEgEeiCvhLLCIZW_A – Data Analysis with Python
TEST_USER_3_ID=10346
TEST_USER_3_COURSE_ID=108
# <<< MANUAL RECOMMENDATION TESTING
```

- `TEST_USER_n_ID` là `users.id`; `TEST_USER_n_COURSE_ID` là `courses.id`.
- `.env.example` có cùng các khóa với giá trị trống. `.env` và `backend/backups/` nằm trong `.gitignore`.
- Mã nguồn không hardcode ID nào. `Settings.manual_test_cases` đọc các biến này và được dùng bởi
  `python -m scripts.manual_rec_test report`.

## 6. Hướng dẫn kiểm tra thủ công

### 6.1 Chạy hệ thống

Nhấp đúp `D:\DATN\app\run.bat`. Trình duyệt tự mở `http://localhost:5173` khi AI engine sẵn sàng.

### 6.2 Xem nhanh cả 3 case

```powershell
cd backend
.venv\Scripts\python -m scripts.manual_rec_test report
```

Mỗi case in ra: user, khóa học, trạng thái hiện tại (Not Learned), có trong Top-10 không, hạng (trước / sau tái xếp
hạng) và lý do bị lọc nếu có. Lệnh này chỉ đọc dữ liệu, không ghi log.

### 6.3 Kiểm tra từng tài khoản

1. Đăng xuất, rồi đăng nhập bằng email trong bảng mục 1, mật khẩu là `DEMO_PASSWORD` trong `backend/.env`.
2. **Learning History** (bước 6; mục Learning history đã chuyển khỏi trang User Profile ngày 13/12/2026):
   - Khóa kiểm thử hiển thị nhãn **Not Learned**.
3. **User Profile → Knowledge & Skills** (bước 4):
   - Kỹ năng chỉ được tổng hợp từ các khóa còn ở trạng thái đã học.
   - Kỹ năng chỉ có ở khóa kiểm thử sẽ không còn xuất hiện.
4. **Learning History → tab "Not Learned"**: thấy đúng 1 khóa. Đây là cách xác định khóa đã chuyển trạng thái.
5. **Recommended Courses**:
   - Tìm khóa kiểm thử trong danh sách Top-10.
   - Đối chiếu thứ hạng với cột Rank ở mục 1 (thẻ có số `#rank`).
   - Mở **Why this course** để xem câu giải thích của engine.
6. Có thể mở tab **Compare** để xem khóa trong bảng *λ formula · z-score blend* (z từng mô hình, điểm Hybrid, hạng #r hoặc lý do bị loại).

### 6.4 Kiểm tra bằng dòng lệnh

```powershell
cd D:\DATN\app\backend
.venv\Scripts\python -m scripts.manual_rec_test report            # in kết quả 3 case từ .env
.venv\Scripts\python -m scripts.manual_rec_test report --json backups\manual_rec_test_results.json
```

## 7. Backup và rollback

- File backup ghi `interaction_id`, `user_id`, `course_id`, `original_status`, `original_updated_at`, `rating`, `source` và `dataset_split` của đúng 3 bản ghi.
- Số lượt theo trạng thái:

  | Trạng thái | Trước | Sau |
  |---|---|---|
  | `completed` | 70.491 | 70.488 |
  | `in_progress` | 5.891 | 5.891 |
  | `not_learned` | 0 | 3 |

  Không có bản ghi nào bị xóa.

Khôi phục trạng thái ban đầu:

```powershell
cd D:\DATN\app\backend
.venv\Scripts\python -m scripts.manual_rec_test rollback --backup backups\manual_rec_test_20261115_234543.json --disable-env
```

- Lệnh kiểm tra từng bản ghi khớp `user_id` / `course_id` trước khi ghi.
- Lệnh trả `status` và `updated_at` về giá trị gốc.
- Với `--disable-env`, lệnh đặt thêm `RECOMMENDATION_TEST_ENABLED=false`.

Ngoài ra có thể khôi phục từng khóa trên giao diện bằng nút **Mark Completed** ở trang Learning History. Cách này cũng giữ nguyên ngày học gốc.

Thiết lập lại từ đầu: `python -m scripts.manual_rec_test select` (chỉ xem trước), sau đó `apply`.
