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
| | `GET /api/me/activity?page=&event=` | Nhật ký hoạt động |
| | `GET /api/me/dashboard` | Learning Dashboard (`skills_acquired`, `n_skills_acquired` cùng nguồn với Knowledge & Skills; không còn `desired_skill_coverage`) |
| Khóa học | `GET /api/courses?q=&domain=&subdomain=&level=&series=&skill=&sort=&page=&page_size=` | Danh sách có lọc, sắp xếp, phân trang |
| | `GET /api/courses/facets`, `GET /api/courses/{id}` | Giá trị lọc; chi tiết + Similar Courses (BGE). Mục *Next Courses* (Markov) đã gỡ 07/12/2026 |
| | `GET /api/meta/profile-options` | Gợi ý cho form hồ sơ: `interests`, `fields_of_study`, `career_goals`, `popular_fields`, `popular_careers` (theo mã), `levels` (không còn `education_levels`, `skills`) |
| | `GET /api/meta/taxonomy/isced` · `…/isced/search?q=` | Danh mục ISCED-F 2013 (109 mã chọn được) / ứng viên cho chữ người học gõ – xem [TAXONOMY.md](TAXONOMY.md) |
| | `GET /api/meta/taxonomy/onet/search?q=` · `…/soc-majors` | Ứng viên nghề O*NET-SOC 2019 (+ nhóm SOC major để lùi) / 23 nhóm nghề lớn |
| AI | `GET /api/recommendations?k=&mode=hybrid\|cf\|lexical\|semantic` | Top-K + bằng chứng engine (`reasons[].text/evidence`: % chuyển tiếp, người học chung, cặp chunk + thuật ngữ chung / cosine) + `components` (z từng mô hình) + `groups` (CF / từ vựng / ngữ nghĩa) + timings + `run_id`. `preset=lai_tat_ca` cũ = `mode=hybrid`. Xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) |
| | `GET /api/recommendations/insights?k=&mode=` | Kết quả như trên cộng toàn bộ pipeline (+ `fusion`: hệ số các cặp chunk) |
| | `GET /api/recommendations/compare?k=` | 4 danh sách cạnh nhau (hybrid, cf, lexical, semantic), không lưu |
| | `GET /api/recommendations/presets` | 4 chế độ + kết quả val/test của phiên bản đang chạy + số tham chiếu notebook (coursera) |
| | `GET /api/recommendations/benchmark` | Kết quả mọi phương pháp của phiên bản đang chạy (val/test, theo nhóm người học) + so cặp đôi kèm KTC 95% |
| | `GET /api/recommendations/runs` | Lịch sử gợi ý của tôi |
| Admin | `GET /api/admin/stats`, `/users`, `/courses`, `/activity`, `/system` | Thống kê (`interactions.not_learned`), quản lý, trạng thái, kiểm chứng parity |
| | `GET /api/admin/manual-test` | Chạy gợi ý cho 3 test case trong `.env` (chỉ đọc, không ghi log). Xem [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md) |
| | `PATCH /api/admin/users/{id}`, `PATCH /api/admin/courses/{id}`, `POST /api/admin/system/reload-engine` | Đổi quyền / khóa tài khoản, ẩn / hiện khóa học, nạp lại engine |
| Hệ thống | `GET /api/health` | DB, engine, encoder |

## Bằng chứng của một khóa trong `GET /api/recommendations`

```jsonc
{
  "rank": 1, "course": {/* thẻ khóa học */}, "score": 2.41,
  "components": {"itemknn": {"z": 3.1, "contribution": 3.1, "label": "ItemKNN", "group": "cf"}, /* … 5 mô hình */},
  "groups": {"cf": 6.8, "lexical": 2.1, "semantic": 1.7},
  "reasons": [
    {"component": "itemknn", "text": "379 người học cả “Foundations: Data, Data, Everywhere” và khóa này (độ tương đồng cosine 0.49)",
     "evidence": {"from_course_key": "…", "co_learners": 379, "cosine": 0.49}},
    {"component": "lexical", "text": "Từ khóa chung giữa mô tả của “…” và mô tả của khóa này: tableau, data visualization",
     "evidence": {"family": "lexical", "side": "course", "query_chunk": "description", "doc_chunk": "description",
                  "coef": 0.21, "z": 2.4, "terms": ["tableau", "data visualization"], "bm25": 18.7}}
  ]
}
```

Tầng giải thích rule-based và AI (Gemini, endpoint `…/ai-explanations`) đã **gỡ ngày 07/12/2026**.
Chức năng Semantic Search (`POST /api/search`, `GET /api/me/searches`) cũng đã **gỡ ngày 07/12/2026**.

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
- `PUT /api/me/profile` nhận `{field_isced_code?, field_input?, field_match?, career_onet_code?, career_soc_major?, career_input?, career_match?, field_of_study?, interests[], career_goal?, learning_history_note, onboarding_completed?}`.
  - Ngành và mục tiêu **bị ràng buộc theo danh mục**. Khi gửi mã, máy chủ tự đặt `field_of_study` / `career_goal` bằng tên chuẩn.
  - Nếu chỉ gửi chữ, chữ đó phải khớp tất định. Nếu không, trả **422 `taxonomy_unresolved`** kèm `details.candidates`.
  - Mã ngoài danh mục, hoặc mã `9999`, cũng trả 422. Xem [TAXONOMY.md](TAXONOMY.md).
- Response có thêm khối `taxonomy`: `field_isced` {code, name, narrow_*, broad_*}, `career_onet`, `career_soc_major`, `*_input`, `*_match(_label)`, `field_state` / `career_state` (`ok` | `legacy_text` | `empty`).
- Các trường cũ (`education_level`, `learning_goals`, `current_knowledge`, `current_skills`, `desired_skills`) bị bỏ qua nếu client vẫn gửi.
- Độ hoàn thiện tính trên 4 mục: Field of Study, Interests, Career Goal, Completed Courses.

- Khóa của `components`: `itemknn`, `bpr`, `ncf`, `lexical`, `semantic` (Markov đã bỏ 07/12/2026). Tên hiển thị nằm ở `label`.
- `career_alignment.level` trả về `Cao` / `Trung bình` / `Thấp`; giao diện hiển thị thành High / Medium / Low.
