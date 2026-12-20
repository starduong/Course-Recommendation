# Kiến trúc hệ thống

> **Cập nhật 07/12/2026.** Phần mô tả / số liệu về engine Baseline (*ensemble 'lai tat ca'*: BM25, BGE, User Profile,
> NCF, **Markov Order-1**, MostPop) và chức năng **Semantic Search** (trang `/search`) trong tài liệu này là **lịch sử**
> (Semantic Search đã gỡ khỏi ứng dụng). Ứng dụng hiện phục vụ
> **Công thức λ · Markov + BGE-M3 + BM25** (mục 3b, `BaoCao54_Final_can_bang.ipynb`), NCF là chế độ CF riêng (từ 13/12/2026, phiên bản `hybrid-lambda-20261213-125022`). Số liệu và mô tả engine bên dưới có thể thuộc phương pháp cũ.
> Xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) và [VECTOR_DB.md](VECTOR_DB.md).


> **Quy ước màu của sơ đồ** (dùng chung cho mọi tài liệu):
> - Xanh dương: Frontend.
> - Xanh lá: Backend.
> - Tím: AI / Recommendation.
> - Vàng: Database.
> - Xám: offline / script.
>
> Chữ luôn màu đậm trên nền pastel; đường nối màu xám trung tính; nhãn cạnh có nền trắng. Nhờ vậy sơ đồ đọc được ở cả Light Mode và Dark Mode (GitHub, VS Code).

## 1. Tổng quan

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "primaryColor": "#EEF2FF", "primaryTextColor": "#0F172A", "primaryBorderColor": "#64748B", "lineColor": "#64748B", "textColor": "#0F172A", "clusterBkg": "#F8FAFC", "clusterBorder": "#94A3B8", "edgeLabelBackground": "#FFFFFF", "titleColor": "#0F172A"}}}%%
flowchart LR
  subgraph FE["Frontend · React + TS (:5173)"]
    P[Pages] --> RQ[React Query] --> AX[axios + JWT]
  end
  AX -- "REST /api" --> R
  subgraph BE["Backend · FastAPI (:8000)"]
    R["Routes<br/>validate + phân quyền"] --> S["Services<br/>nghiệp vụ"]
    S --> RT["AIRuntime<br/>singleton"]
    S --> ORM[SQLAlchemy]
  end
  subgraph AI["recsys · AI Recommendation Engine"]
    RT --> ENC["TextEncoder<br/>BGE-M3"]
    S --> ENG["HybridEngine<br/>λ · Markov + BGE-M3 + BM25"]
    ENG --> ART[("artifacts/hybrid/&lt;version&gt;<br/>XGBoost · NCF (sha256)")]
  end
  subgraph DBS["Database"]
    DB[("PostgreSQL 17 + pgvector<br/>courserec · chunk vector · sparsevec")]
  end
  subgraph OFF["Offline · scripts/"]
    DF[("data_app_4k")] --> IM[import_data]
    IM --> BH["migrate_hybrid · build_hybrid<br/>extend_hybrid_catalog · publish_cf_kaggle"]
    MT[manual_rec_test]
  end
  ORM --> DB
  ENG --> DB
  BH --> ART
  BH --> DB
  MT --> DB

  classDef fe fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef be fill:#DCFCE7,stroke:#16A34A,color:#0F172A
  classDef ai fill:#EDE9FE,stroke:#7C3AED,color:#0F172A
  classDef db fill:#FEF3C7,stroke:#D97706,color:#0F172A
  classDef off fill:#F1F5F9,stroke:#64748B,color:#0F172A
  class P,RQ,AX fe
  class R,S,RT,ORM be
  class ENC,ENG,ART ai
  class DB,DF db
  class IM,BH,MT off
  style FE fill:#F8FAFC,stroke:#93C5FD,color:#0F172A
  style BE fill:#F8FAFC,stroke:#86EFAC,color:#0F172A
  style AI fill:#F8FAFC,stroke:#C4B5FD,color:#0F172A
  style OFF fill:#F8FAFC,stroke:#CBD5E1,color:#0F172A
  style DBS fill:#F8FAFC,stroke:#FCD34D,color:#0F172A
  linkStyle default stroke:#64748B,stroke-width:1.6px
```

- **`recsys/` độc lập với web và DB.**
  - Engine nhận một `UserContext` (lịch sử, vector User Profile, kỹ năng…) và trả về kết quả dạng dict.
  - Ba nơi dùng chung đúng một đoạn mã engine: API, script kiểm chứng notebook và unit test. Nhờ đó, kết quả trên web là kết quả của chính pipeline đã đánh giá.
- **Route không chứa logic gợi ý.** Route gọi `services/*`. Service lấy dữ liệu từ DB, gọi engine, lưu log và trả về.
- **Mô hình chỉ nạp một lần.**
  - `hybrid_runtime` (`app/services/hybrid_service.py`) nạp **phiên bản `is_active`** của mô hình lai khi server khởi động, trong một luồng nền:
    - từ DB: vector chunk BGE-M3, sparsevec BM25, từ điển, 54 ô `fusion_weights`;
    - từ `artifacts/hybrid/<version>`: XGBoost và NCF, kèm kiểm tra sha256.
  - Chunk hồ sơ được mã hóa bằng `recsys/hybrid/encoder.py`; `AIRuntime` chỉ giữ bộ mã hóa BGE-M3 cho tra cứu ngành / nghề gần nghĩa. Hai bộ dùng chung một mô hình trong tiến trình, và việc mã hóa được khóa (lock) để an toàn khi có nhiều luồng.

## 2. Các phương pháp Recommendation

Bảng dưới là tên hiển thị trên giao diện.

- Khóa nội bộ trong mã nguồn (cột cuối) giữ nguyên như notebook.
- Ý nghĩa các nhóm: **CF** = Collaborative Filtering, **CBF** = Content-Based Filtering, **Baseline** = phương pháp đối chứng.

| Method | Group | Trong hybrid mặc định | Trọng số | Khóa nội bộ / tên trong notebook |
|---|---|---|---|---|
| Markov Order-1 | CF | Có | 1.0 | `chuyen` / *Chuyen tiep* |
| NCF | CF | Có | 1.0 | `ncf` / *NCF* |
| BM25 | CBF | Có | 0.25 | `bm25` / *BM25* |
| TF-IDF | CBF | Không (trọng số 0) | 0 | – / *TF-IDF* |
| BGE | CBF | Có | 0.25 | `bge` / *BGE* |
| SBERT | CBF | Không (trọng số 0) | 0 | – / *SBERT* |
| MostPop | Baseline | Có | 0.25 | `pho_bien` / *Pho bien* |
| User Profile (BGE) | CBF | Có | 0.25 | `ho_so` / *Ho so* |
| Random | Baseline | Không (chỉ đối chứng) | – | – / *Ngau nhien* |

- Tên hiển thị nằm trong [`backend/recsys/config.py`](../backend/recsys/config.py), ở `COMPONENT_LABELS` và `COMPONENT_GROUP`.
- Kết quả test của cả 9 phương pháp được chép từ ô 17 của notebook vào [`recsys/presets.py`](../backend/recsys/presets.py) (`BENCHMARK`).
- Việc đổi nhãn **không** thay đổi trọng số hay cách tính. Test `test_display_labels_and_groups` kiểm tra điều này.

## 3. Luồng gợi ý cá nhân hóa

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#475569", "signalTextColor": "#0F172A", "labelBoxBkgColor": "#EDE9FE", "labelBoxBorderColor": "#7C3AED", "labelTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "activationBkgColor": "#EDE9FE", "activationBorderColor": "#7C3AED", "sequenceNumberColor": "#FFFFFF"}}}%%
sequenceDiagram
  participant U as Learner
  participant API as /api/recommendations
  participant PS as profile_service
  participant E as RecommenderEngine
  participant DB as PostgreSQL + pgvector
  rect rgb(248, 250, 252)
  U->>API: GET ?k=10
  API->>PS: build_context(user)
  PS->>DB: User Profile, interactions (status = completed)
  PS->>DB: Knowledge & Skills = ky_nang_dat_duoc của khóa đã học
  PS->>E: (nếu 3 trường hồ sơ đổi) mã hóa BGE-M3, lưu cột vector(1024)
  API->>E: recommend(ctx, weights)
  E->>E: 1. raw score 6 model
  E->>E: 2. z-score theo người (khóa chưa học)
  E->>E: 3. hybrid score = Σ w·z
  E->>E: 4. re-ranking: loại đã học / trùng / ẩn; chặn chuỗi + kỹ năng (thay thế); cấp độ thấp trước
  E->>E: 5. giải thích từ đóng góp w·z
  API->>DB: recommendation_runs + items
  API-->>U: Top-K + giải thích + timings
  end
```

| Bước | Cài đặt | Nguồn trong notebook |
|---|---|---|
| User Profile embedding | `profile_text()` tạo chuỗi "Field of study: …. Interests: …. Career goal: …." rồi mã hóa bằng BGE-M3, không dùng chỉ dẫn truy vấn | ô 8 |
| Lịch sử học | Chỉ các lượt có `status = completed`. Recency weight `w = 0.5^(số khóa lùi về trước)` | hàm `wmat` (`gan_day_1`) |
| Course embedding | BGE-M3 trên `van_ban`, 512 token đầu, chuẩn hóa L2 | ô 7 (`firstp`) |
| CBF | BM25 (`G = Q·Dᵀ`, k1 = 0.9, b = 1.0); BGE (Σ wⱼ·cos); User Profile (BGE) | ô 6, 7, 8 |
| CF | NCF (NeuMF), Markov Order-1 | ô 11, 12 |
| Baseline | MostPop = log(1 + số lượt học) | ô 11 |
| Ensemble | z-score theo người, cấu hình `lai tat ca` | ô 15 |
| Re-ranking | Loại khóa đã học (như notebook), khóa trùng, khóa bị ẩn; chặn khóa giữa chuỗi khi chưa học khóa liền trước và khóa chưa đủ kỹ năng đầu vào (có thay thế); ưu tiên cấp độ thấp – [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) | yêu cầu đề cương, 08/12/2026 |

**Khác biệt có chủ đích so với notebook.** Chỉ khác giao thức đánh giá, công thức giữ nguyên.

- Notebook huấn luyện NCF, Markov Order-1 và MostPop **theo từng quý**.
- Production dùng **toàn bộ** lượt học quan sát được (cùng siêu tham số).
- `verify_notebook_parity.py` tái tạo đúng giao thức theo quý cho Markov Order-1: test nDCG@10 = 0.6225, giống notebook.

**Xử lý thiếu tín hiệu.** Model không có tín hiệu cho một người học sẽ là hằng số, nên z = 0 (đúng như `zmat` của notebook).

| Tình huống | Model bằng 0 |
|---|---|
| Người mới chưa có lịch sử | BM25, BGE, Markov Order-1 |
| Người dùng ngoài dữ liệu huấn luyện NCF | NCF |
| Chưa khai báo hồ sơ | User Profile (BGE) |

## 4. User Profile và trạng thái học

| Phần | Nguồn dữ liệu | Dùng cho |
|---|---|---|
| **Field of Study, Interests, Career Goal** | Người dùng nhập (`learner_profiles`) | User Profile embedding (đúng 3 trường như notebook); Interests còn dùng cho nhãn "khớp sở thích" |
| **Knowledge & Skills** (chỉ đọc) | Hợp `ky_nang_dat_duoc` (cột `courses.skills_text`) của mọi khóa **đã học** | Hiển thị; loại kỹ năng đã có khỏi "Skills Acquired (new)"; kiểm tra prerequisite skills |
| **Completed Courses** | `interactions` | Lịch sử cho BM25 / BGE / Markov Order-1, loại khóa đã học |

**Cách tổng hợp Knowledge & Skills** (`profile_service.knowledge_skills`):

1. Lấy các khóa có lượt học `status = completed`.
2. Tách `ky_nang_dat_duoc` theo `;`.
3. Chuẩn hóa từng nhãn: giải mã HTML, gộp khoảng trắng, bỏ dấu câu thừa.
4. Gộp trùng không phân biệt hoa thường, giữ cách viết gặp nhiều nhất.
5. Đếm số khóa cung cấp mỗi kỹ năng.
6. Đếm riêng các khóa có `ky_nang_dat_duoc` null hoặc rỗng; các khóa này không sinh kỹ năng.

Hệ thống không còn nhận kỹ năng tự khai báo ("Current Skills"), trình độ học vấn, mục tiêu học tập hay Skills to Develop. Các cột DB tương ứng đã gỡ ngày 17/12/2026 (xem [DATABASE.md](DATABASE.md)).

**Trạng thái lượt học** (`interactions.status`):

| Giá trị | Nhãn UI | Được xem là "đã học"? |
|---|---|---|
| `completed` | Completed | Có – trạng thái “đã học” duy nhất (bỏ `in_progress` từ 20/12/2026, các lượt cũ đã gộp vào `completed`) |
| `not_learned` | Not Learned | **Không**. Bản ghi được giữ (không xóa lịch sử) nhưng bị loại khỏi lịch sử gợi ý, Knowledge & Skills, bộ lọc "Hide Completed Courses" và trạng thái trên thẻ khóa học |

Hằng số `LEARNED_STATUSES` nằm trong [`app/db/models.py`](../backend/app/db/models.py) và là nguồn duy nhất cho định nghĩa "đã học".

## 5. Giải thích gợi ý (Explainable Recommendation)

| Lý do | Công thức / nguồn |
|---|---|
| "x% người học A học tiếp ngay khóa này" (Markov Order-1) | `P[A, i]`, với A = argmaxⱼ wⱼ·P[j, i] |
| "Nội dung gần về ngữ nghĩa với A (cosine c)" (BGE) | `cos(E[A], E[i])` |
| "Chia sẻ nhiều thuật ngữ với A (BM25 s)" | `G_bm25[A, i]` |
| "Tương đồng với User Profile: cosine c (cao hơn p% khóa)" | `profile_vec · E[i]` và phân vị |
| "Người học tương tự thường chọn (NCF +z σ)" | z của NCF |
| "Được nhiều người học lựa chọn" (MostPop) | Số lượt học trong dữ liệu |
| Skills Acquired (new) | `ky_nang_dat_duoc` của khóa trừ Knowledge & Skills |
| Career Goal match | cosine(vector "Career goal: …", khóa) và phân vị: ≥ 80 là High, ≥ 50 là Medium |
| Prerequisite skills | `yeu_cau_dau_vao` chưa có trong Knowledge & Skills. Chỉ cảnh báo, không loại khóa |

- Chỉ hiển thị lý do của model có đóng góp dương.
- Đóng góp của mỗi thành phần = trọng số (λ_u, (1−λ_u)·β, (1−λ_u)·(1−β)) × z; tổng các đóng góp = điểm cuối ([WHY_THIS_COURSE.md](WHY_THIS_COURSE.md)).
- "Match" (0–100) là **percentile xếp hạng**, không phải xác suất.

- Tầng giải thích rule-based + AI (Gemini) đã gỡ ngày 07/12/2026; lời giải thích là bằng chứng của engine lai
  ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md), mục 3).

## 6. Semantic Search khác Recommendation

| | Semantic Search | Personalized Recommendation |
|---|---|---|
| Đầu vào | Một truy vấn ngôn ngữ tự nhiên (đa ngôn ngữ) | User Profile + lịch sử + hành vi cộng đồng |
| Điểm | cosine(BGE-M3(truy vấn), course vector), tính trong PostgreSQL bằng pgvector `<=>` | Σ w·z của 6 model (numpy) |
| Đối chứng | BM25 trên cùng truy vấn (chế độ "Compare") | Các chế độ của tab Compare |

## 7. Lưu trữ vector

> Cập nhật 17/12/2026, sau khi tối ưu lược đồ ([DATABASE.md](DATABASE.md), mục 6).

- Database là **PostgreSQL 17 + pgvector 0.8.7**. Vector đã chuẩn hóa L2 và lưu **theo chunk**:
  - `course_chunk_embeddings` (6 chunk khóa) và `learner_profile_chunk_embeddings` (3 chunk hồ sơ `field` / `career` / `interests`): BGE-M3, 1.024 chiều;
  - `course_chunk_lexical`: vector thưa BM25 (`sparsevec`) theo từng phiên bản mô hình.
- **Điểm gợi ý tính bằng NumPy trong bộ nhớ.** Engine nạp toàn bộ vector của phiên bản `is_active` một lần, vì z-score cần điểm của *mọi* khóa chưa học, và giữ đúng công thức notebook.
- **PostgreSQL chỉ dùng `<=>` cho danh mục:** gợi ý ngành / nghề gần nghĩa khi gõ, quét chính xác `cip_programs` / `onet_occupations` (vài nghìn dòng).
- **Không có chỉ mục HNSW / IVFFlat**, vì không truy vấn láng giềng gần nào chạy trên bảng vector chunk. Chỉ mục HNSW cũ (152 MB, 0 lượt dùng) đã gỡ ngày 17/12/2026.
- Bảng vector toàn văn `course_embeddings` (mục "khóa tương tự", giao diện không hiển thị), `app/db/vector_store.py` và các cột vector hồ sơ nguyên khối đã gỡ cùng ngày.
- Engine từ chối nạp nếu artifact XGBoost / NCF không khớp sha256 ghi trong `rec_model_versions.artifact_sha256`.

## 8. Bảo mật và vận hành

| Hạng mục | Cách làm |
|---|---|
| Mật khẩu | bcrypt (12 rounds) |
| Phiên đăng nhập | JWT HS256, hết hạn sau 8 giờ. Secret đặt trong `.env`, không commit |
| Phân quyền | `user` / `admin` |
| Validation | Pydantic. Lỗi trả về theo định dạng thống nhất `{error: {code, message, details}}` |
| Lỗi cơ sở dữ liệu | Mất DB trả `503 database_unavailable`; lỗi câu lệnh trả `500 database_error` |
| Mô hình không tải được | `503 model_unavailable`. Các chức năng không cần mã hóa vẫn chạy |
| Logging | stdout + `backend/logs/app.log`; header `X-Response-Time-ms` |
| Manual test | Biến `RECOMMENDATION_TEST_*` / `TEST_USER_n_*` chỉ chứa ID; backup ở `backend/backups/` (git-ignored). Xem [RECOMMENDATION_MANUAL_TEST.md](RECOMMENDATION_MANUAL_TEST.md) |
