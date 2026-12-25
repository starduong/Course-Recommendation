# "Why this course": giải thích vì sao một khóa được gợi ý

> **Nhánh `catalog-278`:** các ví dụ số và số đo trong tài liệu này được đo trên bản **4.114 khóa** (nhánh `main`,
> công thức λ có trần λmax = 0,4). Cách tính không đổi; trên bản 278 khóa (λmax = 0,55, μ = 100, điểm là z chuẩn hóa về
> (−1; 1)) các con số khác. Số liệu của bản 278 khóa: [CATALOG_278.md](CATALOG_278.md) và [DEMO.md](DEMO.md).

Tài liệu này mô tả panel **Why this course** trên thẻ gợi ý (trang Recommendations):

- panel hiện những câu nào, trong tình huống nào;
- **từng con số trong câu được tính ra sao**, có công thức và ví dụ tính tay bằng số liệu thật;
- các con số đó liên hệ thế nào với thứ hạng gợi ý: **khóa #1 có điểm cao nhất, #2 cao thứ hai, …** ở mọi chế độ
  (mục 11).

Nội dung áp dụng cho phiên bản mô hình `hybrid-lambda-20261220-213451` (μ = 50, β = 0,5, λmax = 0,4) và catalog 4.114 khóa.

**Nguyên tắc chung**

- Mọi câu do engine tính trực tiếp trong **cùng lần xếp hạng** với danh sách gợi ý.
- Không dùng mẫu câu "rule-based" độc lập, không gọi LLM (hai tầng giải thích cũ đã gỡ ngày 07/12/2026).
- Không làm đẹp số liệu: khóa ít liên quan tới hồ sơ thì câu ghi "chỉ liên quan thấp".

---

## Mục lục

1. [Panel trên giao diện](#1-panel-trên-giao-diện)
2. [Luồng dữ liệu trong code](#2-luồng-dữ-liệu-trong-code)
3. [Câu nào xuất hiện trong tình huống nào](#3-câu-nào-xuất-hiện-trong-tình-huống-nào) (3.1: câu theo từng chế độ Hybrid / Markov / Lexical / Semantic)
4. [Nguyên liệu chung: chunk, vector BGE-M3, từ điển BM25](#4-nguyên-liệu-chung)
5. [Câu Ngành học / Mục tiêu nghề / Sở thích](#5-câu-ngành-học--mục-tiêu-nghề--sở-thích): cosine, "hơn X% khóa", hạng, mức liên quan, từ khóa chung
6. [Câu Khóa đã học](#6-câu-khóa-đã-học): cosine giữa hai khóa, kỹ năng chung, lượt học tiếp Markov
7. [Câu Kỹ năng tiên quyết](#7-câu-kỹ-năng-tiên-quyết)
8. [Câu Chuỗi khóa học](#8-câu-chuỗi-khóa-học)
9. [Câu Phổ biến và thứ tự của tài khoản trống](#9-câu-phổ-biến-và-thứ-tự-của-tài-khoản-trống)
10. [Ví dụ đầy đủ](#10-ví-dụ-đầy-đủ)
11. [Câu Xếp hạng: vì sao khóa đứng hạng này](#11-câu-xếp-hạng-vì-sao-khóa-đứng-hạng-này)
12. [Định dạng JSON (`items[].why`)](#12-định-dạng-json-itemswhy)
13. [Các trường giải thích khác trong API](#13-các-trường-giải-thích-khác-trong-api)
14. [Kiểm chứng](#14-kiểm-chứng)
15. [Hạn chế đã biết](#15-hạn-chế-đã-biết)

---

## 1. Panel trên giao diện

Bấm **Why this course** trên một thẻ gợi ý sẽ mở panel. Panel chỉ có một phần: **System evidence**, là danh sách câu.
Từ ngày 13/12/2026, các phần cũ đã được bỏ để panel gọn hơn: thanh *Contribution to Relevance Score*, *Score*,
*Profile match*, *Career Goal similarity*, *Skills you'll gain*, *Missing prerequisite skills*.

Mỗi dòng của danh sách gồm:

| Phần | Ý nghĩa |
|---|---|
| Biểu tượng | Loại câu: 🏆 Xếp hạng · 📈 Phổ biến · 🎓 Ngành học · 💼 Mục tiêu nghề · ♥ Sở thích · 🕘 Khóa đã học · ☑ Kỹ năng tiên quyết · ▤ Chuỗi khóa học |
| Màu nền biểu tượng | Chỉ dòng *Kỹ năng tiên quyết* và *Chuỗi khóa học* có trạng thái: **xanh** = đã đáp ứng, **vàng** = chưa. Các dòng khác nền trắng. |
| Nhãn đậm + một câu | Câu tiếng Việt do engine sinh ra, chứa số liệu thật |
| Thanh mức *(chỉ các dòng hồ sơ)* | Thanh xanh dài bằng **% khóa chưa học mà khóa này vượt** về cosine, kèm chữ "hơn X% khóa chưa học · hạng r/N". Thanh càng đầy, khóa càng gần hồ sơ so với phần còn lại của catalog. |

Ngoài panel, thẻ gợi ý vẫn giữ:

- hạng `#n`, và **ngay dưới** là con số quyết định hạng đó (`display_value`): điểm của chế độ đang xem (vd. `23.89
  score`), hoặc số lượt học khi tài khoản trống (vd. `2,650 learners`). Đọc từ trên xuống, con số này luôn giảm dần;
- badge chủ đề khớp sở thích, tối đa 3 badge;
- badge vàng "n prerequisite skills" khi còn thiếu kỹ năng.

Code giao diện: `frontend/src/components/Recommendation.tsx` (`RecommendationCard`, `WhyList`).

## 2. Luồng dữ liệu trong code

```
GET /api/recommendations?mode=hybrid&k=10
 └─ recommendation_service.recommend()                     backend/app/services/recommendation_service.py
     ├─ hybrid_service.build_context(user)                 hồ sơ: 3 chunk + vector BGE-M3; lịch sử học;
     │                                                     kỹ năng của các khóa đã học; tên ngành / nghề / sở thích
     └─ HybridEngine.recommend(ctx)                        backend/recsys/hybrid/engine.py
          ├─ compute()            Markov, 54 ô × 2 họ → XGBoost → z; λ_u
          ├─ mode_score()         điểm cuối (công thức λ)
          ├─ vòng lọc             duyệt theo điểm giảm dần; LOẠI khóa ẩn / trùng tên / chưa học khóa trước
          │                       trong chuỗi / thiếu kỹ năng đầu vào; lấy k khóa đầu tiên còn lại
          ├─ _explain_context()   tính MỘT lần cho cả danh sách: cosine hồ sơ × mọi khóa, tập kỹ năng đã có, …
          ├─ _explain(i)          components, reasons, … (API, không hiện ở panel)
          ├─ _why(i)              ← các câu của panel System evidence
          │     ├─ _why_profile(h, i)    h ∈ field, career, interests
          │     ├─ _why_history(i)
          │     ├─ _why_prereq(i)
          │     └─ _why_series(i)
          └─ _why_score(i)        ← câu Xếp hạng / Phổ biến, chèn lên đầu SAU vòng lọc (cần khóa liền trên,
                                    liền dưới); cùng lúc gán display_value cho thẻ
```

## 3. Câu nào xuất hiện trong tình huống nào

`HybridEngine._why(i, X, ec)` sinh các câu 2–7 theo đúng thứ tự dưới đây; câu 0/1 do `_why_score` chèn lên đầu.

| # | Điều kiện | `kind` · Nhãn | Số câu |
|---|---|---|---|
| 0 | Mọi trường hợp **trừ** tài khoản trống | `score` · Xếp hạng | 1, luôn đứng đầu |
| 1 | Chưa có lịch sử học **và** chưa có trường hồ sơ nào (tài khoản trống) | `popularity` · Phổ biến | 1, luôn đứng đầu (thay câu 0) |
| 2 | Đã điền **Ngành học** (có mã CIP 2020) | `field` · Ngành học | 1 |
| 3 | Đã điền **Mục tiêu nghề** (có mã O*NET-SOC) | `career` · Mục tiêu nghề | 1 |
| 4 | Đã điền **Sở thích** | `interests` · Sở thích | 1 |
| 5 | Có lịch sử học | `history` · Khóa đã học | 1, cộng thêm 1 câu Markov nếu có lượt học tiếp thật |
| 6 | **Luôn luôn** | `prereq` · Kỹ năng tiên quyết | 1 |
| 7 | Khóa thuộc một chuỗi | `series` · Chuỗi khóa học | 1 |

Các tổ hợp thường gặp:

| Người học | Các câu |
|---|---|
| Tài khoản mới, chưa điền gì | Phổ biến · Tiên quyết · (Chuỗi) — câu Phổ biến thay câu Xếp hạng vì mọi điểm = 0 |
| Chỉ điền Ngành | Xếp hạng · Ngành · Tiên quyết · (Chuỗi) |
| Chỉ điền Mục tiêu nghề | Xếp hạng · Nghề · Tiên quyết · (Chuỗi) |
| Chỉ điền Sở thích | Xếp hạng · Sở thích · Tiên quyết · (Chuỗi) |
| Điền 2 trường | Xếp hạng · 2 câu hồ sơ tương ứng · Tiên quyết · (Chuỗi) |
| Điền đủ 3 trường | Xếp hạng · Ngành · Nghề · Sở thích · Tiên quyết · (Chuỗi) |
| Có hồ sơ và đã học khóa | Xếp hạng · Các câu hồ sơ · Khóa đã học (1–2 câu) · Tiên quyết · (Chuỗi) |
| Chỉ có lịch sử, chưa có hồ sơ | Xếp hạng · Khóa đã học (1–2 câu) · Tiên quyết · (Chuỗi) |

"(Chuỗi)" nghĩa là chỉ có khi khóa thuộc một chuỗi.

**"Đã điền" nghĩa là có chunk hồ sơ.**

- Ngành chỉ thành chunk khi gắn được mã CIP; mục tiêu nghề chỉ thành chunk khi gắn được mã O*NET (xem [TAXONOMY.md](TAXONOMY.md)).
- Chữ tự do chưa gắn được mã thì không thành chunk, nên không có câu tương ứng.
- Sở thích luôn thành chunk nếu không rỗng.

### 3.1 Câu theo chế độ gợi ý

Bảng ở trên là chế độ **Hybrid**. Ba chế độ còn lại chỉ dùng **một** mô hình để tính điểm, nên panel chỉ nêu bằng chứng
của đúng mô hình đó (`HybridEngine._uses`, cập nhật 22/12/2026). Câu Kỹ năng tiên quyết và câu Chuỗi khóa học giữ ở mọi
chế độ, vì luật lọc áp dụng cho mọi chế độ.

| Câu | Hybrid | Markov | Lexical (BM25) | Semantic (BGE-M3) |
|---|---|---|---|---|
| Xếp hạng | "Điểm Hybrid = …" | "Điểm Markov = …" | "Điểm BM25 = …" | "Điểm BGE-M3 = …" |
| Ngành / Nghề / Sở thích | Cosine BGE-M3 (hạng, % khóa) + từ khóa chung | **Không có** (Markov không dùng hồ sơ) | Mức khớp **BM25** (hạng, % khóa, điểm BM25) + từ khóa chung | Chỉ cosine BGE-M3 (hạng, % khóa) |
| "Trùng chủ đề của khóa" (Sở thích) | Có | Không | Có (khớp chữ, cùng bản chất từ khóa) | Không |
| Khóa đã học: nội dung | Cosine BGE-M3 + kỹ năng chung | **Không có** | Khóa đã học chung nhiều từ khóa nhất (điểm BM25 + từ khóa) + kỹ năng chung | Cosine BGE-M3 + kỹ năng chung |
| Khóa đã học: lượt học tiếp | Có, khi có lượt học tiếp thật | Có; nếu khóa không có lượt học tiếp nào thì nói rõ khóa vào danh sách nhờ số lượt học | Không | Không |
| Kỹ năng tiên quyết · Chuỗi | Có | Có | Có | Có |

**Cách tính câu hồ sơ của chế độ Lexical.**
1. Mỗi chunk hồ sơ thành vector BM25 nhị phân, giống cách engine tính 18 ô hồ sơ.
2. Nhân với trọng số BM25 của 6 chunk khóa, lấy chunk khóa khớp nhất.
3. Xếp hạng điểm đó trên các khóa chưa học, như câu cosine ở mục 5.2.

Điểm BM25 bằng 0 nghĩa là không có từ khóa chung, và câu ghi đúng như vậy.

**Cách tính câu "Khóa đã học" của chế độ Lexical.** Lấy tổng điểm BM25 giữa khóa đã học và khóa đang xét trên ba cặp
chunk cùng loại: tên ↔ tên, kỹ năng ↔ kỹ năng, mục tiêu học ↔ mục tiêu học. Đây cũng là ba chunk mà câu cosine BGE-M3
dùng. Khóa đã học có tổng lớn nhất được nêu, kèm các từ khóa chung.

**Ví dụ** (người học demo 1, `learner217905228`, 9 khóa đã học):

| Chế độ | Khóa | Câu (rút gọn) |
|---|---|---|
| Markov | #1 Applied Data Science Capstone | Xếp hạng: Điểm Markov = 49.96 … · Khóa đã học: Sau "Databases and SQL for Data Science with Python", 39/1.043 lượt học tiếp (3.7%) … · Tiên quyết 6/6 |
| Lexical | #1 IBM Data Analyst Capstone Project | Mục tiêu nghề: rất sát – nội dung chương trình của khóa khớp từ khóa với mục tiêu nghề của bạn hơn 99% số khóa chưa học (hạng 11/4.105, điểm BM25 53.09); từ khóa chung: data, analytics, visualization software, analyze · Khóa đã học: "Data Visualization with Python": chung từ khóa với khóa này (điểm BM25 114.52; …) |
| Semantic | #1 SQL: A Practical Introduction for Querying Databases | Mục tiêu nghề: khá sát – mục tiêu học tập của khóa gần mục tiêu nghề của bạn hơn 86% số khóa chưa học (hạng 558/4.105, cosine BGE-M3 0.67) · Khóa đã học: "Databases and SQL for Data Science with Python": nội dung gần với khóa này (cosine 0.90) … |

## 4. Nguyên liệu chung

### 4.1 Chunk của khóa học và của hồ sơ

Mỗi khóa có tối đa **6 chunk văn bản**. Khóa thiếu trường nào thì không có chunk đó.

| Chunk | Nhãn trong câu | Số khóa có chunk (/4.114) |
|---|---|---:|
| `title` | tên khóa | 4.114 |
| `skills` | kỹ năng đạt được | 4.100 |
| `learn` | mục tiêu học tập | 2.283 |
| `prereq` | yêu cầu đầu vào | 2.207 |
| `description` | mô tả | 4.114 |
| `syllabus` | nội dung chương trình | 4.113 |

Hồ sơ người học có tối đa **3 chunk** (`core.profile_chunks`, biến thể "mô tả thay tên" của notebook):

| Chunk hồ sơ | Văn bản đưa vào mô hình | Tên hiển thị trong câu |
|---|---|---|
| `field` | **Định nghĩa** CIP 2020 của mã ngành (`cip_programs.definition`) | tên ngành CIP, vd. "Data Science, General" |
| `career` | **Mô tả nghề** O*NET của mã nghề (`onet_occupations.description`) | tên nghề O*NET, vd. "Data Scientists" |
| `interests` | Danh sách sở thích, phân tách bằng dấu phẩy | chính danh sách đó |

Ví dụ: chunk `field` của ngành "Data Science, General" bắt đầu bằng *"A program that focuses on the analysis of large
scale data sources from the interdisciplinary perspectives of applied statistics, …"*. Như vậy câu Ngành học so khớp
khóa với **nội dung định nghĩa ngành**, không so với vài chữ của tên ngành.

### 4.2 Vector BGE-M3 và cosine

- Mô hình `BAAI/bge-m3`, 1.024 chiều, lấy vector CLS, cắt ở 2.048 token, **chuẩn hóa L2** (độ dài vector = 1).
- Vector mọi chunk khóa được tính sẵn và lưu trong pgvector. Vector chunk hồ sơ được tính khi người học lưu hồ sơ
  (cột `learner_profile_chunks.embedding`).
- Vì hai vector đều có độ dài 1, **tích vô hướng chính là cosine**:

```
cos(u, v) = (u · v) / (‖u‖ · ‖v‖) = u · v        (vì ‖u‖ = ‖v‖ = 1)
```

Trong code, phép tính là `E[b] @ v`, với `E[b]` là ma trận 4.114 × 1.024 của chunk `b`. Kết quả là cosine của chunk hồ
sơ với chunk `b` của mọi khóa, tính trong một phép nhân ma trận.

**Cosine BGE-M3 chỉ trải trên một khoảng hẹp**, nên một giá trị cosine đứng riêng rất khó đọc. Ví dụ, với chunk sở
thích "Data Analysis, Business Essentials, Math and Logic", cosine lớn nhất của từng khóa (mục 5.1) phân bố như sau:

| min | trung vị | phân vị 95 | max |
|---:|---:|---:|---:|
| 0,373 | 0,564 | 0,667 | 0,764 |

Cosine 0,67 nghe chỉ "trung bình", nhưng thực ra đã nằm trong 5% cao nhất. Vì vậy câu luôn ghi kèm **"hơn X% số khóa chưa học" và hạng** (mục 5.2).

### 4.3 Từ điển BM25

Từ điển BM25 dùng để tìm **từ khóa chung**. Cấu hình lưu trong phiên bản mô hình:

- từ đơn và cụm 2 từ (`ngram_range = (1, 2)`), bỏ từ dừng tiếng Anh;
- bỏ thuật ngữ xuất hiện ở dưới 2 tài liệu (`min_df = 2`) hoặc ở hơn 50% tài liệu (`max_df = 0,5`);
- 210.215 thuật ngữ;
- k1 = 0,9, b = 0,75.

Trọng số BM25 của thuật ngữ `t` trong chunk `b` của khóa `i` (`core.bm25_D`):

```
w(t, b, i) = idf(t) · tf · (k1 + 1) / (tf + k1 · (1 − b + b · dl / avgdl))
idf(t)     = ln(1 + (N − df + 0,5) / (df + 0,5))
```

trong đó `tf` = số lần `t` xuất hiện trong chunk, `dl` = độ dài chunk, `avgdl` = độ dài trung bình của các chunk cùng
loại, `N` = số khóa có chunk đó, `df` = số khóa có chunk đó chứa `t`.

### 4.4 "Khóa chưa học" và "khóa đã học"

- **Khóa đã học** = khóa có lượt tương tác trạng thái `completed` (trạng thái “đã học” duy nhất). Trạng thái
  `not_learned` không tính.
- **Khóa chưa học** = 4.114 khóa trừ đi các khóa đã học. Người có 4 khóa đã học thì còn 4.110 khóa chưa học.

Tập "khóa chưa học" là **toàn bộ ứng viên trước khi áp luật**. Nó vẫn gồm cả khóa sau đó bị luật chuỗi / tiên quyết loại
hoặc bị admin ẩn. Đây là mẫu số N của "hơn X%" và "hạng r/N" ở mục 5.2 và 11.2.

## 5. Câu Ngành học / Mục tiêu nghề / Sở thích

Hàm `_why_profile(h, i)`, với `h ∈ {field, career, interests}`. Mẫu câu:

> **Ngành học**: Ngành học "Data Science, General": khá sát – kỹ năng đạt được của khóa gần ngành của bạn hơn 94% số
> khóa chưa học (hạng 220/4.110, cosine BGE-M3 0.70); từ khóa chung: analytics, mathematics, data, analysis.
>
> ▬▬▬▬▬▬▬▬▬▭ hơn **94%** khóa chưa học · hạng 220/4.110

Từ ngày 13/12/2026, câu không còn ghi "top 6%". Cách ghi đó khó hiểu và khó trình bày. Câu nay ghi **"hơn X% số khóa
chưa học"** kèm **hạng r/N**, và web vẽ thêm một thanh mức (mục 1).

Câu gồm 5 phần (riêng Sở thích có thêm phần 0):

| Phần | Ví dụ | Cách tính |
|---|---|---|
| (0) Chủ đề trùng *(chỉ Sở thích)* | trùng chủ đề của khóa (Data Analysis) | mục 5.5 |
| (1) Chunk khóa gần nhất | "kỹ năng đạt được của khóa" | mục 5.1 |
| (2) Cosine | "cosine BGE-M3 0.70" | mục 5.1 |
| (3) Vượt bao nhiêu % khóa, hạng và mẫu số | "hơn 94% số khóa chưa học (hạng 220/4.110)" | mục 5.2 |
| (4) Mức liên quan bằng chữ | "khá sát" | mục 5.3 |
| (5) Từ khóa chung | "analytics, mathematics, data, analysis" | mục 5.4 |

### 5.1 Cosine: lấy chunk gần nhất của khóa

Gọi `v_h` là vector của chunk hồ sơ `h`. Với **mỗi khóa** `k` trong catalog, engine tính cosine giữa `v_h` và từng chunk
mà khóa `k` có, rồi lấy giá trị **lớn nhất**:

```
best_h(k)  = max  cos(v_h, E[b][k])     trên các chunk b ∈ {title, skills, learn, prereq, description, syllabus}
                                         mà khóa k CÓ (chunk thiếu bị bỏ qua, coi như −∞)
chunk_h(k) = chunk b đạt giá trị max đó
```

- Code: `_explain_context` → `prof_best[h] = (S.max(0), S.argmax(0))`, với
  `S[b] = where(HAS[b], E[b] @ v_h, −∞)`. Phép tính chạy một lần cho cả 4.114 khóa.
- Câu ghi `best_h(i)` làm tròn 2 chữ số, và nhãn của `chunk_h(i)`. Nếu chunk gần nhất là `title`, câu ghi "tên khóa"
  thay vì "tên khóa của khóa".

**Vì sao lấy max mà không lấy trung bình 6 chunk:** mỗi chunk mô tả một khía cạnh khác nhau. Một khóa liên quan tới ngành
thường liên quan mạnh qua **một** chunk (thường là kỹ năng đạt được hoặc mục tiêu học), còn tên khóa rất ngắn nên cosine
thấp. Lấy trung bình sẽ bị các chunk ít liên quan kéo xuống, và còn phụ thuộc vào việc khóa có đủ 6 chunk hay không.

**Ví dụ tính tay.** Ngành "Data Science, General" × khóa *Excel Skills for Business: Advanced*:

| Chunk của khóa | title | skills | learn | prereq | description | syllabus |
|---|---:|---:|---:|---:|---:|---:|
| cosine | 0,4429 | **0,7028** | 0,6038 | 0,6710 | 0,6133 | 0,5686 |

→ `best = 0,7028`, đạt ở chunk `skills`. Câu ghi: "**kỹ năng đạt được** của khóa gần ngành của bạn … (…, cosine BGE-M3 **0.70**)".

### 5.2 "Hơn X% số khóa chưa học (hạng r/N)" được tính thế nào

Con số này trả lời câu hỏi: **so với các khóa khác bạn chưa học, khóa này gần ngành / nghề / sở thích của bạn đến đâu?**

```
Ω     = { khóa k : k chưa học  và  k có ít nhất 1 chunk }      ← tập so sánh
N     = |Ω|                                                    ← "… /N" ("4.110")
cao   = | { k ∈ Ω : best_h(k) > best_h(i) } |                  ← số khóa gần hồ sơ HƠN HẲN khóa i
thấp  = | { k ∈ Ω : best_h(k) < best_h(i) } |                  ← số khóa XA hồ sơ hơn khóa i
r     = cao + 1                                                ← "hạng r"
X     = ⌊ 100 · thấp / (N − 1) ⌋                               ← "hơn X%": làm tròn XUỐNG
```

Code: `HybridEngine._standing(arr, i, mask)`, gọi trong `_why_profile` với `arr = best_h` và
`mask = khóa chưa học & có chunk`.

Cách đọc từng phần:

- **N** = số khóa chưa học. Cả 4.114 khóa đều có ít nhất chunk `title`, nên:
  - người **chưa học khóa nào** thấy **4.114**;
  - người đã học 4 khóa thấy 4.110.
- **Hạng r**: khóa gần hồ sơ nhất có hạng 1. Các khóa có cosine bằng nhau thì chung hạng.
- **X%**: chia cho N − 1 vì không so khóa với chính nó. **Làm tròn xuống** để không bao giờ phóng đại: 94,67% được ghi
  thành "hơn 94%".
- Mọi khóa được so bằng cùng một đại lượng `best_h` (cosine chunk gần nhất), nên công bằng giữa khóa nhiều chunk và khóa
  ít chunk.
- **Thanh mức** trên web dài đúng X% (thanh đầy = khóa gần hồ sơ nhất catalog).

**Ví dụ 1: có lịch sử học, N = 4.110.** Ngành "Data Science, General" × *Excel Skills for Business: Advanced*:

```
best(i) = 0,7028       N = 4.110
cao  = 219  →  hạng r = 220
thấp = 4.110 − 1 − 219 = 3.890   →   100 · 3.890 / 4.109 = 94,67  →  ⌊94,67⌋ = 94
→ "gần ngành của bạn hơn 94% số khóa chưa học (hạng 220/4.110, cosine BGE-M3 0.70)"
```

**Ví dụ 2: chưa có lịch sử, N = 4.114.** Sở thích "Data Analysis, Business Essentials, Math and Logic" × *Math behind
Moneyball*. Khóa này có 4 chunk; `learn` và `prereq` thiếu nên bị bỏ qua:

| title | skills | learn | prereq | description | syllabus |
|---:|---:|---:|---:|---:|---:|
| 0,4869 | **0,6740** | – | – | 0,6002 | 0,5632 |

```
best(i) = 0,6740       N = 4.114
cao  = 163  →  hạng 164
thấp = 4.114 − 1 − 163 = 3.950   →   100 · 3.950 / 4.113 = 96,04  →  96
→ "gần sở thích của bạn hơn 96% số khóa chưa học (hạng 164/4.114, cosine BGE-M3 0.67)"
```

**Quan hệ với cách ghi "top %" cũ:** "top 6%" trước đây chính là ⌈100 · cao / N⌉. Hai cách ghi cùng một thông tin
nhìn từ hai phía:

- "top 6%" = khóa nằm trong 6% gần nhất;
- "hơn 94%" = khóa gần hơn 94% phần còn lại.

Cách mới kèm thêm hạng cụ thể (220/4.110) nên dễ kiểm chứng hơn.

### 5.3 Mức liên quan bằng chữ

Mức chữ chỉ dựa vào **X%** (mục 5.2), không dựa vào cosine tuyệt đối, vì cosine trải trên khoảng hẹp (mục 4.2).

| Khóa gần hồ sơ hơn X% khóa chưa học | Chữ trong câu |
|---|---|
| X ≥ 95 | **rất sát** |
| 80 ≤ X < 95 | **khá sát** |
| 50 ≤ X < 80 | **có liên quan** |
| X < 50 | **chỉ liên quan thấp** (khóa còn xa hồ sơ hơn một nửa catalog) |

Code: `HybridEngine._strength`. Ví dụ: hơn 94% → "khá sát"; hơn 97% → "rất sát"; hơn 48% → "chỉ liên quan thấp".

"Chỉ liên quan thấp" là kết quả bình thường. Khóa có thể đứng hạng cao vì **lịch sử học** (Markov) chứ không phải vì
hồ sơ, và câu Xếp hạng (mục 11) cho thấy điều đó.

### 5.4 Từ khóa chung (BM25)

Hàm `_profile_terms` gọi `shared_terms`. Các bước:

1. Tách văn bản chunk hồ sơ thành thuật ngữ bằng chính từ điển BM25 của mô hình (mục 4.3). Từ đơn và cụm 2 từ ngoài từ
   điển bị bỏ.
2. Lần lượt xét các chunk của khóa theo thứ tự **tên khóa → kỹ năng đạt được → mục tiêu học tập → mô tả → nội dung
   chương trình**, bỏ qua chunk khóa không có. Chunk *yêu cầu đầu vào* không xét: trùng từ với yêu cầu đầu vào không có
   nghĩa là khóa dạy nội dung đó.
3. Trong mỗi chunk, lấy **giao** của tập thuật ngữ hồ sơ và tập thuật ngữ của chunk, sắp theo **trọng số BM25 của thuật
   ngữ trong chunk khóa** (`w(t, b, i)`, mục 4.3) từ cao xuống thấp.
4. Lọc khi hiển thị (`shared_terms`):
   - bỏ thuật ngữ chứa từ khuôn mẫu của nền tảng học trực tuyến (`config.EVIDENCE_STOPWORDS`: learn, course, week,
     apply, using, certificate, large, develop, …);
   - bỏ từ có dưới 2 ký tự hoặc toàn chữ số;
   - bỏ cụm 2 từ có từ lặp, hoặc **không xuất hiện liền nhau trong văn bản gốc của cả hai phía**. Tokenizer có thể ghép
     qua dấu câu, vd. "data science; deep learning" sinh ra cụm "science deep".
5. Gộp các chunk theo thứ tự ở bước 2, bỏ trùng. Bỏ cả từ đơn đã nằm trong một cụm đã chọn, và cụm có chứa từ đơn đã
   chọn. Lấy **tối đa 4 thuật ngữ**.

Do đó thuật ngữ đầu danh sách thường đến từ *tên khóa* hoặc *kỹ năng đạt được*, và trong mỗi chunk thì thuật ngữ đặc
trưng hơn (idf cao) đứng trước.

**Ví dụ.** Ngành "Data Science, General" × *Excel Skills for Business: Advanced*:

| Chunk khóa | Thuật ngữ chung (trọng số BM25 trong khóa) |
|---|---|
| tên khóa | (không có) |
| kỹ năng đạt được | analytics 3,23 · mathematics 3,06 · data 1,93 · analysis 1,26 |
| mục tiêu học tập | analysis 2,19 · data 1,78 |
| mô tả | program 2,25 · data 2,00 · analysis 1,94 |

→ Đã đủ 4 thuật ngữ ngay ở chunk kỹ năng: **analytics, mathematics, data, analysis**.

Với mục tiêu nghề "Data Scientists", chunk mô tả có *apply* (1,59) và *using* (1,24), nhưng hai từ này nằm trong danh sách
từ khuôn mẫu nên bị bỏ.

Nếu không còn thuật ngữ nào sau khi lọc, câu không có phần "từ khóa chung".

### 5.5 Chủ đề trùng sở thích (chỉ câu Sở thích)

Mỗi khóa có `domain` (vd. *Business, Data Science*) và `subdomain` (vd. *Data Analysis*). Một sở thích được coi là trùng
khi tên chủ đề và tên sở thích **giống hệt nhau sau khi chuẩn hóa** (`engine._tag`):

- đổi sang chữ thường;
- đổi `-` và `_` thành dấu cách, vì chủ đề của khóa Udemy lưu dạng slug, vd. `data-science` → "data science";
- gộp khoảng trắng.

Ví dụ: sở thích "Data Analysis" trùng subdomain "Data Analysis" của *Math behind Moneyball*, nên câu có thêm "trùng chủ đề
của khóa (Data Analysis)". Badge sở thích trên thẻ dùng cùng phép so khớp này.

### 5.6 Khi không tính được cosine

Chunk hồ sơ có văn bản nhưng chưa có vector, vd. mô hình BGE-M3 không tải được lúc lưu hồ sơ. Khi đó câu chỉ còn phần
từ khóa chung. Nếu cũng không có từ khóa chung, câu ghi "chưa tính được mức liên quan (thiếu vector hồ sơ)".

## 6. Câu Khóa đã học

Hàm `_why_history(i)`. Có 1 câu về **nội dung**, cộng thêm 1 câu về **lượt học tiếp** nếu dữ liệu có.

### 6.1 Câu nội dung: khóa đã học gần nhất

> **Khóa đã học**: Bạn đã học "Excel Skills for Business: Intermediate II": nội dung gần với khóa này (cosine 0.89); cùng
> kỹ năng: Microsoft Excel, Spreadsheet Software, Excel Formulas, Excel Macros.

**Vector nội dung của một khóa** (`diversity.item_vectors`):

```
c(k) = chuẩn hóa L2 của [ E[title][k]·HAS + E[skills][k]·HAS + E[learn][k]·HAS ]
```

Đây là trung bình vector BGE-M3 của các chunk *tên khóa*, *kỹ năng đạt được*, *mục tiêu học tập* mà khóa có, chuẩn hóa
lại về độ dài 1. Ba chunk này mô tả khóa **dạy gì**. Chunk mô tả và nội dung chương trình dài, nhiều văn phong quảng bá,
nên không dùng.

**Chọn khóa đã học:**

```
j* = argmax_{j ∈ khóa đã học}  c(j) · c(i)          (cosine giữa hai khóa)
```

**Kỹ năng chung:** các kỹ năng đạt được của khóa gợi ý cũng nằm trong kỹ năng đạt được của `j*`, so sau khi chuẩn hóa
chữ thường và khoảng trắng. Câu hiện 4 kỹ năng đầu, thêm "…" nếu còn.

**Ví dụ.** Người học đã học 4 khóa; khóa gợi ý là *Excel Skills for Business: Advanced*:

| Khóa đã học | cosine với khóa gợi ý |
|---|---:|
| Data Science Math Skills | 0,7112 |
| Excel Skills for Business: Intermediate I | 0,8789 |
| **Excel Skills for Business: Intermediate II** | **0,8939** → chọn, ghi "0.89" |
| The Science of Success | 0,6216 |

### 6.2 Câu Markov: lượt học tiếp thật trên hệ thống

> **Khóa đã học**: Sau "Excel Skills for Business: Intermediate II", 424/932 lượt học tiếp (45%) trên hệ thống đã chọn
> khóa này.

**Dữ liệu.** Ma trận chuyển tiếp được đếm từ **mọi** lượt "đã học" trong bảng `interactions`, gồm cả người học trong
dataset và người dùng web (`hybrid_service.markov_model`). Với mỗi người, các khóa được sắp theo (ngày học, id lượt).
Mỗi cặp khóa liền nhau `a → b` là một **lượt chuyển**.

```
M[j, i] = số lượt chuyển j → i              ("424")
t_j     = Σ_k M[j, k]                       số lượt chuyển ĐI RA từ j ("932")
P[j, i] = M[j, i] / t_j                     xác suất học tiếp i sau j ("45%")
```

**Chọn khóa nguồn** (`_markov_evidence`): mỗi khóa đã học có trọng số gần đây `w_j = 0,5^k`, với k = số khóa học sau
`j`; khóa học gần nhất có w = 1. Khóa nguồn là khóa đã học có `w_j · P[j, i]` lớn nhất. Đây đúng là khóa đóng góp nhiều
nhất vào điểm Markov `Σ_j w_j · P[j, i]`.

| Khóa đã học | w | M | t | P | w · P |
|---|---:|---:|---:|---:|---:|
| Data Science Math Skills | 0,125 | 0 | 530 | 0 | 0 |
| Excel … Intermediate I | 0,25 | 133 | 1.366 | 0,0974 | 0,0243 |
| **Excel … Intermediate II** | 0,5 | **424** | **932** | **0,4549** | **0,2275** ← chọn |
| The Science of Success | 1 | 0 | 217 | 0 | 0 |

(Số liệu đo lại ngày 20/12/2026, sau khi nạp đủ 359.642 lượt học.)

Cách ghi phần trăm (`_fmt_pct`):

- ≥ 10%: số nguyên (45%);
- từ 0,1% đến dưới 10%: một chữ số thập phân (3.1%);
- dưới 0,1%: ghi "<0.1%".

Câu Markov **không xuất hiện** nếu không có khóa đã học nào từng được học tiếp sang khóa này (mọi `M[j, i] = 0`).

Câu nội dung và câu Markov có thể nêu **hai khóa đã học khác nhau**: một khóa gần về nội dung, một khóa khác thường được
học trước khóa này. Hai câu trả lời hai câu hỏi khác nhau.

## 7. Câu Kỹ năng tiên quyết

Hàm `_why_prereq(i)`. Câu này **luôn có** trên mọi khóa.

| Trường hợp | Câu | Trạng thái |
|---|---|---|
| Khóa không ghi kỹ năng đầu vào | Khóa không yêu cầu kỹ năng tiên quyết – bạn học được ngay. | ✅ |
| Đáp ứng đủ | Khóa yêu cầu 14 kỹ năng đầu vào (Automation, Data Security, …) – bạn đã đáp ứng đủ 14/14 (theo kỹ năng của các khóa bạn đã học). | ✅ |
| Còn thiếu | Khóa yêu cầu N kỹ năng đầu vào (…) – theo kỹ năng của các khóa bạn đã học, bạn mới đáp ứng k/N; còn thiếu: A, B. | ⚠️ |

**Cách tính:**

```
R = kỹ năng yêu cầu của khóa i       (courses.required_skills_text, tách theo ';', bỏ trùng)
K = ∪ kỹ năng đạt được của mọi khóa đã học (completed)
    (= mục Knowledge & Skills của trang hồ sơ; người chưa học khóa nào có K = ∅)
đáp ứng   = { r ∈ R : chuẩn hóa(r) ∈ chuẩn hóa(K) }      chuẩn hóa = chữ thường + gộp khoảng trắng
còn thiếu = R \ đáp ứng
```

- So khớp **nguyên văn sau chuẩn hóa**, không so gần nghĩa. Nhãn kỹ năng yêu cầu và kỹ năng đạt được dùng chung một bộ
  từ vựng, nên so nguyên văn là đủ (xem [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) §2.2).
- Câu liệt kê tối đa 6 kỹ năng yêu cầu và 6 kỹ năng thiếu, thêm "…" nếu còn.

**Liên hệ với luật xếp hạng.** Luật tiên quyết (`gate`, `PREREQ_MIN_COVERAGE = 1,0`) chỉ cho khóa vào danh sách khi
**đủ 100%** kỹ năng yêu cầu. Vì vậy mọi khóa xuất hiện trong danh sách gợi ý đều có câu ✅. Câu ⚠️ chỉ xuất hiện khi gọi
engine với `apply_prereq=False` (test, script).

Hệ quả: người **chưa học khóa nào** chỉ nhận khóa không yêu cầu kỹ năng đầu vào.

## 8. Câu Chuỗi khóa học

Hàm `_why_series(i)`. Câu chỉ có khi khóa thuộc một chuỗi (cột `courses.series` và `courses.series_order`).

| Trường hợp | Câu | Trạng thái |
|---|---|---|
| Khóa đầu chuỗi | Khóa thứ 1/3 của chuỗi "Data Analysis with R" – khóa mở đầu chuỗi, không cần học khóa trước. | ✅ |
| Đã học khóa trước | Khóa thứ 4/4 của chuỗi "Excel Skills for Business". Khóa trước (thứ 3) là "Excel Skills for Business: Intermediate II" – bạn đã học, nên đủ điều kiện học khóa này. | ✅ |
| Chưa học khóa trước | Khóa thứ k/N của chuỗi "…". Khóa trước (thứ k−1) là "…" – bạn CHƯA học, cần học khóa đó trước khi học khóa này. | ⚠️ |

**Cách tính:**

```
chuỗi S    = các khóa có cùng series, sắp theo (series_order, vector_index)
k          = vị trí của khóa i trong S (bắt đầu từ 1)        N = |S|
khóa trước = phần tử thứ k − 1 của S
"đã học"   = khóa trước có trong lịch sử học (completed)
```

**Liên hệ với luật xếp hạng.** Luật chuỗi chặn khóa có khóa liền trước chưa học. Khóa trong chuỗi còn phải qua luật kỹ
năng đầu vào như mọi khóa khác (mục 7): đã học khóa trước không miễn kiểm tra kỹ năng. Vì vậy khóa giữa chuỗi chỉ xuất hiện
trong danh sách khi khóa liền trước đã học, và câu luôn là ✅. Câu ⚠️ chỉ thấy khi tắt luật.

## 9. Câu Phổ biến và thứ tự của tài khoản trống

### 9.1 Câu

> **Phổ biến**: Bạn chưa có hồ sơ và lịch sử học nên điểm cá nhân của mọi khóa bằng 0; thứ tự theo số lượt học trên hệ
> thống: khóa này có 2.650 lượt học; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.

Câu chỉ xuất hiện khi người học **không có lịch sử học và không có chunk hồ sơ nào**. Đây là dạng "tài khoản trống" của
câu Xếp hạng (cùng hàm `_why_score`, mục 11): con số quyết định thứ hạng là **số lượt học** thay cho điểm.

```
lượt học(k) = số dòng interactions của khóa k có status = completed
              (mọi người dùng: dataset + web; đếm lại mỗi khi có lượt học mới)
```

Engine lưu `pop = ln(1 + lượt học)` để phá hòa điểm. Câu đổi ngược lại bằng `round(e^pop − 1)`, nên ra đúng số nguyên.

### 9.2 Thứ tự danh sách: từ nhiều lượt học đến ít

Với tài khoản trống (`popularity_only = true` trong response), engine:

1. đặt mọi điểm bằng 0, nên thứ tự chỉ còn do số lượt học quyết định, giảm dần (hai khóa bằng nhau thì xếp theo
   `vector_index`);
2. **vẫn áp luật** chuỗi và kỹ năng tiên quyết: khóa giữa chuỗi và khóa có yêu cầu kỹ năng bị loại;
3. lấy k khóa đầu tiên còn lại. Luật chỉ loại khóa, không chèn hay đảo khóa nào (giống mọi chế độ khác, mục 11.3).

Kết quả: danh sách đúng bằng **k khóa hợp lệ có nhiều lượt học nhất**, số trên thẻ giảm dần 2,650 → 2,077 → 1,788 → …
Test kiểm tra điều này (`test_cold_start_without_profile_falls_back_to_popularity`).

**Khóa nhiều lượt học hơn nhưng bị loại.** Số liệu ngày 20/12/2026 (sau khi nạp đủ `data_cf_4114`): 6 khóa nhiều lượt
học nhất đều là **khóa giữa chuỗi**, nên người mới chưa học được. Câu Phổ biến không còn ghi con số này (mẫu gọn, mục 11);
số vẫn có trong `evidence.held_back` và các khóa hiện mờ, gạch ngang ở bảng *λ formula · z-score blend* (tab Compare).

| Hạng | Khóa | Lượt học | Lý do bị loại |
|---:|---|---:|---|
| 1 | The Bits and Bytes of Computer Networking | 3.197 | khóa 2/5 chuỗi Google IT Support |
| 2 | System Administration and IT Infrastructure Services | 3.141 | khóa 4/5 chuỗi Google IT Support |
| 3 | Improving Deep Neural Networks … | 2.991 | khóa 2/5 chuỗi Deep Learning |
| 4 | Operating Systems and You: Becoming a Power User | 2.777 | khóa 3/5 chuỗi Google IT Support |
| 5 | Convolutional Neural Networks | 2.759 | khóa 4/5 chuỗi Deep Learning |
| 6 | Structuring Machine Learning Projects | 2.675 | khóa 3/5 chuỗi Deep Learning |
| **7** | **Python for Data Science, AI & Development** | **2.650** | hợp lệ → **#1 của tài khoản mới** |
| 8 | Using Python to Access Web Data | 2.614 | khóa 3/5 chuỗi Python for Everybody |
| 9 | IT Security: Defense against the digital dark arts | 2.361 | khóa 5/5 chuỗi Google IT Support |
| 10 | Neural Networks and Deep Learning | 2.103 | khóa mở đầu chuỗi nhưng yêu cầu kỹ năng đầu vào (Machine Learning, Python Programming…) |
| 11 | Python Data Structures | 2.085 | khóa 2/5 chuỗi Python for Everybody |
| 12 | Technical Support Fundamentals | 2.077 | hợp lệ (khóa 1/5 chuỗi Google IT Support) → #2 |

Số lượt học thay đổi khi người dùng web học thêm khóa. Toàn hệ thống hiện có 359.642 lượt học của 78.512 người trên 4.095
khóa có ít nhất một lượt.

## 10. Ví dụ đầy đủ

Người học `users.id = 1068` (dataset):

- Ngành "Data Science, General", Mục tiêu nghề "Data Scientists";
- Sở thích "Data Analysis, Business Essentials, Math and Logic";
- 4 khóa đã học.

Ở chế độ `hybrid`: n_u = 0,125·530 + 0,25·1.366 + 0,5·932 + 1·217 = 1.090,75, nên
**λ = 0,4 × 1.090,75 / (1.090,75 + 50) = 0,383** (λmax = 0,4).

**#1 · Excel Skills for Business: Advanced**

| | Câu | Nguồn số liệu |
|---|---|---|
| 🏆 | Điểm Hybrid = 23.89; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1. | 11.1–11.2 |
| 🎓 | Ngành học "Data Science, General": khá sát – kỹ năng đạt được của khóa gần ngành của bạn hơn 94% số khóa chưa học (hạng 220/4.110, cosine BGE-M3 0.70); từ khóa chung: analytics, mathematics, data, analysis. | 5.1: best 0,7028 ở `skills`; 5.2: cao = 219, thấp = 3.890; 5.4 |
| 💼 | Mục tiêu nghề "Data Scientists" (mô tả nghề O*NET): khá sát – kỹ năng đạt được của khóa gần mục tiêu nghề của bạn hơn 94% số khóa chưa học (hạng 220/4.110, cosine BGE-M3 0.70); từ khóa chung: analytics, visualization software, processing, data. | best 0,7046 |
| ♥ | Sở thích "Data Analysis, Business Essentials, Math and Logic": trùng chủ đề của khóa (Business Essentials, Data Analysis); rất sát – kỹ năng đạt được của khóa gần sở thích của bạn hơn 97% số khóa chưa học (hạng 106/4.110, cosine BGE-M3 0.68); từ khóa chung: business, data analysis, essentials, logic. | best 0,6840; cao = 105 |
| 🕘 | Bạn đã học "Excel Skills for Business: Intermediate II": nội dung gần với khóa này (cosine 0.89); cùng kỹ năng: Microsoft Excel, Spreadsheet Software, Excel Formulas, Excel Macros. | 6.1 |
| 🕘 | Sau "Excel Skills for Business: Intermediate II", 424/932 lượt học tiếp (45%) trên hệ thống đã chọn khóa này. | 6.2 |
| ☑ ✅ | Khóa yêu cầu 14 kỹ năng đầu vào (…) – bạn đã đáp ứng đủ 14/14 (theo kỹ năng của các khóa bạn đã học). | 7: 44 kỹ năng đã có ⊇ 14 yêu cầu |
| ▤ ✅ | Khóa thứ 4/4 của chuỗi "Excel Skills for Business". Khóa trước (thứ 3) là "Excel Skills for Business: Intermediate II" – bạn đã học, nên đủ điều kiện học khóa này. | 8 |

Các tình huống khác đã chạy trên engine thật bằng cách tách hồ sơ / lịch sử của cùng người học:

| Tình huống | Câu trên mỗi khóa Top-10 |
|---|---|
| Không gì cả | Phổ biến · Tiên quyết · (Chuỗi); thứ tự 2.650 → 2.077 → 1.788 → … lượt học, giảm dần |
| Chỉ Ngành | Xếp hạng · Ngành · Tiên quyết · (Chuỗi) |
| Chỉ Nghề | Xếp hạng · Nghề · Tiên quyết · (Chuỗi) |
| Chỉ Sở thích | Xếp hạng · Sở thích · Tiên quyết · (Chuỗi) |
| Ngành + Nghề | Xếp hạng · Ngành · Nghề · Tiên quyết · (Chuỗi) |
| Đủ 3 trường | Xếp hạng · Ngành · Nghề · Sở thích · Tiên quyết · (Chuỗi) |
| Đủ 3 trường + lịch sử | như trên + Khóa đã học (1–2 câu) |

## 11. Câu Xếp hạng: vì sao khóa đứng hạng này

Hàm `_why_score`. Câu này đứng **đầu** panel trên mọi khóa, ở **mọi chế độ** (Hybrid, Markov, Lexical, Semantic).
Với tài khoản trống, câu có dạng Phổ biến (mục 9). Câu trả lời đúng một câu hỏi: *vì sao khóa này đứng hạng #r?*

**Quy tắc xếp hạng (từ 13/12/2026): hạng hiển thị = thứ tự điểm giảm dần.** Luật chỉ **loại** khóa không đủ điều kiện,
không chèn khóa thay thế, không đa dạng hóa (MMR), không sắp theo cấp độ. Vì vậy:

> khóa #1 có điểm cao nhất trong các khóa bạn đủ điều kiện học, #2 cao thứ hai, … — ở mọi chế độ.

Khi trình bày chỉ cần một câu: *"khóa này đứng #1 vì điểm của nó (23.89) cao nhất trong các khóa bạn đủ điều kiện học"*.

**Mẫu gọn (từ 20/12/2026)** — câu gồm hai phần, nối bằng dấu chấm phẩy, giống nhau ở mọi chế độ:

1. **Điểm của chế độ**: `Điểm Hybrid = x` / `Điểm Markov = x` / `Điểm BM25 = x` / `Điểm BGE-M3 = x` (11.1);
2. **Vị trí so với khóa liền trên** (11.2).

Câu **không** còn ghi công thức chi tiết (trọng số × z), mốc "(z: 0 = …)", khóa liền dưới hay số khóa bị loại. Các số đó
vẫn có trong `evidence` (`contribution`, `held_back`) và hiện đầy đủ ở bảng **λ formula · z-score blend** (tab Compare).

Ví dụ thật (người học 1068, chế độ Hybrid):

> **Xếp hạng**: Điểm Hybrid = 23.89; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.

> **Xếp hạng** (khóa #5 *Introduction to Personal Branding*): Điểm Hybrid = 2.36; thấp hơn khóa #4 (2.84) → xếp #5.

> **Xếp hạng** (chế độ Markov): Điểm Markov = 56.97; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1.

### 11.1 Điểm của từng chế độ

Mỗi chế độ có **một** con số điểm; danh sách sắp theo con số đó. Mọi điểm đều ở đơn vị **z-score theo từng người, trên
các khóa chưa học**: trừ trung bình, chia độ lệch chuẩn, không kẹp. Vì vậy **z = 0 là mức trung bình** của các khóa
chưa học, z = 3 là cao hơn trung bình 3 độ lệch chuẩn.

| Chế độ | Điểm | Câu trong panel |
|---|---|---|
| **Hybrid** | `λ·z_Markov + (1−λ)·β·z_BGE-M3 + (1−λ)·(1−β)·z_BM25`, λ = 0,4 · n_u / (n_u + 50), β = 0,5 | `Điểm Hybrid = điểm` |
| **Markov** | z của Σ w·P (xác suất học tiếp sau các khóa đã học) | `Điểm Markov = điểm` |
| **Lexical** | z của đầu ra XGBoost trên 54 ô BM25 | `Điểm BM25 = điểm` |
| **Semantic** | z của đầu ra XGBoost trên 54 ô BGE-M3 | `Điểm BGE-M3 = điểm` |

`mean` và `sd` lấy trên **mọi khóa chưa học** của người đó. Panel chỉ hiện con số cuối; phần tính tay dưới đây dùng
khi cần giải thích (số liệu lấy ở bảng z của tab Compare).

**Tính tay ví dụ #1 Hybrid** (n_u = 1.090,75 → λ = 0,4 × 1.090,75 / 1.140,75 = 0,383; (1 − λ)·0,5 = 0,309):

| Thành phần | Trọng số | z | Trọng số × z |
|---|---:|---:|---:|
| Markov | 0,383 | 56,97 | 21,79 |
| BGE-M3 | 0,309 | 2,40 | 0,74 |
| BM25 | 0,309 | 4,41 | 1,36 |
| **Điểm Hybrid** | | | **23,89** |

Ba tích cộng lại đúng bằng điểm (test `test_why_one_sentence_per_filled_profile_field` kiểm tra `contribution` cộng lại
= `score`). Điểm lớn như 23,89 thường do Markov: z của Markov không bị kẹp, và khóa được rất nhiều người học tiếp sau khóa
bạn đã học sẽ vọt hẳn lên. Trọng số Markov thì bị chặn ở λmax = 0,4, nên khi z_Markov của các khóa gần nhau (đuôi danh
sách) thì phần nội dung quyết định thứ tự.

**Trường hợp đặc biệt** (câu ghi rõ):

- *Chế độ đơn không có tín hiệu* (vd. Markov khi chưa học khóa nào): sd ≈ 0, mọi điểm = 0, câu ghi "Điểm … = 0 cho mọi
  khóa …, nên thứ tự do số lượt học quyết định".

### 11.2 Vị trí so với khóa liền kề

| Trường hợp | Câu |
|---|---|
| #1 | "cao nhất trong các khóa bạn đủ điều kiện học → xếp #1" |
| #r, điểm thấp hơn khóa #r−1 | "thấp hơn khóa #r−1 (điểm của khóa đó) → xếp #r" |
| #r, điểm **bằng** khóa #r−1 | "bằng khóa #r−1 (x) – bằng nhau, khóa nhiều lượt học hơn đứng trước (a so với b lượt) → xếp #r" |

Luật phá hòa: điểm bằng nhau thì khóa **nhiều lượt học hơn** đứng trước (`np.lexsort((−pop, −score))`). Ví dụ thật ở
chế độ Markov: #8 *Wind Energy*, #9 *Understanding Research Methods*, #10 *A Life of Happiness and Fulfillment* cùng
z = 6.00; câu của #9 ghi "bằng khóa #8 (6.00) – bằng nhau, khóa nhiều lượt học hơn đứng trước (174 so với 87 lượt)".

**Số chữ số thập phân.** Điểm hiện 2 chữ số. Nếu hai khóa liền nhau có điểm **khác** nhau nhưng làm tròn 2 chữ số ra cùng
số, engine tăng lên 3, 4, … (tối đa 6) cho cả danh sách (`_display_decimals`). Ví dụ chế độ Semantic: 2.628 và 2.627, nên
cả danh sách hiện 3 chữ số. Nhờ vậy con số trên thẻ luôn **giảm ngặt** trừ khi hai điểm thật sự bằng nhau.

### 11.3 Khóa điểm cao hơn bị loại (không ghi trong câu, xem ở tab Compare)

Từ 20/12/2026 câu Xếp hạng không còn ghi "N khóa có điểm cao hơn đã bị loại …"; số này vẫn nằm trong
`evidence.held_back`, và bảng **λ formula · z-score blend** hiện các khóa bị loại (mờ, gạch ngang, di chuột xem lý do).

Vòng lọc duyệt mọi khóa chưa học theo điểm giảm dần và loại khóa:

| Lý do (`held_back`) | Câu ghi |
|---|---|
| `skills` | thiếu kỹ năng đầu vào (kỹ năng của các khóa đã học chưa phủ đủ yêu cầu, mục 7) |
| `chain` | chưa học khóa trước trong chuỗi (mục 8) |
| `hidden` | đang bị ẩn (admin ẩn khóa) |
| `duplicate` | trùng tên khóa đã chọn |

Khóa còn lại giữ nguyên thứ tự; k khóa đầu tiên là Top-k. `held_back` của khóa #r đếm các khóa bị loại **có điểm cao hơn nó**.
Vì vậy "hạng theo điểm" `p` (vị trí trong mọi khóa chưa học, `position_before_rerank`) luôn bằng
`r + số khóa điểm cao hơn bị loại`.

**Ví dụ thật** (người 1068, Hybrid, 12 khóa điểm cao nhất — bảng **λ formula · z-score blend** ở tab Compare):

| p | Khóa | Điểm | Kết quả |
|---:|---|---:|---|
| 1 | Excel Skills for Business: Advanced | 23,89 | **#1** |
| 2 | Mindshift | 6,97 | **#2** |
| 3 | Excel Skills for Business: Essentials | 5,22 | **#3** |
| 4 | Excel Fundamentals for Data Analysis | 2,84 | **#4** |
| 5 | Introduction to Data Analytics | 2,68 | loại: thiếu 2/3 kỹ năng đầu vào (Web Development, Computer Literacy) |
| 6 | Introduction to Personal Branding | 2,36 | **#5** (1 khóa điểm cao hơn bị loại) |
| 7 | Successful Career Development | 2,26 | loại: thiếu 13/14 kỹ năng đầu vào |
| 8 | Introduction to Programming with MATLAB | 2,24 | **#6** (2 khóa bị loại) |
| 9 | Learning How to Learn | 2,12 | **#7** |
| 10 | Data Visualization in Excel | 2,09 | loại: thiếu 7/11 kỹ năng đầu vào |
| 11 | Science of Exercise | 2,05 | **#8** (3 khóa bị loại) |
| 12 | The Arts and Science of Relationships | 2,04 | **#9** |
| 13 | Data Analytics Foundations | 2,03 | **#10** |

Cột Điểm của các khóa được chọn giảm dần đúng theo #1 → #10 (số đo lại ngày 20/12/2026, công thức có trần λmax).

### 11.4 Con số trên thẻ (`display_value`)

Thẻ gợi ý hiện con số quyết định hạng ngay dưới vòng `#r`:

| Tình huống | `display_value.kind` | Thẻ hiện | Giảm dần theo |
|---|---|---|---|
| Có hồ sơ hoặc lịch sử | `score` | `23.89` / `score` | điểm của chế độ đang xem |
| Tài khoản trống | `learners` | `2,650` / `learners` | số lượt học |

Đổi chế độ (tab Hybrid / Markov / Lexical / Semantic) thì con số đổi theo điểm của chế độ đó, và danh sách vẫn giảm
dần (test `test_display_value_decreases_with_rank_in_every_mode`, chạy cả 4 chế độ).

### 11.5 Câu Xếp hạng và các câu còn lại

Câu Xếp hạng cho biết **vì sao** khóa đứng ở hạng này. Các câu khác cho biết khóa **liên hệ thế nào** với bạn. Hai loại
câu bổ sung cho nhau:

- Khi **lịch sử học tiếp** (Markov) chiếm phần lớn điểm, như #1 ở trên (21,79 / 23,89), lý do chính nằm ở câu Markov của
  mục 6.2 (424/932 lượt học tiếp). Các câu hồ sơ khi đó chỉ cho biết khóa có hợp hồ sơ hay không.
- Khi **nội dung** (BGE-M3 + BM25) chiếm phần lớn, thường là người mới có hồ sơ nhưng chưa học khóa nào nên λ = 0, các
  câu hồ sơ phản ánh sát lý do xếp hạng.
- Câu hồ sơ dùng phép đo đơn giản, kiểm tra được bằng tay: cosine chunk gần nhất và hạng. Phép đo này có cùng nguồn với
  18 ô hồ sơ của XGBoost (cùng vector BGE-M3, cùng từ điển BM25), nhưng **không phải** giá trị XGBoost đã dùng để chấm
  điểm. Vì thế một khóa có thể đứng hạng cao mà câu hồ sơ ghi "chỉ liên quan thấp". Ví dụ: *Science of Exercise* lên
  hạng #8 nhờ Markov (z 5,18) dù z BM25 âm (−0,43) – xa ngành Data Science.

## 12. Định dạng JSON (`items[].why`)

```json
{
  "kind": "field",
  "label": "Ngành học",
  "text": "Ngành học “Data Science, General”: khá sát với …",
  "evidence": { "profile_chunk": "field", "name": "Data Science, General",
                "cosine": 0.703, "rank": 220, "n": 4110, "beat_percent": 94, "doc_chunk": "skills",
                "terms": ["analytics", "mathematics", "data", "analysis"] }
}
```

| `kind` | `ok` | `evidence` |
|---|---|---|
| `score` | – | `value` (số quyết định hạng), `display` (chuỗi hiện trên thẻ), `score`, `score_rank` (p), `final_rank` (r), `held_back` (số khóa điểm cao hơn bị loại, theo lý do), `learners`, `contribution` (trọng số × z theo thành phần, cộng lại = `score`) |
| `popularity` | – | như `score` nhưng `value` = số lượt học, không có `contribution` |
| `field` / `career` / `interests` | – | `profile_chunk`, `name`, `cosine`, `rank`, `n`, `beat_percent` (X), `doc_chunk`, `terms`, `matched_tags` (chỉ sở thích) |
| `history` (nội dung) | – | `from_idx`, `from_course`, `cosine`, `shared_skills` |
| `history` (Markov) | – | `from_course`, `transitions` (M), `out_transitions` (t), `probability` (P), `next_rank`, `n_next`, `recency_weight`, `share`, `n_u`, `lambda` |
| `prereq` | `true` / `false` | `required`, `met`, `missing` |
| `series` | `true` / `false` | `series`, `position`, `total`, `previous`, `previous_idx`, `previous_learned` |

Response cũng có `popularity_only` (true khi danh sách xếp thuần theo độ phổ biến) và `cold_start` (true khi chưa có
lịch sử học).

## 13. Các trường giải thích khác trong API

Các trường dưới đây vẫn được trả về để phân tích và kiểm thử, nhưng **không hiện ở panel**:

| Trường | Nội dung |
|---|---|
| `components` | Từng thành phần: trọng số, điểm thô, z, `contribution = trọng số × z`. Tổng contribution = `score` (`test_formula_and_contributions_consistency`). |
| `reasons[]` | Bằng chứng mức mô hình: câu Markov, các ô 54 có giá trị SHAP dương lớn nhất (TreeSHAP của XGBoost, cộng lại đúng bằng đầu ra XGBoost), `scripts/manual_rec_test.py report` dùng trường này. |
| `summary` | Thành phần đóng góp nhiều nhất, tỉ lệ đóng góp dương |
| `display_value` | Con số hiện dưới vòng hạng trên thẻ: `{kind: score\|learners, label, value, text}` (mục 11.4) |
| `rerank_detail` | `score_rank` (hạng theo điểm trong mọi khóa chưa học), `held_back` (số khóa điểm cao hơn bị loại, theo lý do) |
| `profile_similarity`, `profile_percentile`, `career_alignment` | Trung bình cosine hồ sơ × 6 chunk; cosine mô tả nghề × {skills, learn, description} |
| `skills_to_gain`, `missing_prerequisite_skills`, `interests_matched` | Kỹ năng mới sẽ học; kỹ năng đầu vào còn thiếu; chủ đề trùng sở thích (badge trên thẻ) |

## 14. Kiểm chứng

| Test (`backend/tests/test_hybrid.py`) | Kiểm tra |
|---|---|
| `test_cold_start_without_profile_falls_back_to_popularity` | Tài khoản trống: `popularity_only`; thứ tự = 10 khóa **hợp lệ** nhiều lượt học nhất, giảm dần; câu đầu tiên là `popularity`; không có khóa giữa chuỗi / khóa có yêu cầu kỹ năng |
| `test_why_one_sentence_per_filled_profile_field` (5 tổ hợp) | Mỗi trường hồ sơ đã điền có **đúng một** câu, trường chưa điền không có câu; đúng 1 câu `prereq`; không có câu `popularity` / `history`; câu đầu là `score`, dạng gọn "Điểm Hybrid = x" (không λ, không "bị loại"), có "xếp #r" đúng hạng, tổng đóng góp trong evidence = điểm; câu hồ sơ ghi đúng "hơn X%" và 1 ≤ hạng ≤ N |
| `test_display_value_decreases_with_rank_in_every_mode` (4 chế độ) | Con số trên thẻ giảm dần theo #1, #2, …; hai điểm khác nhau không hiện trùng; câu Xếp hạng bắt đầu bằng "Điểm", chứa con số đó, chứa "xếp #r"; chỉ #1 có "cao nhất"; không nhắc khóa #r+1, không có "z-score" |
| `test_rerank_rules_hold` | Mọi khóa Top-10 đủ điều kiện chuỗi và kỹ năng; `position_before_rerank` tăng dần và điểm giảm dần (luật chỉ loại, không đảo thứ tự) |
| `test_why_history_prereq_and_series` | Có lịch sử thì có câu `history`; chuỗi: khóa thứ 3 khi đã học khóa 2 → ✅, vị trí 3, khóa trước đúng; khi chưa học khóa 2 → ⚠️ "CHƯA"; câu tiên quyết đếm đúng số thiếu |
| `test_api.py::test_dataset_user_hybrid_and_compare` | Endpoint compare trả bảng `ranking` cho tab Compare – khóa Top-K trùng đúng id, hạng, điểm hiển thị và câu “Xếp hạng” với `/api/recommendations` |

Cách chạy toàn bộ test và kết quả lần chạy gần nhất: [TESTING.md](TESTING.md).

Các số trong mục 5, 6 và 10 được in lại từ engine đang phục vụ, bằng script chạy trên người dùng 1068.

## 15. Hạn chế đã biết

- **Cosine tuyệt đối khó đọc.** Cosine BGE-M3 dồn trong khoảng 0,37–0,76, nên mức chữ dựa vào "hơn X%". X% và hạng là
  vị trí **tương đối trong catalog hiện tại**: thêm hoặc bớt khóa thì X% đổi dù cosine không đổi.
- **Bỏ khóa thay thế, MMR và ưu tiên cấp độ (13/12/2026)** để hạng hiển thị luôn trùng thứ tự điểm. Hệ quả: danh sách
  có thể lặp chủ đề (vd. nhiều khóa Excel liền nhau) và có thể có khóa Advanced trước khóa Beginner. Các chỉ số
  nDCG/HR báo cáo không đổi vì được đo trên thứ tự điểm, trước bước lọc.
- **Chunk gần nhất thường là "kỹ năng đạt được".** Chunk này là danh sách kỹ năng ngắn và dày thuật ngữ, nên dễ gần với
  định nghĩa ngành / mô tả nghề. Chunk tên khóa thường có cosine thấp nhất vì quá ngắn.
- **Từ khóa chung có thể là từ phổ thông** (data, analysis, business). Đó là phần giao thật trong từ điển BM25; idf
  thấp của các từ này đã đẩy chúng xuống cuối trong mỗi chunk, và danh sách từ khuôn mẫu chỉ lọc từ của văn phong khóa
  học.
- **Kỹ năng so nguyên văn.** "Python" và "Python Programming" là hai nhãn khác nhau. Bộ nhãn dùng chung nên trường hợp
  này hiếm (99,85% số lần xuất hiện của nhãn yêu cầu có khóa dạy đúng nhãn đó), nhưng vẫn có thể xảy ra.
- **Câu Markov phụ thuộc dữ liệu đang có.** Số lượt (M, t) đếm trên toàn bộ `interactions` hiện tại, nên thay đổi khi có
  người học mới. Khóa ít người học (vd. khóa Udemy mới thêm) hầu như không có câu Markov.
- **Câu hồ sơ không phải phân rã điểm** (mục 11.5). Thành phần nào quyết định thứ hạng thì xem bảng z
  (λ formula · z-score blend) ở tab Compare.
