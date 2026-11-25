# Tài liệu API

- Swagger UI tương tác: `http://127.0.0.1:8000/docs`. OpenAPI JSON: [`openapi.json`](openapi.json).
- Xác thực: header `Authorization: Bearer <access_token>`, lấy từ `/api/auth/login` hoặc `/api/auth/register`.

## Định dạng lỗi

```json
{ "error": { "code": "validation_error", "message": "Dữ liệu không hợp lệ",
             "details": { "errors": [ { "field": "password", "message": "..." } ] } } }
```

| HTTP | code | Khi nào |
|---|---|---|
| 401 | `not_authenticated`, `invalid_token`, `token_expired`, `bad_credentials` | Chưa đăng nhập, token sai hoặc hết hạn, sai mật khẩu |
| 403 | `forbidden`, `inactive_user`, `demo_disabled` | Không đủ quyền, tài khoản bị khóa, tắt đăng nhập demo |
| 404 | `not_found` | Không có tài nguyên, hoặc khóa học bị ẩn |
| 409 | `email_taken`, `dataset_history` | Email trùng; xóa lịch sử gốc của bộ dữ liệu (dùng `not_learned` thay vì xóa) |
| 422 | `validation_error`, `weak_password` | Dữ liệu vào sai |
| 500 | `database_error`, `internal_error` | Lỗi phía máy chủ (có ghi log) |
| 503 | `database_unavailable`, `model_unavailable`, `engine_unavailable` | Mất DB, mô hình hoặc artifacts chưa sẵn sàng |

## Endpoint

| Nhóm | Method & path | Mô tả |
|---|---|---|
| Auth | `POST /api/auth/register` | Đăng ký `{email, password, full_name}` → token |
| | `POST /api/auth/login` | Đăng nhập |
| | `GET /api/auth/demo-accounts`, `POST /api/auth/demo-login` | Tài khoản demo (người học thật), đăng nhập nhanh khi `ENV=development` |
| | `GET/PUT /api/auth/me`, `PUT /api/auth/me/password`, `POST /api/auth/logout` | Tài khoản |
| User Profile | `GET/PUT /api/me/profile` | Xem dưới. PUT tự mã hóa lại vector khi 3 trường hồ sơ đổi |
| | `GET /api/me/profile/representation` | Văn bản hồ sơ, vector (32 chiều đầu), chuẩn, khóa gần nhất |
| Lịch sử học | `GET /api/me/courses?status=` | `status ∈ {in_progress, completed, not_learned}`; bỏ trống thì trả tất cả |
| | `POST /api/me/courses` | `{course_id, status: in_progress\|completed, rating?, interaction_date?}`. Nếu bản ghi đã có (kể cả `not_learned`) thì cập nhật, giữ ngày gốc nếu không gửi ngày |
| | `PATCH /api/me/courses/{id}` | `{status?: in_progress\|completed\|not_learned, rating?}`. `not_learned` giữ bản ghi nhưng loại khỏi lịch sử gợi ý (ghi log `mark_not_learned`) |
| | `DELETE /api/me/courses/{id}` | Chỉ xóa được lượt học tạo trên web; lịch sử gốc trả `409 dataset_history` |
| | `GET /api/me/saved`, `PUT/DELETE /api/me/saved/{id}` | Khóa đã lưu |
| | `GET /api/me/activity?page=&event=`, `GET /api/me/searches` | Nhật ký |
| | `GET /api/me/dashboard` | Learning Dashboard (`skills_acquired`, `n_skills_acquired` cùng nguồn với Knowledge & Skills; không còn `desired_skill_coverage`) |
| Khóa học | `GET /api/courses?q=&domain=&subdomain=&level=&series=&skill=&sort=&page=&page_size=` | Danh sách có lọc, sắp xếp, phân trang |
| | `GET /api/courses/facets`, `GET /api/courses/{id}` | Giá trị lọc; chi tiết + Similar Courses (BGE) + Next Courses (Markov Order-1) |
| | `GET /api/meta/profile-options` | Gợi ý cho form hồ sơ: `interests`, `fields_of_study`, `career_goals`, `levels` (không còn `education_levels`, `skills`) |
| AI | `POST /api/search` | `{query, k, mode: semantic\|keyword\|compare, level?, domain?, exclude_learned?}` |
| | `GET /api/recommendations?k=&preset=` | Top-K + giải thích (câu mẫu, `reasons[].evidence`) + timings + `run_id` + `llm_explanations.{enabled, batch_size, model}` |
| | `GET /api/recommendations/insights?k=&preset=` | Kết quả như trên cộng toàn bộ pipeline |
| | `GET /api/recommendations/presets` | Cấu hình hybrid từ notebook, kèm `components.{label, group}` (tên chuẩn tiếng Anh) |
| | `GET /api/recommendations/benchmark` | Kết quả test của 9 phương pháp trong notebook (Markov Order-1, NCF, BM25, TF-IDF, BGE, SBERT, MostPop, User Profile (BGE), Random) + hybrid |
| | `GET /api/recommendations/runs` | Lịch sử gợi ý của tôi |
| | `GET /api/recommendations/{run_id}/explanations?ranks=1-5` | Giải thích bằng LLM (Gemini) cho một lần gợi ý của chính mình, tối đa 20 rank mỗi request. Mỗi mục có `source ∈ {cache, llm, template, pending}`: `template` nghĩa là frontend giữ câu mẫu (tắt, lỗi, hoặc không qua bộ kiểm tra; lý do ở `reason`); `pending` nghĩa là lời gọi đang chạy nền (`pending: true`), gọi lại sau ~2 s. Xem [LLM_EXPLANATION_PLAN.md](LLM_EXPLANATION_PLAN.md) |
| | `GET /api/recommendations/explanations/status` | Cấu hình tầng LLM, thống kê (cache hit, faithfulness, lý do loại), độ trễ p50/p95, model đang bị ngắt |
| Admin | `GET /api/admin/stats`, `/users`, `/courses`, `/activity`, `/system` | Thống kê (`interactions.not_learned`), quản lý, trạng thái, kiểm chứng parity |
| | `GET /api/admin/manual-test` | Chạy gợi ý cho 3 test case trong `.env` (chỉ đọc, không ghi log). Xem [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md) |
| | `PATCH /api/admin/users/{id}`, `PATCH /api/admin/courses/{id}`, `POST /api/admin/system/reload-engine` | Đổi quyền / khóa tài khoản, ẩn / hiện khóa học, nạp lại engine |
| Hệ thống | `GET /api/health` | DB, engine, encoder |

## `GET /api/me/profile`

```json
{
  "field_of_study": "Statistics",
  "interests": ["Electrical Engineering", "Probability and Statistics"],
  "career_goal": "Data Scientists",
  "learning_history_note": null,
  "knowledge": {
    "source": "courses.ky_nang_dat_duoc",
    "skills": [{"name": "Spreadsheet Software", "n_courses": 10, "completed": true,
                "courses": [{"id": 34, "title": "Excel Skills for Business: Essentials", "status": "completed"}]}],
    "n_skills": 224, "n_learned_courses": 28, "n_courses_without_skills": 0
  },
  "profile_text": "Field of study: Statistics. Interests: .... Career goal: Data Scientists.",
  "has_vector": true, "vector_model": "BAAI/bge-m3", "vector_dim": 1024,
  "completeness": 100, "missing_fields": [], "n_history": 28
}
```

- `knowledge` chỉ đọc. Nó được tổng hợp từ `ky_nang_dat_duoc` của các khóa có `status ∈ {in_progress, completed}`.
- `PUT /api/me/profile` nhận `{field_of_study, interests[], career_goal, learning_history_note, onboarding_completed?}`.
- Các trường cũ (`education_level`, `learning_goals`, `current_knowledge`, `current_skills`, `desired_skills`) bị bỏ qua nếu client vẫn gửi.
- Độ hoàn thiện tính trên 4 mục: Field of Study, Interests, Career Goal, Completed Courses.

## Ví dụ: một mục gợi ý

```json
{
  "rank": 1, "score": 16.87, "match_percentile": 100.0, "position_before_rerank": 1,
  "components": {
    "chuyen": {"label": "Markov Order-1", "group": "CF", "weight": 1.0, "raw": 0.445, "z": 11.71, "contribution": 11.71},
    "bm25":   {"label": "BM25", "group": "CBF", "weight": 0.25, "raw": 365.9, "z": 7.80, "contribution": 1.95},
    "pho_bien": {"label": "MostPop", "group": "Baseline", "weight": 0.25, "raw": 6.1, "z": 0.6, "contribution": 0.15}
  },
  "reasons": [{"component": "chuyen", "text": "38.3% người học “Teach English Now! Technology Enriched Teaching” học tiếp ngay khóa này"}],
  "skills_to_gain": ["..."], "interests_matched": ["Education"],
  "missing_prerequisite_skills": ["Computer Literacy"],
  "career_alignment": {"cosine": 0.464, "percentile": 90.4, "level": "Cao"},
  "course": {"id": 12, "title": "Teach English Now! Capstone Project 2", "status": null, "...": "..."}
}
```

- Khóa của `components` là định danh nội bộ, giữ nguyên như notebook. Tên hiển thị nằm ở `label`.
- `career_alignment.level` trả về `Cao` / `Trung bình` / `Thấp`; giao diện hiển thị thành High / Medium / Low.
