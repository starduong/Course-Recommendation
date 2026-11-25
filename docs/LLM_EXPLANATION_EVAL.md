# Đánh giá tầng giải thích LLM (2026-11-24)

Sinh bởi `python -m scripts.llm_explanations eval` – không dùng cache, mỗi khóa đi qua bộ kiểm tra độ trung thực.

> **Lưu ý:** báo cáo này chạy với prompt **v1**, lúc Google đang quá tải (503/504) ở cả hai model, nên chỉ 10/120 câu được sinh. Ví dụ #1 bên dưới để lộ tên trường JSON ("top_percent 8%"); lỗi này nay đã bị validator chặn (`banned_term`) và prompt đã nâng lên **v2**. Hãy chạy lại `python -m scripts.llm_explanations eval --n 20 --md ../docs/LLM_EXPLANATION_EVAL.md` khi API ổn định để có số liệu đưa vào luận văn.

| Chỉ số | Giá trị |
|---|---|
| Model (dự phòng) | `gemini-3.5-flash-lite` (`gemini-3.1-flash-lite`) |
| Prompt version · batch size | v1 · 5 |
| Mẫu | 12 người học × Top-10 = 120 khóa |
| **Faithfulness rate** (qua kiểm tra / số câu LLM được kiểm tra) | **100.0%** (10 câu) |
| Nguồn hiển thị cuối | llm: 10, template: 110 |
| Độ trễ một lời gọi LLM p50 / p95 | 4253.6 / 4253.6 ms (n = 2) |
| Độ trễ cả request (các lô song song) p50 / p95 | 1.8 / 9.2 s |

## Lý do bị loại (validator)

- (không có)

## Lý do dùng câu mẫu (fallback)

- `unavailable:gemini-3.5-flash-lite:overloaded`: 40
- `unavailable:gemini-3.5-flash-lite:circuit_open`: 70

## Ví dụ: câu mẫu và LLM

### Người học 1 · #1 Python for Data Science, AI & Development

**Câu mẫu**

- 14.1% người học “Introduction to Artificial Intelligence (AI)” học tiếp ngay khóa này
- Những người học có lịch sử tương tự bạn thường chọn khóa này (NCF cao hơn trung bình +0.40 độ lệch chuẩn)
- Tương đồng ngữ nghĩa với User Profile của bạn: cosine 0.569 (cao hơn 92% khóa học)
- Được nhiều người học lựa chọn (7,869 người trong dữ liệu)
- Chia sẻ nhiều thuật ngữ chuyên môn với “Introduction to Artificial Intelligence (AI)” (BM25 92.8)
- Nội dung gần về ngữ nghĩa với khóa bạn đã học “Introduction to Artificial Intelligence (AI)” (cosine 0.680)

**LLM** (`gemini-3.5-flash-lite`)

> Khóa này có 14.1% người học từ khóa “Introduction to Artificial Intelligence (AI)” tiếp tục học.
>
> - Khóa này thuộc top_percent 8% phù hợp nhất với hồ sơ của bạn.
> - Bạn sẽ trang bị được các kỹ năng Python Programming, Scripting và NumPy.
> - Có 7869 người học trong dữ liệu đã chọn khóa này.

### Người học 1 · #4 Excel Skills for Business: Essentials

**Câu mẫu**

- 8.0% người học “Speak English Professionally: In Person, Online & On the Phone” học tiếp ngay khóa này
- Những người học có lịch sử tương tự bạn thường chọn khóa này (NCF cao hơn trung bình +0.74 độ lệch chuẩn)
- Tương đồng ngữ nghĩa với User Profile của bạn: cosine 0.557 (cao hơn 84% khóa học)
- Được nhiều người học lựa chọn (9,987 người trong dữ liệu)
- Chia sẻ nhiều thuật ngữ chuyên môn với “Introduction to Artificial Intelligence (AI)” (BM25 79.2)
- Nội dung gần về ngữ nghĩa với khóa bạn đã học “Introduction to Artificial Intelligence (AI)” (cosine 0.617)

**LLM** (`gemini-3.5-flash-lite`)

> Khóa này được 8.0% học viên từ khóa “Speak English Professionally: In Person, Online & On the Phone” chọn học tiếp.
>
> - Bạn nên chuẩn bị trước kỹ năng Microsoft Excel vì đây là kỹ năng thiếu.
> - Khóa này nằm trong top_percent 16% phù hợp với hồ sơ của bạn.
> - Bạn sẽ phát triển các kỹ năng Microsoft Excel, Spreadsheet Software và Analytical Skills.

### Người học 3 · #7 Ask Questions to Make Data-Driven Decisions

**Câu mẫu**

- Những người học có lịch sử tương tự bạn thường chọn khóa này (NCF cao hơn trung bình +0.43 độ lệch chuẩn)
- Chia sẻ nhiều thuật ngữ chuyên môn với “Project Execution: Running the Project” (BM25 175.8)
- Nội dung gần về ngữ nghĩa với khóa bạn đã học “Project Execution: Running the Project” (cosine 0.706)
- Được nhiều người học lựa chọn (5,545 người trong dữ liệu)
- Tương đồng ngữ nghĩa với User Profile của bạn: cosine 0.471 (cao hơn 71% khóa học)
- 4.1% người học “Indigenous Canada” học tiếp ngay khóa này

**LLM** (`gemini-3.5-flash-lite`)

> Nội dung khóa này gần với khóa bạn đã học “Project Execution: Running the Project”.
>
> - Dùng nhiều khái niệm chuyên môn chung với khóa “Project Execution: Running the Project”.
> - Khóa thuộc nhóm top_percent 29 phần trăm phù hợp nhất với hồ sơ của bạn và 5545 người học đã chọn.
> - Bạn nên chuẩn bị trước các kỹ năng Applied Mathematics, Curiosity trước khi học.

