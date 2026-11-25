# Dùng Gemini để sinh giải thích gợi ý: nhận xét và kế hoạch triển khai

> Phạm vi: phần "Vì sao khóa này được gợi ý" cho Top-5/10/20 trong CourseRec AI.
> Hiện trạng tham chiếu: `backend/recsys/engine.py` → `_explain()` (dòng 222–288), `frontend/src/components/Recommendation.tsx`.

---

## 0. Trạng thái triển khai (24/11/2026): ĐÃ TRIỂN KHAI

### Chọn model

| | Model | Lý do |
|---|---|---|
| Chính | **`gemini-3.5-flash-lite`** (stable) | Nhanh và rẻ nhất dòng Gemini 3.x, đủ cho việc diễn đạt lại. Gói miễn phí khoảng 10–15 RPM, ~500 request/ngày, cao nhất trong các model còn mở cho tài khoản mới. Một lô 5 khóa tốn khoảng 1,5k token vào và 0,6k token ra |
| Dự phòng | `gemini-3.1-flash-lite` | Quota tách riêng. Chỉ dùng khi model chính trả 429/503/504 hoặc timeout |
| Không chọn | `gemini-3.x-flash` | Gói miễn phí chỉ khoảng 20 request/ngày, không đủ cho Top-20 × nhiều lần tải |
| Không dùng được | `gemini-2.5-flash-lite` | API trả 404 "no longer available to new users" |

Cấu hình: `thinking_level="minimal"` (tắt suy luận, giảm độ trễ), `temperature=0.4`, structured output (`response_schema`), `max_output_tokens = 350·n + 200`. Lô 5 khóa, giới hạn tự đặt 10 RPM mỗi model (dưới quota). Quota thực tế thay đổi theo project, nên kiểm tra lại ở trang Rate limits của Google AI Studio. Mọi giá trị đều đổi được trong `backend/.env`.

> **Ghi chú vận hành:** API Gemini yêu cầu timeout mỗi lời gọi **≥ 10 s** (đặt nhỏ hơn sẽ bị 400 INVALID_ARGUMENT). Vì vậy "timeout cứng 6 s" ở mục 4.3 được thay bằng: request chờ tối đa `LLM_DEADLINE_S = 12 s`; quá hạn thì trả `pending`, lời gọi tiếp tục chạy nền và **tự ghi cache**, frontend hỏi lại tối đa 3 lần (2 s/lần) mà không phát sinh lời gọi mới. Khi đo ngày 24/11/2026: một lô 5 khóa thành công mất khoảng **3,4–4,2 s**. Cùng thời điểm đó Google nhiều lần trả 503/504 do quá tải ở cả hai model; khi ấy hệ thống trả câu mẫu như thiết kế.

### Thành phần đã làm

| Bước | File |
|---|---|
| Cấu hình (`LLM_*`, `GEMINI_*`; key dạng `SecretStr`) | `backend/app/core/config.py`, `backend/.env` |
| Engine: `reasons[].evidence` (số thô) + `context` (chuỗi khóa, số khóa đã học). **Không đổi điểm hay thứ hạng** | `backend/recsys/engine.py` |
| Migration chỉ thêm (backup và rollback): `recommendation_items.facts`, bảng `llm_explanations` | `backend/scripts/migrate_llm_explanations.py` |
| Dịch vụ LLM: facts ẩn danh, prompt, structured output, validator, rate limit, circuit breaker, model dự phòng, cache PostgreSQL, gộp request trùng (in-flight + 60 s) | `backend/app/services/llm_explainer.py` |
| API `GET /api/recommendations/{run_id}/explanations?ranks=`, `GET /api/recommendations/explanations/status` | `backend/app/api/routes/catalog.py`, `docs/API.md` |
| Frontend: câu mẫu hiện ngay, câu AI thay vào khi có; "Why this course" luôn giữ số liệu gốc; trang Insights có bước 7 so sánh câu mẫu và LLM | `frontend/src/hooks/useLlmExplanations.ts`, `components/Recommendation.tsx`, `pages/Recommendations.tsx`, `pages/Insights.tsx` |
| Vận hành và đánh giá: `status`, `warm`, `eval`, `purge` | `backend/scripts/llm_explanations.py` |
| Test: 21 test cho validator, facts, phân lô, pending, fallback, cache PostgreSQL + 1 test evidence của engine | `backend/tests/test_llm_explainer.py`, `tests/test_recsys.py` |

### Bộ kiểm tra độ trung thực (validator) loại câu khi có
`number_mismatch` (số không có trong dữ kiện), `unknown_quoted_name`, `foreign_course_title` (nhắc khóa khác; phân biệt được "…Intermediate II" với "…Intermediate I"), `banned_term` (cosine, BM25, NCF…), `structure:*` (rỗng, quá dài, **câu bị cụt**), `missing_in_output`.

### Lệnh thường dùng
```powershell
cd app\backend
.venv\Scripts\python -m scripts.migrate_llm_explanations status        # apply | rollback
.venv\Scripts\python -m scripts.llm_explanations warm --k 20           # trước buổi demo/bảo vệ
.venv\Scripts\python -m scripts.llm_explanations eval --n 20 --md ..\docs\LLM_EXPLANATION_EVAL.md
.venv\Scripts\python -m scripts.llm_explanations status
```
Tắt hoàn toàn: `LLM_EXPLAIN_ENABLED=false`. App quay về câu mẫu, không có lời gọi mạng nào.

---

## 1. Hiện trạng

`_explain()` tạo `reasons[]` bằng **câu mẫu cố định + chèn số**, mỗi thành phần ensemble một câu:

| Thành phần | Câu mẫu hiện tại |
|---|---|
| `chuyen` (Markov) | `{p}% người học "{A}" học tiếp ngay khóa này` |
| `ncf` | `Những người học có lịch sử tương tự bạn thường chọn khóa này (NCF cao hơn trung bình {z} độ lệch chuẩn)` |
| `bge` | `Nội dung gần về ngữ nghĩa với khóa bạn đã học "{A}" (cosine {sim})` |
| `bm25` | `Chia sẻ nhiều thuật ngữ chuyên môn với "{A}" (BM25 {sc})` |
| `ho_so` | `Tương đồng ngữ nghĩa với User Profile của bạn: cosine {x} (cao hơn {pct}% khóa học)` |
| `pho_bien` | `Được nhiều người học lựa chọn ({n} người trong dữ liệu)` |

Ngoài `reasons`, mỗi item còn có `skills_to_gain`, `interests_matched`, `missing_prerequisite_skills`, `career_alignment`, `profile_percentile`, `match_percentile`, `components` (weight, z, contribution).

**Điểm mạnh:** chính xác 100% (số lấy thẳng từ engine), tạo trong vài ms, tái lập được, dễ bảo vệ khi trình bày đồ án.

**Điểm yếu:**
- Cứng, lặp: Top-10 có thể có 10 câu "Nội dung gần về ngữ nghĩa với…" giống nhau.
- Dùng thuật ngữ kỹ thuật (cosine, BM25, độ lệch chuẩn) mà người học phổ thông không hiểu.
- Các lý do rời rạc, không nối với nhau thành một mạch (ví dụ: "bạn vừa học A → 38% người học A học tiếp khóa này → nó còn bổ sung kỹ năng X, Y mà bạn chưa có → phù hợp mục tiêu Data Analyst").
- Không phân biệt giọng điệu theo trường hợp (người học mới, chuỗi khóa học, thiếu kỹ năng tiên quyết…).

---

## 2. Nhận xét kế hoạch "đưa số cho Gemini, Gemini viết lời giải thích"

### Kết luận: **Nên làm, với điều kiện LLM chỉ đóng vai "người diễn đạt lại", không phải "người giải thích".**

Engine vẫn là nguồn sự thật duy nhất: nó tính ra *vì sao* (các thành phần, đóng góp, bằng chứng). Gemini chỉ được biến các dữ kiện có cấu trúc đó thành câu văn tự nhiên. Cách làm này có tên trong tài liệu nghiên cứu là *post-hoc natural language explanation from structured evidence* (hoặc *data-to-text*). Nó vừa giữ được tính trung thực, vừa cải thiện trải nghiệm, và là một điểm cộng rõ ràng cho đồ án.

### Lợi ích
1. Câu văn tự nhiên, đa dạng, dễ hiểu với người không chuyên.
2. Gộp nhiều tín hiệu thành một đoạn có mạch lạc, có thứ tự ưu tiên theo `contribution`.
3. Diễn giải theo ngữ cảnh: chuỗi khóa học, người học mới (cold start), thiếu kỹ năng tiên quyết, khớp mục tiêu nghề nghiệp.
4. Thêm được một mục đánh giá trong luận văn (độ trung thực, độ trễ, khảo sát người dùng).

### Rủi ro và cách xử lý

| Rủi ro | Mức độ | Cách xử lý |
|---|---|---|
| **Bịa số / bịa lý do** (hallucination): LLM viết "45%" trong khi dữ liệu là 38.2%, hoặc tự thêm lý do không có | Cao | Chỉ gửi dữ kiện đã tính sẵn; ép output theo JSON schema; **kiểm tra lại mọi con số và tên khóa trong output**; sai thì dùng lại câu mẫu |
| **Độ trễ**: 1 lần gọi mất 1–5 s, gọi tuần tự 20 lần mất cả phút | Cao | Không chặn danh sách gợi ý (tải bất đồng bộ), gộp nhiều khóa vào một lần gọi, gọi song song, cache, timeout cứng (xem mục 4) |
| **Phụ thuộc dịch vụ ngoài**: mất mạng, hết quota, API key lỗi ngay lúc demo | Trung bình | Luôn có câu mẫu làm fallback; dùng circuit breaker; bật/tắt bằng cờ trong `.env`; làm nóng cache trước buổi bảo vệ |
| **Không tái lập được** (mỗi lần gọi ra câu khác) | Trung bình | `temperature` thấp; cache theo hash dữ kiện nên cùng dữ kiện thì ra cùng câu; lưu lại câu đã sinh vào DB |
| **Quyền riêng tư**: gửi hồ sơ người học sang Google | Trung bình | Chỉ gửi những gì cần (tên khóa, kỹ năng, số liệu, mục tiêu nghề nghiệp đã rút gọn); **không** gửi email, họ tên, user id; ghi rõ trong luận văn |
| **Chi phí / rate limit** của gói miễn phí | Thấp–Trung bình | Gộp lời gọi và cache làm số lần gọi giảm mạnh; tải lười (lazy) cho Top-10/20 |
| **Mâu thuẫn với quy tắc của đề tài** (không đổi phương pháp, không làm giả điểm) | Thấp | LLM không động vào điểm số hay thứ hạng; chỉ là một tầng trình bày tách biệt, có thể tắt |

### Điều **không** nên làm
- Không đưa toàn bộ vector, ma trận hay dữ liệu thô cho LLM rồi bảo nó "tự tìm lý do". Làm vậy chậm, tốn, và dễ bịa.
- Không để LLM quyết định khóa nào nằm trong Top-K hay xếp lại thứ hạng.
- Không bỏ câu mẫu. Câu mẫu vẫn cần cho fallback, cho trang Technical Demo và cho tính minh bạch.
- Không gọi LLM đồng bộ trong `GET /recommendations`, vì sẽ làm chậm cả trang.

---

## 3. Kiến trúc đề xuất

```
GET /recommendations (như cũ, ~vài chục ms)
   └─ engine.recommend() → items[] + reasons[] (câu mẫu) + facts có cấu trúc
   └─ lưu RecommendationRun (như cũ) → trả run_id
                │
Frontend hiển thị NGAY danh sách + câu mẫu (skeleton nhẹ "Đang viết giải thích…")
                │
GET /recommendations/{run_id}/explanations?ranks=1-5   (bất đồng bộ, song song)
   └─ llm_explainer:
        1. dựng facts cho từng item (đã có sẵn trong run)
        2. tra cache (bảng llm_explanations, key = hash(facts + prompt_version + model))
        3. phần chưa có trong cache → chia lô 5 khóa/lô → gọi Gemini song song (asyncio.gather)
        4. validate (số, tên khóa, độ dài, JSON) → đạt: lưu cache; không đạt: fallback câu mẫu
   └─ trả {rank: {summary, bullets[], source: "llm"|"template"|"cache"}}
                │
Frontend thay câu mẫu bằng câu LLM (fade-in); giữ nút "Xem số liệu gốc"
```

### 3.1 Bổ sung "facts" có cấu trúc trong engine (không đổi điểm số)

Hiện `reasons[].text` là chuỗi đã định dạng sẵn. Nên thêm trường `evidence` chứa số thô để LLM nhận dữ kiện, không phải nhận câu văn:

```python
reasons.append({"component": "chuyen", "contribution": ..., "text": "...",   # giữ nguyên
                "evidence": {"from_course": self.cat[j].title, "transition_pct": round(p * 100, 1)}})
```

Gợi ý `evidence` cho từng thành phần:

| Thành phần | evidence |
|---|---|
| `chuyen` | `from_course`, `transition_pct` |
| `ncf` | `z` (để LLM diễn đạt định tính: "cao hơn hẳn", không cần in số) |
| `bge` | `similar_to`, `cosine`, `level` (cao/khá/vừa, tính theo ngưỡng hoặc percentile) |
| `bm25` | `similar_to`, `score_level` |
| `ho_so` | `cosine`, `percentile` |
| `pho_bien` | `learners` |

Ngoài ra nên thêm các cờ ngữ cảnh: `is_next_in_series` (cùng `series`, `series_order = max đã học + 1`), `cold_start`, `career_level`, `n_history`.

> Chỉ là thêm dữ liệu vào output giải thích. Không đổi `ensemble`, trọng số hay thứ hạng nên vẫn tuân thủ quy tắc của notebook.

### 3.2 Payload gửi Gemini (ví dụ một lô)

```json
{
  "learner": {"n_history": 6, "cold_start": false,
              "career_goal": "Data Analyst", "interests": ["Data Science", "Business"]},
  "items": [
    {"rank": 1, "title": "Data Visualization with Python",
     "match_percentile": 99.4,
     "signals": [
       {"type": "transition", "from_course": "Python for Data Science", "transition_pct": 38.2, "weight_rank": 1},
       {"type": "content_similar", "similar_to": "Python for Data Science", "level": "cao", "weight_rank": 2},
       {"type": "profile_match", "percentile": 92, "weight_rank": 3}
     ],
     "skills_to_gain": ["Matplotlib", "Seaborn", "Dashboard Design"],
     "interests_matched": ["Data Science"],
     "missing_prerequisite_skills": [],
     "career_level": "Cao",
     "is_next_in_series": false}
  ]
}
```

Lưu ý: chỉ gửi **số đã làm tròn đúng như sẽ hiển thị** (38.2, không phải 0.38217). Làm vậy thì bước kiểm tra ở mục 3.4 mới so khớp được.

### 3.3 Prompt (system instruction) và output schema

```
Bạn là trợ lý giải thích gợi ý khóa học. Viết tiếng Việt, giọng thân thiện, ngắn gọn.
QUY TẮC BẮT BUỘC:
1. Chỉ dùng dữ kiện trong JSON đầu vào. Không thêm lý do, số liệu hay tên khóa học nào khác.
2. Mọi con số phải giữ NGUYÊN như đầu vào (không làm tròn lại, không quy đổi).
3. Trình bày lý do theo thứ tự weight_rank (quan trọng nhất trước).
4. Không dùng thuật ngữ kỹ thuật: cosine, BM25, z-score, NCF, embedding, vector.
5. summary: 1 câu, tối đa 30 từ. bullets: 2–3 ý, mỗi ý tối đa 25 từ.
6. Nếu missing_prerequisite_skills không rỗng: thêm 1 bullet nhắc nhẹ cần chuẩn bị các kỹ năng đó.
7. Các khóa trong cùng lô phải có cách mở đầu khác nhau, tránh lặp cấu trúc câu.
```

Output schema (truyền qua `response_schema`, `response_mime_type="application/json"`):

```json
{"items": [{"rank": 1, "summary": "string", "bullets": ["string"]}]}
```

Có schema thì không cần parse văn bản tự do, và output luôn đúng định dạng.

### 3.4 Bộ kiểm tra độ trung thực (validator) — phần quan trọng nhất

Với mỗi item trả về:
1. **Số:** trích mọi con số trong `summary` và `bullets` bằng regex (`\d+(?:[.,]\d+)?`), chuẩn hóa dấu phẩy/chấm. Mỗi số phải có trong tập số của facts của item đó (cho phép sai lệch ±0.05; bỏ qua các số nhỏ như 1–3 khi chúng là số đếm "2 kỹ năng"). Có số lạ → **loại**.
2. **Tên khóa:** mọi chuỗi trong ngoặc kép hoặc khớp tên khóa trong catalog phải thuộc `{title, from_course, similar_to}` của item đó.
3. **Thuật ngữ cấm:** có `cosine|bm25|z-score|ncf|embedding|vector` → loại.
4. **Độ dài, số bullet, rank** khớp đầu vào.
5. Item bị loại thì dùng câu mẫu cho item đó (`source: "template"`) và ghi log để thống kê.

Tỉ lệ item qua validator chính là chỉ số **faithfulness rate** để đưa vào luận văn.

---

## 4. Ngân sách thời gian (latency) — đảm bảo không chờ lâu

### 4.1 Nguyên tắc
1. **Không bao giờ chặn danh sách gợi ý.** `GET /recommendations` giữ nguyên tốc độ hiện tại. Người dùng thấy danh sách và câu mẫu ngay, câu LLM hiện sau.
2. **Gộp lô:** 1 lời gọi cho 5 khóa thay vì 5 lời gọi. Prompt hệ thống chỉ gửi một lần và giọng văn giữa các khóa nhất quán.
3. **Song song:** Top-10 = 2 lô, Top-20 = 4 lô, gọi bằng `asyncio.gather`. Thời gian tổng xấp xỉ thời gian của lô chậm nhất, không phải tổng các lô.
4. **Ưu tiên phần nhìn thấy:** card chỉ hiển thị 2 lý do đầu. Lô Top-1..5 gọi ngay; các lô sau gọi ngay sau đó (prefetch) hoặc khi người dùng cuộn tới hay bấm "Why this course" (lazy).
5. **Cache:** cùng người học, cùng khóa, cùng dữ kiện thì không gọi lại. Lần tải trang thứ hai gần như tức thì.
6. **Timeout cứng và fallback:** quá hạn thì giữ câu mẫu, không để spinner quay mãi.

### 4.2 Cấu hình model để giảm độ trễ
- Dùng **dòng Flash-Lite hoặc Flash** của Gemini (nhanh, rẻ, đủ cho việc diễn đạt lại). Kiểm tra tên model hiện hành trên trang Google AI for Developers trước khi chọn, rồi đặt trong `.env` để đổi được mà không sửa code.
- **Tắt hoặc đặt thấp "thinking"** (`thinking_budget=0` hoặc mức thấp nhất model cho phép). Đây là yếu tố ảnh hưởng độ trễ lớn nhất ở các model Gemini đời mới.
- `temperature` khoảng 0.3–0.5, `max_output_tokens` khoảng 1200 cho 5 khóa.
- Dùng client async (`client.aio.models.generate_content`) của SDK `google-genai`.

### 4.3 Mục tiêu đo đạc (SLO đề xuất)

| Chỉ số | Mục tiêu |
|---|---|
| Danh sách gợi ý hiển thị (không đổi) | < 300 ms như hiện tại |
| Giải thích LLM Top-5, cache miss, p50 | ≤ 2 s |
| Giải thích LLM Top-5, cache miss, p95 | ≤ 4 s |
| Top-20 đầy đủ (4 lô song song), p95 | ≤ 5 s |
| Cache hit | < 50 ms |
| Timeout cứng mỗi lô | 6 s, sau đó fallback câu mẫu |
| Circuit breaker | 3 lỗi liên tiếp thì tắt LLM 60 s, chỉ dùng câu mẫu |

Ghi `llm_ms`, `cache_hit`, `validator_pass`, `fallback_reason` vào log hoặc bảng để báo cáo p50/p95 thực tế. Có thể thêm `llm_explain_ms` vào `timings` hiển thị trên trang Insights.

### 4.4 (Tùy chọn) Streaming
Nếu muốn hiện từng khóa ngay khi viết xong, dùng **SSE** (`StreamingResponse` của FastAPI): mỗi lô xong thì đẩy một event. Cách này làm tăng độ phức tạp. Với Top-5 trong khoảng 2 s thì chưa cần; chỉ nên làm nếu Top-20 bị chậm rõ.

---

## 5. Kế hoạch triển khai theo giai đoạn

### Giai đoạn 0 — Chuẩn bị (0.5 ngày)
- Lấy API key Gemini, thêm vào `backend/.env`:
  ```
  LLM_EXPLAIN_ENABLED=true
  GEMINI_API_KEY=...
  GEMINI_MODEL=<tên model Flash/Flash-Lite hiện hành>
  LLM_TIMEOUT_S=6
  LLM_BATCH_SIZE=5
  LLM_PROMPT_VERSION=v1
  ```
- Thêm các trường tương ứng vào `Settings` (`backend/app/core/config.py`); thêm `google-genai` vào `requirements.txt`.
- **Không commit API key.** Kiểm tra `.env` đã nằm trong `.gitignore`.

### Giai đoạn 1 — Dữ kiện có cấu trúc (0.5–1 ngày)
- `engine._explain()`: thêm `evidence` cho mỗi reason và `context_flags` cho mỗi item (mục 3.1). Giữ nguyên `text`.
- Cập nhật `tests/test_recsys.py`: kiểm tra `evidence` khớp với số trong `text`.

### Giai đoạn 2 — Dịch vụ LLM (1–2 ngày)
- `backend/app/services/llm_explainer.py`:
  - `build_facts(item, ctx)` sinh payload rút gọn, ẩn danh (mục 3.2).
  - `explain_batch(items)` gọi Gemini async, structured output, timeout.
  - `validate(item_out, facts)` (mục 3.4).
  - Cache, circuit breaker, fallback.
- Bảng mới `llm_explanations` (nhớ backup DB và viết script rollback như quy ước hiện tại):
  ```
  id, cache_key (unique, sha256), course_id, user_id, prompt_version, model,
  summary, bullets (json), validator_pass, latency_ms, created_at
  ```
  `cache_key = sha256(json(facts, sort_keys) + prompt_version + model)`. Dữ kiện đổi (người học học thêm khóa) thì key đổi theo, nên không cần TTL phức tạp; có thể dọn bản ghi cũ hơn 30 ngày.

### Giai đoạn 3 — API (0.5 ngày)
- `GET /recommendations/{run_id}/explanations?ranks=1-5` trong `catalog.py`.
  - Kiểm tra run thuộc user hiện tại.
  - Tính lại facts từ run: engine chạy rất nhanh nên có thể gọi lại `recommend` với cùng preset, hoặc lưu facts JSON vào `RecommendationItem` khi tạo run (đơn giản và chắc chắn khớp hơn, **khuyến nghị**).
- `GET /recommendations` giữ nguyên, chỉ thêm `llm_explain_enabled` để frontend biết có nên gọi tiếp không.

### Giai đoạn 4 — Frontend (1 ngày)
- `types/index.ts`: thêm `LlmExplanation { summary, bullets, source }`.
- Sau khi có `run_id`, gọi explanations cho lô 1..5 ngay, các lô sau prefetch hoặc lazy.
- `RecommendationCard`:
  - Ban đầu hiển thị câu mẫu như hiện nay, kèm shimmer nhỏ "✨ Đang viết giải thích…".
  - Khi có kết quả: hiển thị `summary` (in đậm nhẹ) và `bullets` thay cho 2 reason đầu, fade-in.
  - Nhãn nhỏ "Giải thích bởi AI · dựa trên số liệu hệ thống".
  - Trong phần mở rộng "Why this course": **luôn giữ** các reason gốc có số liệu (ContributionBars, Metric), để người xem đối chiếu được.
  - Lỗi hoặc timeout: giữ nguyên câu mẫu, không hiện thông báo lỗi.
- Trang Insights/Technical Demo: hiển thị song song "Câu mẫu" và "LLM", cùng `validator_pass` và `llm_ms`.

### Giai đoạn 5 — Đánh giá cho luận văn (1–2 ngày)
1. **Faithfulness:** chạy offline cho khoảng 100 người học × Top-10, báo cáo % item qua validator và phân loại lỗi (số lạ, tên lạ, thuật ngữ cấm).
2. **Latency:** p50/p95 theo kích thước lô (1, 5, 10) và cache hit/miss. Từ số liệu này chọn `LLM_BATCH_SIZE` có cơ sở.
3. **Chất lượng cảm nhận:** khảo sát nhỏ (10–20 người), mỗi người xem cặp giải thích câu mẫu và LLM (ẩn nguồn, đảo thứ tự), chấm Likert 1–5 về *dễ hiểu*, *tự nhiên*, *tin tưởng*, *hữu ích*.
4. **Kiểm tra thủ công:** đọc khoảng 30 mẫu, đối chiếu với `components` để phát hiện lỗi "đúng số nhưng sai ý" (ví dụ nói lý do phụ như lý do chính).
5. Nêu rõ trong luận văn: LLM không ảnh hưởng nDCG/HR/MRR vì chỉ thuộc tầng trình bày.

**Tổng ước lượng: khoảng 5–7 ngày công.**

---

## 6. Phương án thay thế (nếu không muốn phụ thuộc API ngoài)

| Phương án | Ưu | Nhược |
|---|---|---|
| **A. Câu mẫu nâng cấp**: 3–5 biến thể mỗi lý do, chọn theo hash(course, user); câu nối theo ngữ cảnh; diễn đạt định tính ("rất gần", "khá gần") thay cho cosine | 0 ms, 0 đồng, chính xác tuyệt đối, chạy offline | Vẫn có cảm giác "máy viết", tốn công viết mẫu |
| **B. Gemini làm tầng diễn đạt (đề xuất ở trên)** | Tự nhiên nhất, linh hoạt theo từng trường hợp | Cần mạng/API key, cần validator |
| **C. LLM chạy local** (Qwen/Llama nhỏ qua Ollama) | Không gửi dữ liệu ra ngoài | Trên CPU rất chậm (hàng chục giây cho Top-5), tiếng Việt kém hơn |
| **D. Sinh trước (precompute) offline** cho người học demo | Lúc demo không cần mạng, tức thì | Không áp dụng cho người dùng mới hoặc khi hồ sơ thay đổi |

**Khuyến nghị cuối cùng: B + A làm fallback + D để làm nóng cache trước buổi bảo vệ.**
- Làm A ở mức tối thiểu (bỏ thuật ngữ kỹ thuật khỏi câu mẫu hiển thị cho người học) để fallback cũng dễ đọc.
- Trước demo, chạy script sinh sẵn giải thích cho 3 tài khoản test và các tài khoản sẽ trình diễn, để cache hit 100% và không phụ thuộc mạng lúc bảo vệ.

---

## 7. Checklist chấp nhận

- [ ] `GET /recommendations` không chậm hơn hiện tại (so `total_ms` trước và sau).
- [ ] Tắt `LLM_EXPLAIN_ENABLED` hoặc rút mạng thì app vẫn chạy bình thường bằng câu mẫu.
- [ ] Không có số hoặc tên khóa nào trong câu LLM nằm ngoài facts (validator + test).
- [ ] Top-5 cache miss p95 ≤ 4 s; cache hit < 50 ms.
- [ ] Không gửi email, họ tên, id người dùng sang Gemini.
- [ ] API key chỉ nằm trong `.env`, không có trong mã nguồn hay git.
- [ ] Trang Technical Demo cho phép so sánh câu mẫu và LLM, kèm số liệu gốc.
- [ ] Có bảng số liệu faithfulness, latency và khảo sát đưa vào luận văn.
