# Kiến trúc hệ thống

> **Cập nhật 07/12/2026.** Phần mô tả / số liệu về engine Baseline (*ensemble 'lai tat ca'*: BM25, BGE, User Profile,
> NCF, **Markov Order-1**, MostPop) và chức năng **Semantic Search** (trang `/search`) trong tài liệu này là **lịch sử**
> (Semantic Search đã gỡ khỏi ứng dụng). Ứng dụng hiện phục vụ
> **Lai CombSUM · CF (ItemKNN, BPR-MF, NCF) + từ vựng + ngữ nghĩa** – thuật toán Markov đã **gỡ khỏi ứng dụng**.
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
    RT --> ENG[RecommenderEngine]
    ENG --> ART[("artifacts<br/>E · G_bm25 · P · pop · NCF")]
  end
  subgraph DBS["Database"]
    DB[("PostgreSQL 17 + pgvector<br/>courserec")]
  end
  subgraph OFF["Offline · scripts/"]
    DF[("data_Final")] --> BA[build_artifacts]
    DF --> IM[import_data]
    VP[verify_notebook_parity]
    MT[manual_rec_test]
  end
  ORM --> DB
  BA --> ART
  IM --> DB
  ART --> VP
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
  class BA,IM,VP,MT off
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
  - `AIRuntime` nạp artifacts và BGE-M3 trong một luồng nền khi server khởi động.
  - Việc mã hóa được khóa (lock) để an toàn khi có nhiều luồng.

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
- Kết quả test của cả 9 phương pháp được chép từ ô 17 của notebook vào [`recsys/presets.py`](../backend/recsys/presets.py) (`BENCHMARK`). Bảng này hiển thị ở cuối trang **Technical Demo**.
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
  PS->>DB: User Profile, interactions (status in_progress / completed)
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
| Lịch sử học | Chỉ các lượt có `status ∈ {in_progress, completed}`. Recency weight `w = 0.5^(số khóa lùi về trước)` | hàm `wmat` (`gan_day_1`) |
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

1. Lấy các khóa có lượt học `status ∈ {in_progress, completed}`.
2. Tách `ky_nang_dat_duoc` theo `;`.
3. Chuẩn hóa từng nhãn: giải mã HTML, gộp khoảng trắng, bỏ dấu câu thừa.
4. Gộp trùng không phân biệt hoa thường, giữ cách viết gặp nhiều nhất.
5. Đếm số khóa cung cấp mỗi kỹ năng.
6. Đếm riêng các khóa có `ky_nang_dat_duoc` null hoặc rỗng; các khóa này không sinh kỹ năng.

Hệ thống không còn nhận kỹ năng tự khai báo ("Current Skills"), trình độ học vấn, mục tiêu học tập hay Skills to Develop. Cột DB vẫn được giữ (xem [DATABASE.md](DATABASE.md)).

**Trạng thái lượt học** (`interactions.status`):

| Giá trị | Nhãn UI | Được xem là "đã học"? |
|---|---|---|
| `completed` | Completed | Có |
| `in_progress` | In Progress | Có |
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
- Đóng góp của mỗi mô hình là z-score của nó (CombSUM, trọng số 1); điểm cuối = z(Σ z).
- "Match" (0–100) là **percentile xếp hạng**, không phải xác suất.

- Tầng giải thích rule-based + AI (Gemini) đã gỡ ngày 07/12/2026; lời giải thích là bằng chứng của engine lai
  ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md), mục 3).

## 6. Semantic Search khác Recommendation

| | Semantic Search | Personalized Recommendation |
|---|---|---|
| Đầu vào | Một truy vấn ngôn ngữ tự nhiên (đa ngôn ngữ) | User Profile + lịch sử + hành vi cộng đồng |
| Điểm | cosine(BGE-M3(truy vấn), course vector), tính trong PostgreSQL bằng pgvector `<=>` | Σ w·z của 6 model (numpy) |
| Đối chứng | BM25 trên cùng truy vấn (chế độ "Compare") | Các cấu hình hybrid khác của notebook (trang Technical Demo) |

## 7. Lưu trữ vector

- Database là **PostgreSQL 17 + pgvector 0.8.7**. Mọi vector (embedding khóa học, User Profile, Career Goal) lưu bằng kiểu `vector(1024)`, đã chuẩn hóa L2:
  - `course_embeddings.vector`;
  - `learner_profiles.profile_vector`, `learner_profiles.career_vector`.
- **Truy hồi vector chạy trong PostgreSQL** bằng toán tử cosine `<=>` của pgvector ([`app/db/vector_store.py`](../backend/app/db/vector_store.py)): `similarity = 1 − (vector <=> q)`. Ba nơi dùng:
  - Semantic Search (kèm bộ lọc level / domain / khóa đã học viết bằng SQL);
  - "Nearest courses" của User Profile;
  - Similar Courses ở trang chi tiết khóa.
- Tìm kiếm là **exact** (quét 4.014 vector, vài ms), cho Top-K giống hệt `E · q`. Hệ thống không tạo chỉ mục HNSW / IVFFlat, vì với vài nghìn dòng quét chính xác vẫn nhanh mà chỉ mục có thể làm lệch Top-K. Khi catalog lớn có thể thêm `CREATE INDEX … USING hnsw (vector vector_cosine_ops)`.
- **Ensemble gợi ý vẫn tính bằng numpy** trên ma trận artifacts: z-score cần điểm của *mọi* khóa chưa học, và giữ đúng công thức notebook.
  - Ma trận `E` của engine và cột `course_embeddings.vector` phải trùng nhau: test `test_pgvector_vectors_and_search_match_numpy` kiểm tra max |Δ| = 0.
  - Admin → System cũng hiển thị kết quả kiểm tra này.
- Engine từ chối nạp nếu artifacts bị thay đổi (`test_artifact_tamper_detected`).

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
