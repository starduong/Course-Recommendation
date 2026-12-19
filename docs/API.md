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
| | `GET /api/meta/taxonomy/cip?family=` · `…/cip/families` · `…/cip/search?q=` | Danh mục CIP 2020 (2.143 mã 6 chữ số chọn được, lọc theo nhóm 2 chữ số) / các nhóm / ứng viên cho chữ người học gõ – xem [TAXONOMY.md](TAXONOMY.md) |
| | `GET /api/meta/taxonomy/onet/search?q=` · `…/onet?major=` · `…/soc-majors` | Ứng viên nghề O*NET-SOC 2019 / danh mục 1.016 nghề (lọc theo nhóm) / 23 nhóm nghề lớn kèm số nghề |
| AI | `GET /api/recommendations?k=&mode=hybrid\|cf\|lexical\|semantic` | Top-K + câu giải thích `why[]` (panel Why this course) + bằng chứng engine (`reasons[].text/evidence`: % chuyển tiếp, người học chung, cặp chunk + thuật ngữ chung / cosine) + `components` (z từng mô hình) + `groups` (CF / từ vựng / ngữ nghĩa) + timings + `run_id`. `preset=lai_tat_ca` cũ = `mode=hybrid`. Xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) |
| | `GET /api/recommendations/compare?k=` | Tab Compare: các chế độ cạnh nhau (hybrid, cf, markov, lexical, semantic), không lưu; kèm `ranking` (mọi khóa chưa học theo thứ tự điểm Hybrid, từ vị trí 1 đến khóa cuối của Top-K: `position`, z của Markov / BGE-M3 / BM25, `display` = điểm cùng số chữ số thập phân với panel Why, `final_rank` = hạng #r của danh sách, lý do bị loại, `why_score` = câu “Xếp hạng” của panel Why), `decimals`, `popularity_only` và `formula` (λ, n_u, μ, β) |
| | `GET /api/recommendations/presets` | 5 chế độ + kết quả val/test của phiên bản đang chạy + số tham chiếu notebook |
| | `GET /api/recommendations/runs` | Lịch sử gợi ý của tôi |
| Admin | `GET /api/admin/users`, `/courses`, `/activity` | Danh sách người dùng, khóa học (kèm số lần được gợi ý), nhật ký gợi ý |
| | `PATCH /api/admin/users/{id}`, `PATCH /api/admin/courses/{id}` | Đổi quyền / khóa tài khoản, ẩn / hiện khóa học |
| Hệ thống | `GET /api/health` | DB, engine, encoder |

## Bằng chứng của một khóa trong `GET /api/recommendations`

```jsonc
{
  "rank": 1, "position_before_rerank": 5, "course": {/* thẻ khóa học */}, "score": 16.382,
  "match_percentile": 99.9, "n_candidates": 4110,
  "components": {
    "markov":   {"z": 17.00, "weight": 0.9596, "contribution": 16.309, "label": "Markov (order-1)", "group": "sequence"},
    "semantic": {"z": 2.07,  "weight": 0.0121, "contribution": 0.025,  "label": "BGE-M3 · 54 cells · XGBoost", "group": "semantic"},
    "lexical":  {"z": 1.67,  "weight": 0.0283, "contribution": 0.047,  "label": "BM25 · 54 cells · XGBoost", "group": "lexical"}
  },
  "summary": {"driver": "markov", "shares": {"markov": 0.9956, "semantic": 0.0015, "lexical": 0.0029}, "level_deferred": false},
  "rerank_detail": {"score_rank": 5, "held_back": {"chain": 2}, "reordered": 0},
  "substitute_for": {"id": 13, "title": "Using Python to Access Web Data", "kind": "chain", "reason": "Chưa học khóa trước trong chuỗi …" /* … */},
  "reasons": [
    {"component": "markov", "order": 0,
     "text": "Sau “Capstone: Retrieving, Processing, and Visualizing Data with Python”, 24/604 lượt học tiếp (4.0%) chọn khóa này – đứng thứ 6 trong 155 khóa được học tiếp",
     "evidence": {"from_course": "Capstone: …", "from_id": 15, "transitions": 24, "out_transitions": 604, "probability": 0.0397,
                  "next_rank": 6, "n_next": 155, "recency_weight": 1.0, "share": 0.712, "n_u": 1186.5, "lambda": 0.9596}},
    {"component": "semantic", "order": 0,
     "text": "Mô tả của khóa này gần nghĩa với mô tả của “Capstone: …” (cosine 0.77, thuộc top 1% khóa gần nhất)",
     "evidence": {"family": "semantic", "side": "course", "query_chunk": "description", "doc_chunk": "description",
                  "from_id": 15, "cosine": 0.765, "top_percent": 1, "shap_share": 0.778 /* + shap, z, query_snippet, doc_snippet … */}}
  ]
}
```

Ví dụ thật của người học `users.id = 184` (λ_u = 0,9596); `from_id` / `substitute_for.id` là id DB của khóa (15 = “Capstone…”, 13 = “Using Python to Access Web Data”) để
liên kết tới trang khóa học. Ý nghĩa từng trường: [WHY_THIS_COURSE.md](WHY_THIS_COURSE.md) §3–§5, ví dụ đầy đủ §8. Kết quả còn có `formula` =
`{mu, beta, n_u, lambda}` của người học. Ở `mode=cf`, lý do NCF có thêm `embedding_cosine`, `top_percent`, `co_learners`,
`from_learners`.

Tầng giải thích rule-based và AI (Gemini, endpoint `…/ai-explanations`) đã **gỡ ngày 07/12/2026**.
Chức năng Semantic Search (`POST /api/search`, `GET /api/me/searches`) cũng đã **gỡ ngày 07/12/2026**.

## `GET /api/me/profile`

```json
{
  "field_of_study": "Statistics",
  "interests": ["Electrical Engineering", "Probability and Statistics"],
  "career_goal": "Data Scientists",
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
- `PUT /api/me/profile` nhận `{field_cip_code?, field_input?, field_match?, career_onet_code?, career_soc_major?, career_input?, career_match?, field_of_study?, interests[], career_goal?, onboarding_completed?}`.
  - Ngành và mục tiêu **bị ràng buộc theo danh mục**. Khi gửi mã, máy chủ tự đặt `field_of_study` / `career_goal` bằng tên chuẩn.
  - Nếu chỉ gửi chữ, chữ đó phải khớp tất định. Nếu không, trả **422 `taxonomy_unresolved`** kèm `details.candidates`.
  - Mã ngoài danh mục, hoặc mã `9999`, cũng trả 422. Xem [TAXONOMY.md](TAXONOMY.md).
- Response có thêm khối `taxonomy`: `field_cip` {code, title, definition, series_*, family_*}, `career_onet`, `career_soc_major`, `*_input`, `*_match(_label)`, `field_state` / `career_state` (`ok` | `empty`).
- Các trường cũ (`education_level`, `learning_goals`, `current_knowledge`, `current_skills`, `desired_skills`, `learning_history_note`) bị bỏ qua nếu client vẫn gửi; các cột này đã gỡ khỏi DB ngày 17/12/2026.
- `profile_text` được ghép khi đọc (không lưu). `has_vector` / `vector_*` đọc từ `learner_profile_chunk_embeddings`.
- Độ hoàn thiện tính trên 4 mục: Field of Study, Interests, Career Goal, Completed Courses.

- Khóa của `components`: `markov`, `semantic`, `lexical` (chế độ hybrid) và `ncf` (chế độ cf). Tên hiển thị nằm ở `label`.
- `career_alignment.level` trả về `Cao` / `Trung bình` / `Thấp`; giao diện hiển thị thành High / Medium / Low.
