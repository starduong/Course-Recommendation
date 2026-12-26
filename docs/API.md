# Tài liệu API

> **Nhánh `catalog-278`:** các ví dụ số và số đo trong tài liệu này được đo trên bản **4.114 khóa** (nhánh `main`,
> công thức λ có trần λmax = 0,4). Cách tính không đổi; trên bản 278 khóa (λmax = 0,55, μ = 100, điểm là z chuẩn hóa về
> (−1; 1)) các con số khác. Số liệu của bản 278 khóa: [CATALOG_278.md](CATALOG_278.md) và [DEMO.md](DEMO.md).
> Phản hồi gợi ý và `compare` của bản 278 khóa có thêm
> `"z_norm": {"max": 0.998, "z_unit": 16.1805, "scale": 0.061679}` (ví dụ người học 1068): z_unit = |z| gốc lớn nhất
> của người học, mọi z và điểm đã nhân `scale` = 0,998 / z_unit ([CATALOG_278.md](CATALOG_278.md) §1.2).

| Mục | Giá trị |
|---|---|
| Địa chỉ gốc | `http://127.0.0.1:8000` (frontend gọi qua proxy `/api` của Vite) |
| Swagger UI | `http://127.0.0.1:8000/docs` |
| OpenAPI JSON | [`openapi.json`](openapi.json) |
| Xác thực | Header `Authorization: Bearer <access_token>`, lấy từ `/api/auth/login` hoặc `/api/auth/register`. Token JWT HS256, hạn 8 giờ |
| Định dạng | JSON UTF-8. Mỗi response có header `X-Response-Time-ms` |

Luồng xử lý phía sau từng endpoint: [FUNCTIONAL_FLOWS.md](FUNCTIONAL_FLOWS.md).

## 1. Định dạng lỗi

```json
{ "error": { "code": "validation_error", "message": "Dữ liệu không hợp lệ",
             "details": { "errors": [ { "field": "password", "message": "..." } ] } } }
```

| HTTP | `code` | Khi nào |
|---|---|---|
| 400 | `bad_mode` | Tham số `preset` không phải chế độ hợp lệ |
| 401 | `not_authenticated`, `invalid_token`, `token_expired`, `bad_credentials`, `inactive_user` | Chưa đăng nhập, token sai / hết hạn, sai mật khẩu, tài khoản không còn hoặc bị khóa (khi dùng token) |
| 403 | `forbidden`, `inactive_user`, `demo_disabled` | Không phải admin, đăng nhập vào tài khoản bị khóa, tắt đăng nhập demo |
| 404 | `not_found` | Không có tài nguyên, hoặc khóa học bị ẩn |
| 409 | `email_taken`, `dataset_history` | Email trùng; xóa lịch sử gốc của bộ dữ liệu (dùng `not_learned` thay cho xóa) |
| 422 | `validation_error`, `weak_password`, `taxonomy_unresolved` | Dữ liệu vào sai; mật khẩu yếu; ngành / nghề không khớp danh mục |
| 500 | `database_error`, `internal_error` | Lỗi phía máy chủ (có ghi log) |
| 503 | `database_unavailable`, `model_unavailable`, `engine_unavailable` | Mất kết nối DB, BGE-M3 chưa nạp được, mô hình lai chưa sẵn sàng hoặc artifact sai |

## 2. Danh sách endpoint

Cột **Quyền**: `–` công khai, `tùy chọn` có token thì trả thêm trạng thái cá nhân, `user` cần đăng nhập, `admin` cần quyền admin.

### 2.1 Tài khoản (`/api/auth`)

| Method & path | Quyền | Mô tả |
|---|---|---|
| `POST /api/auth/register` | – | `{email, password, full_name}` → `{access_token, user}`. Mật khẩu ≥ 8 ký tự, có chữ và số. Tạo kèm hồ sơ rỗng |
| `POST /api/auth/login` | – | `{email, password}` → `{access_token, user}` |
| `GET /api/auth/demo-accounts` | – | 3 tài khoản demo (người học thật của bộ dữ liệu) và cờ cho phép đăng nhập nhanh |
| `POST /api/auth/demo-login` | – | `{user_id}`; chỉ khi `ENV=development` |
| `GET /api/auth/me` | user | Thông tin tài khoản |
| `PUT /api/auth/me` | user | `{full_name}` |
| `PUT /api/auth/me/password` | user | `{current_password, new_password}` → 204 |
| `POST /api/auth/logout` | user | Ghi log; client tự hủy token → 204 |

### 2.2 Người học (`/api/me`)

| Method & path | Quyền | Mô tả |
|---|---|---|
| `GET /api/me/profile` | user | Hồ sơ, Knowledge & Skills, độ hoàn thiện (mục 4) |
| `PUT /api/me/profile` | user | Cập nhật hồ sơ; tự dựng lại chunk và mã hóa vector của trường đã đổi |
| `GET /api/me/profile/representation` | user | Văn bản và vector BGE-M3 của từng chunk hồ sơ, các khóa gần nhất |
| `GET /api/me/courses?status=` | user | Lịch sử học; `status` ∈ `completed`, `not_learned`, bỏ trống = tất cả |
| `POST /api/me/courses` | user | `{course_id, status: "completed", rating?, interaction_date?}` → 201. Bản ghi đã có (kể cả `not_learned`) thì cập nhật, giữ ngày gốc nếu không gửi ngày |
| `PATCH /api/me/courses/{course_id}` | user | `{status?: "completed" \| "not_learned", rating?}` |
| `DELETE /api/me/courses/{course_id}` | user | Chỉ xóa được lượt học tạo trên web; lịch sử gốc trả `409 dataset_history` → 204 |
| `GET /api/me/saved` | user | Khóa đã lưu |
| `PUT /api/me/saved/{course_id}`, `DELETE /api/me/saved/{course_id}` | user | Lưu / bỏ lưu → 204 |
| `GET /api/me/activity?page=&page_size=&event=` | user | Nhật ký hoạt động, phân trang |
| `GET /api/me/dashboard` | user | Số liệu tổng hợp: số khóa đã học, kỹ năng đạt được, số khóa phù hợp |

### 2.3 Khóa học và danh mục

| Method & path | Quyền | Mô tả |
|---|---|---|
| `GET /api/courses?q=&domain=&subdomain=&specialization=&level=&series=&skill=&sort=&page=&page_size=` | tùy chọn | Danh sách có lọc (`specialization` = chuyên ngành / chương trình của khóa), sắp xếp (`popular`, `rating`, `enrollment`, `duration_asc`, `title`), phân trang (`page_size` ≤ 60). Không trả khóa bị ẩn. Có `q` (khớp tên, mô tả, kỹ năng, đối tác) thì khi `sort=popular` thứ tự là: khóa có `q` là **từ nguyên vẹn trong tên** → `q` nằm trong tên → chỉ khớp phần khác; trong mỗi nhóm, khóa mở đầu chuỗi / khóa đứng riêng trước, rồi theo số lượt học. `q` không ra kết quả thì tìm lại với từ gần nhất trong tên khóa (difflib, độ giống ≥ 0,8, từ ≥ 4 ký tự) và trả `corrected_q` (ví dụ `marketting` → `marketing`); không sửa được thì `corrected_q = null` |
| `GET /api/courses/facets` | – | Giá trị lọc: lĩnh vực; lĩnh vực con kèm lĩnh vực cha (`subdomains[].domain`); chuyên ngành kèm các lĩnh vực của nó (`specializations[].domains`); cấp độ, chuỗi, kỹ năng |
| `GET /api/courses/{course_id}` | tùy chọn | Chi tiết khóa: đủ 6 phần thông tin mô hình dùng (`title`, `skills`, `learning_objectives`, `required_skills`, `description`, đề cương). Đề cương: `modules` (Coursera, tách đúng `n_modules` / `n_lessons`) hoặc `syllabus_summary` (nguồn chỉ có tóm tắt + số bài, như Udemy). Kèm các khóa cùng chuỗi theo thứ tự (`series_courses`), khóa liền trước (`predecessor`), trạng thái của người dùng |
| `GET /api/meta/profile-options` | – | Gợi ý cho form hồ sơ: sở thích, ngành / nghề phổ biến, cấp độ |
| `GET /api/meta/taxonomy/cip?family=` | – | Mã CIP 2020 chọn được (2.143 mã 6 chữ số), lọc theo nhóm 2 chữ số |
| `GET /api/meta/taxonomy/cip/families` | – | Các nhóm CIP kèm số mã |
| `GET /api/meta/taxonomy/cip/search?q=&k=` | – | Ứng viên ngành cho chữ người học gõ |
| `GET /api/meta/taxonomy/cip/{code}` | – | Một mã CIP 2020 kèm định nghĩa đầy đủ (popover khi rê chuột vào thẻ ngành học); `definition_basis` ≠ null khi định nghĩa là văn bản bổ sung (mã "Other", chip *Suggested* – nêu nguồn, [TAXONOMY.md](TAXONOMY.md) §9); không có → 404 |
| `GET /api/meta/taxonomy/onet?major=` | – | Nghề O\*NET-SOC 2019 (1.016 nghề), lọc theo nhóm lớn |
| `GET /api/meta/taxonomy/soc-majors` | – | 23 nhóm nghề lớn SOC 2018 kèm số nghề |
| `GET /api/meta/taxonomy/onet/search?q=&k=` | – | Ứng viên nghề cho chữ người học gõ |
| `GET /api/meta/taxonomy/onet/{code}` | – | Một nghề O*NET-SOC 2019 kèm mô tả đầy đủ, không cắt 300 ký tự (popover thẻ mục tiêu nghề); `description_basis` ≠ null khi mô tả có phần bổ sung (hiện chỉ Web Developers); không có → 404 |

Cách tra cứu ngành / nghề: [TAXONOMY.md](TAXONOMY.md).

### 2.4 Gợi ý (`/api/recommendations`)

| Method & path | Quyền | Mô tả |
|---|---|---|
| `GET /api/recommendations?k=&mode=` | user | Top-k (`k` ≤ 50). `mode` ∈ `hybrid` (mặc định), `markov`, `lexical`, `semantic`. Lưu một bản ghi `recommendation_runs`. Tham số cũ `preset=lai_tat_ca` tương ứng `hybrid` |
| `GET /api/recommendations/compare?k=` | user | 4 chế độ cạnh nhau (`k` ≤ 20), số khóa trùng với Hybrid, bảng z của công thức λ. Không lưu |
| `GET /api/recommendations/presets` | – | 4 chế độ kèm kết quả val / test của phiên bản đang chạy |
| `GET /api/recommendations/runs` | user | Các lần gợi ý gần đây của tôi |

### 2.5 Quản trị (`/api/admin`)

| Method & path | Quyền | Mô tả |
|---|---|---|
| `GET /api/admin/users?q=&kind=web\|dataset&page=` | admin | Người dùng, kèm số lượt học |
| `POST /api/admin/users` | admin | `{full_name, email, password, role?}` → `201`. Tạo tài khoản web kèm hồ sơ trống. `409 email_taken` |
| `PATCH /api/admin/users/{user_id}` | admin | `{role?: "user" \| "admin", is_active?}` |
| `GET /api/admin/courses?q=&page=` | admin | Khóa học (cả khóa ẩn), kèm số lượt học và số lần được gợi ý |
| `PATCH /api/admin/courses/{course_id}` | admin | `{is_active}`: ẩn / hiện khóa học |
| `POST /api/admin/courses` | admin | `{title, description, level, skills[], required_skills[], learning_objectives?, content?, domains[], subdomains[], series?, series_order?, …}` → `201`, kèm `index {model_version, chunks, bm25_terms, vector_dim}`. Khóa được đánh chỉ mục BM25 + BGE-M3 ngay. `409 course_exists`, `409 series_order_taken`, `503 engine_reloading`, `503 model_unavailable` |
| `GET /api/admin/activity?kind=recommendations&page=` | admin | Nhật ký các lần gợi ý. `rank_ms`: thời gian xếp hạng, không gồm tạo câu Why (`null` ở lượt trước 25/12/2026); `latency_ms`: cả engine |
| `GET /api/admin/performance?limit=120` | admin | Trang *Performance*: thời gian từng bước của `limit` lần gợi ý gần nhất, p50 / p95, theo số khóa đã học, thời gian xử lý từng endpoint (3.000 request gần nhất, trong RAM), trạng thái engine / BGE-M3 / PostgreSQL |
| `POST /api/admin/performance/benchmark?repeats=5` | admin | Đo engine ngay lúc gọi: tài khoản trống, chỉ hồ sơ, người học thật có khoảng 1 / 5 / 10 / 30 khóa; mỗi kiểu chạy `repeats` lần (1–20), trả trung vị từng bước. Không ghi vào DB |

### 2.6 Hệ thống

| Method & path | Mô tả |
|---|---|
| `GET /api/health` | Trạng thái DB, engine (đã nạp / lỗi), bộ mã hóa |

## 3. Response của `GET /api/recommendations`

Ví dụ thật, rút gọn: người học `users.id = 1068`, `mode=hybrid`, `k=10`, phiên bản `hybrid-lambda-20261220-213451`.

```jsonc
{
  "mode": "hybrid",
  "n_candidates": 4110,            // khóa chưa học
  "n_history": 4,                  // khóa đã học
  "formula": {"mu": 50, "beta": 0.5, "lambda_max": 0.4, "n_u": 1090.75, "lambda": 0.3825},   // null ở chế độ khác
  "weights": {"markov": 0.3825, "semantic": 0.3088, "lexical": 0.3088},
  "rerank": {"apply_prereq": true, "prereq_min_coverage": 1.0, "n_known_skills": 44,
             "blocked": {"hidden": 0, "chain": 0, "skills": 3, "duplicate": 0}},
  "popularity_only": false,        // true: tài khoản không lịch sử, không hồ sơ → xếp theo số lượt học
  "has_profile": true, "profile_chunks": ["field", "interests", "career"],
  "timings": {"scoring_ms": 883, "fusion_ms": 3, "rerank_ms": 0.4, "explain_ms": 482, "total_ms": 1370},
  "experiment": {"model_version": "hybrid-lambda-20261220-213451", "test_ndcg10": 0.5548 /* … */},
  "run_id": 492,
  "items": [{
    "rank": 1, "position_before_rerank": 1, "score": 23.8905, "match_percentile": 100,
    "course": {"id": 48, "title": "Excel Skills for Business: Advanced" /* thẻ khóa học */},
    "display_value": {"kind": "score", "label": "điểm", "value": 23.8905, "text": "23.89"},
    "rerank_detail": {"score_rank": 1, "held_back": {}},
    "components": {
      "markov":   {"weight": 0.3825, "raw": 0.2518, "z": 56.97, "contribution": 21.788, "label": "Markov (order-1)", "group": "sequence"},
      "semantic": {"weight": 0.3088, "raw": -0.6215, "z": 2.40, "contribution": 0.741, "label": "BGE-M3 · 54 cells · XGBoost", "group": "semantic"},
      "lexical":  {"weight": 0.3088, "raw": 1.0452, "z": 4.41, "contribution": 1.362, "label": "BM25 · 54 cells · XGBoost", "group": "lexical"}
    },
    "summary": {"driver": "markov", "shares": {"markov": 0.912, "semantic": 0.031, "lexical": 0.057}},
    "why": [
      {"kind": "score", "label": "Xếp hạng",
       "text": "Điểm Hybrid = 23.89; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.", "evidence": {/* … */}},
      {"kind": "career", "label": "Mục tiêu nghề",
       "text": "Mục tiêu nghề “Data Scientists” (mô tả nghề O*NET): khá sát – kỹ năng đạt được của khóa gần mục tiêu nghề của bạn; từ khóa chung: …",
       // câu hồ sơ không chứa số; web vẽ thanh từ evidence.cosine (chế độ Lexical: evidence.bm25 / evidence.bm25_max)
       "evidence": {"profile_chunk": "career", "cosine": 0.705, "rank": 220, "n": 4110, "beat_percent": 94, "doc_chunk": "skills"}}
      /* field, interests, history, prereq, series … */
    ],
    "reasons": [
      {"component": "markov",
       "text": "Sau “Excel Skills for Business: Intermediate II”, 424/932 lượt học tiếp (45%) chọn khóa này – đứng thứ 1 trong 211 khóa được học tiếp",
       "evidence": {"from_id": 47, "transitions": 424, "out_transitions": 932, "probability": 0.4549,
                    "next_rank": 1, "n_next": 211, "recency_weight": 0.5, "n_u": 1090.75, "lambda": 0.3825}},
      {"component": "lexical",
       "text": "Từ khóa chung giữa nội dung chương trình của “Excel Skills for Business: Intermediate II” và nội dung chương trình của khóa này: formulas, excel, lookups, formatting",
       "evidence": {"family": "lexical", "side": "course", "query_chunk": "syllabus", "doc_chunk": "syllabus",
                    "aggregation": "tong", "shap": 0.8509, "importance": 0.2653, "bm25": 162.27, "from_id": 47}}
    ],
    "career_alignment": {"cosine": 0.669, "percentile": 97.1, "level": "High"},
    "skills_to_gain": [/* … */], "missing_prerequisite_skills": [], "level": "INTERMEDIATE",
    "context": {"next_in_series": false, "series": null, "n_history": 4}
  }]
}
```

| Trường | Ý nghĩa |
|---|---|
| `score` | Điểm của chế độ. Ở `hybrid` bằng tổng `components[*].contribution` |
| `components[c].z` | z-score của thành phần trên các khóa chưa học; `weight` = trọng số trong công thức; `contribution = weight × z` |
| `position_before_rerank`, `rerank_detail.score_rank` | Vị trí theo điểm trước khi lọc; `held_back` = số khóa điểm cao hơn bị loại, theo lý do |
| `display_value` | Con số hiện trên thẻ: điểm, hoặc số lượt học khi `popularity_only` |
| `why[]` | Các câu của panel *Why this course* ([WHY_THIS_COURSE.md](WHY_THIS_COURSE.md)) |
| `reasons[]` | Bằng chứng mức mô hình: Markov, các ô có SHAP dương lớn nhất, thuật ngữ chung BM25, cosine BGE-M3. `from_id` là id DB của khóa nguồn để giao diện liên kết |
| `career_alignment.level` | `High` / `Medium` / `Low` theo phân vị cosine của chunk nghề |

Các trường `ncf_available`, `cf_mode` còn trong response vì lý do tương thích; luôn là `false` / `"skipped"`.

## 4. Response của `GET /api/me/profile`

Ví dụ thật, rút gọn: người học `users.id = 1068`.

```jsonc
{
  "field_of_study": "Data Science, General",
  "interests": ["Data Analysis", "Business Essentials", "Math and Logic"],
  "career_goal": "Data Scientists",
  "taxonomy": {
    "field_cip": {"code": "30.7001", "title": "Data Science, General", "series_code": "30.70", "family_code": "30", "definition": "A program that focuses on …"},
    "career_onet": {"code": "15-2051.00", "title": "Data Scientists"},
    "field_input": "…", "field_match": "…", "field_state": "ok", "career_state": "ok"   // ok | empty
  },
  "knowledge": {
    "source": "courses.ky_nang_dat_duoc",
    "skills": [{"name": "Automation", "n_courses": 2, "completed": true,
                "courses": [{"id": 46, "title": "Excel Skills for Business: Intermediate I", "status": "completed"},
                            {"id": 47, "title": "Excel Skills for Business: Intermediate II", "status": "completed"}]}],
    "n_skills": 44, "n_learned_courses": 4, "n_courses_without_skills": 0
  },
  "profile_text": "Field of study: …. Interests: …. Career goal: ….",
  "has_vector": true, "vector_model": "BAAI/bge-m3", "vector_dim": 1024,
  "completeness": 100, "missing_fields": [], "n_history": 4
}
```

- `knowledge` chỉ đọc: tổng hợp từ kỹ năng đạt được của các khóa `completed`.
- `completeness` tính trên 4 mục: Field of Study, Interests, Career Goal, Completed Courses.
- `profile_text`, `has_vector`, `vector_*` tính khi đọc, không lưu.

**`PUT /api/me/profile`** nhận (từ 23/12/2026: nhiều ngành / nhiều mục tiêu nghề, tối đa 5 mỗi loại):

```jsonc
{ "fields":  [{ "code": "30.7001", "input": "data science", "match": "lexical" }, { "code": "11.0701" }],
  "careers": [{ "code": "15-2051.00", "input": "data scientist", "match": "semantic" }, { "code": "15-1252.00" }],
  "interests": ["Data Analysis", "Business Essentials"], "onboarding_completed": true }
```

- `fields` / `careers` là **danh sách đầy đủ**, thay cả danh sách đang lưu; phần tử đầu là ngành / nghề chính, `[]` xóa hết, mã trùng bị bỏ. Phần tử có thể chỉ gửi `text` (chữ khớp tất định).
- Không gửi `fields` / `careers` thì dùng dạng cũ, một giá trị:

```jsonc
{ "field_cip_code": "30.7001", "field_input": "data science", "field_match": "lexical",
  "career_onet_code": "15-2051.00", "career_soc_major": null, "career_input": "data scientist", "career_match": "semantic",
  "interests": ["Data Analysis", "Business Essentials"], "onboarding_completed": true }
```

- Response có thêm `fields_of_study`, `career_goals` (mọi lựa chọn), `taxonomy.fields`, `taxonomy.careers`, `taxonomy.max_choices`.

- Ngành và nghề **ràng buộc theo danh mục**. Gửi mã thì máy chủ tự đặt `field_of_study` / `career_goal` bằng tên chuẩn.
- Chỉ gửi chữ (`field_of_study`, `career_goal`) thì chữ phải khớp tất định; nếu không, trả `422 taxonomy_unresolved` kèm `details.candidates`.
- Mã ngoài danh mục cũng trả 422.
- `*_input` / `*_match` (`lexical`, `semantic`, `browse`) chỉ để ghi lại chữ đã gõ và cách người học chọn ra mã.
