# Kịch bản demo trước hội đồng (khoảng 12–15 phút)

> **Cập nhật 07/12/2026.** Phần mô tả / số liệu về engine Baseline (*ensemble 'lai tat ca'*: BM25, BGE, User Profile,
> NCF, **Markov Order-1**, MostPop) và chức năng **Semantic Search** (trang `/search`) trong tài liệu này là **lịch sử**
> (Semantic Search đã gỡ khỏi ứng dụng). Ứng dụng hiện phục vụ
> **Lai CombSUM · CF (ItemKNN, BPR-MF, NCF) + từ vựng + ngữ nghĩa** – thuật toán Markov đã **gỡ khỏi ứng dụng**.
> Xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) và [VECTOR_DB.md](VECTOR_DB.md).


## Chuẩn bị (trước buổi bảo vệ)

1. Nhấp đúp `run.bat`. Script kiểm tra PostgreSQL và pgvector, mở cửa sổ backend và frontend, rồi tự mở trình duyệt khi BGE-M3 đã nạp xong (khoảng 20 giây).
2. Kiểm tra góc trái dưới hiển thị **"AI engine ready"**.
3. Đăng nhập admin, vào **Admin → System**:
   - PostgreSQL + pgvector, Recommendation engine và Embedding model đều ở trạng thái **Online**. Dòng *Vector check* phải là `max |Δ| = 0`.
   - Bảng *Notebook reproducibility check* có màu xanh.
   - Bảng *Manual Recommendation Test* hiển thị 3 case (xem [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md)).
4. Tạo sẵn một tài khoản người dùng mới để không phải gõ trong lúc demo (tùy chọn).

## Phần 1 – Người dùng mới: từ cold start đến cá nhân hóa

| # | Thao tác | Điểm cần nói |
|---|---|---|
| 1 | **Đăng ký** tài khoản mới; hệ thống chuyển sang trang User Profile | Mật khẩu băm bằng bcrypt, phiên đăng nhập dùng JWT |
| 2 | Vào **Recommended Courses** *trước khi* khai báo hồ sơ | Banner cold start: chưa có lịch sử và hồ sơ nên chỉ còn **MostPop** (Baseline). z của các model khác bằng 0, đúng công thức notebook |
| 3 | **User Profile**: Field of Study `Computer Science`; Interests `Machine Learning`, `Data Analysis` (chip); Career Goal `Data Scientists` → Save | Panel *Semantic Representation*: văn bản đầu vào, vector 1.024 chiều, ‖v‖ = 1, các khóa gần nhất theo cosine. Hồ sơ chỉ dùng đúng 3 trường như notebook |
| 4 | **User Profile → Knowledge & Skills** | Chưa có khóa đã học nên danh sách trống. Knowledge & Skills **không nhập tay**; hệ thống tổng hợp từ `ky_nang_dat_duoc` của Completed Courses |
| 5 | **Semantic Search** bằng câu tiếng Việt mẫu, chế độ **Compare** | BGE-M3 hiểu tiếng Việt; BM25 chỉ khớp từ khóa. Hiển thị thời gian mã hóa và truy hồi |
| 6 | Quay lại **Recommended Courses** | Model **User Profile (BGE)** đã hoạt động. Mở "Why is this course recommended?" để xem đóng góp w·z |
| 7 | Mở một khóa → **Completed** (5 sao) | Lịch sử học được cập nhật. **Knowledge & Skills** hiện ngay các kỹ năng của khóa này |
| 8 | Quay lại **Recommended Courses** | Khóa vừa học biến mất. **BM25, BGE, Markov Order-1** xuất hiện. Lý do mới: "x% người học *khóa A* học tiếp ngay khóa này" |
| 9 | **Learning History** → Activity Log | Mọi tương tác đều được ghi lại |

## Phần 2 – Người học thật trong bộ dữ liệu: đủ CF + CBF

1. Đăng xuất, chọn một **tài khoản demo** ở trang đăng nhập.
2. **Dashboard**: lĩnh vực trong lịch sử, Skills Acquired, Top Recommended Courses.
3. **Recommended Courses**: đủ 6 model, có NCF vì người học nằm trong dữ liệu huấn luyện.

## Phần 3 – Manual test: gợi ý lại khóa học cuối cùng

1. Đăng nhập `learner217903923@dataset.local` (mật khẩu `DEMO_PASSWORD`).
2. **Learning History → Not Learned**: khóa "Data Analysis with Python" được chuyển từ Completed sang Not Learned. Bản ghi vẫn còn, chỉ không được tính là đã học.
3. **Recommended Courses**: khóa này đứng **#1**.
   - Lý do chính là Markov Order-1: 24.8% người học "Python for Data Science, AI & Development" học tiếp ngay khóa này.
   - Ngoài ra có NCF, BM25 và BGE.
4. Nói rõ giới hạn: NCF và Markov đã thấy lượt học này khi build artifacts. Thước đo khái quát hóa đúng nghĩa là HR@10 = 0.7804 của notebook (chi tiết ở [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md)).

## Phần 4 – Technical Demo (trang dành cho hội đồng)

| Bước | Nội dung trên trang |
|---|---|
| 1 Learner Representation | User Profile text và vector; Learning History với recency weight 1, 0.5, 0.25… |
| 2 Semantic Retrieval | Top-10 theo User Profile (BGE) và theo BGE của lịch sử |
| 3 Component Scoring | μ, σ, max, top-5 của từng model, gắn nhãn **CF / CBF / Baseline** |
| 4 Ensemble | Heatmap z-score, hybrid score, trạng thái Top-K / Filtered |
| 5 Re-ranking | Khóa bị loại kèm lý do |
| 6 Top-K | Biểu đồ đóng góp w·z xếp chồng |
| Benchmark | Kết quả test của 9 phương pháp: Markov Order-1, NCF, BM25, TF-IDF, BGE, SBERT, MostPop, User Profile (BGE), Random, cùng cấu hình hybrid |

**Ablation:** đổi cấu hình ở góc trên (*BM25 only*, *User Profile (BGE) only*, *Hybrid CF*…). Mỗi cấu hình hiển thị nDCG@10 của nó trong notebook.

## Phần 5 – Quản trị

| Tab | Nội dung |
|---|---|
| **Overview** | Người dùng, khóa học, Searches / Recommendation Runs theo ngày, số lượt Not Learned |
| **Courses** | Ẩn một khóa: khóa biến mất khỏi tìm kiếm và gợi ý ngay; sau đó hiện lại |
| **System** | Notebook reproducibility check; Manual Recommendation Test (Re-run); model registry có sha256 |

## Câu hỏi thường gặp

| Câu hỏi | Trả lời |
|---|---|
| "Match" có phải xác suất không? | Không. Đó là percentile xếp hạng trong tập ứng viên. Điểm thật là hybrid score Σ w·z |
| Knowledge & Skills lấy từ đâu? | Từ `ky_nang_dat_duoc` của các khóa ở trạng thái Completed / In Progress; đã gộp trùng và chuẩn hóa. Người dùng không tự khai báo |
| Vì sao bỏ trình độ học vấn và mục tiêu học tập? | Hai trường này không có trong dữ liệu và không được model nào dùng. User Profile embedding chỉ dùng 3 trường đã thực nghiệm |
| Not Learned khác xóa lịch sử thế nào? | Not Learned giữ nguyên bản ghi (ngày, rating, nguồn) để truy vết và khôi phục, nhưng loại khỏi mọi tính toán "đã học" |
| Trọng số lấy ở đâu? | Từ tìm kiếm lưới 65.511 tổ hợp trên tập val trong notebook (ô 15) |
| MostPop thuộc nhóm nào? | Baseline (phương pháp đối chứng). Trong hybrid, MostPop có trọng số 0.25 |
