# Hiệu năng và tốc độ xử lý

> **Nhánh `catalog-278`:** các ví dụ số và số đo trong tài liệu này được đo trên bản **4.114 khóa** (nhánh `main`,
> công thức λ có trần λmax = 0,4). Cách tính không đổi; trên bản 278 khóa (λmax = 0,55, μ = 100, điểm là z chuẩn hóa về
> (−1; 1)) các con số khác. Số liệu của bản 278 khóa: [CATALOG_278.md](CATALOG_278.md) và [DEMO.md](DEMO.md).
> Các tối ưu áp dụng ngày 25/12/2026 (số phiên bản dữ liệu, dựng Markov nhanh, OpenBLAS 1 luồng, gzip) và số đo
> trước/sau trên bản 278 khóa nằm ở [mục 11.3](#113-đã-áp-dụng-25122026).

Tài liệu này trình bày **số đo thật** về tốc độ xử lý của CourseRec AI: khởi động, mã hóa BGE-M3, BM25, một lần gợi
ý, truy vấn PostgreSQL + pgvector, API qua HTTP và tải đồng thời. Mỗi chỉ số đều kèm ý nghĩa và cách đọc.

- **Đo ngày:** 22/12/2026.
- **Mô hình:** `hybrid-lambda-20261220-213451`.
- **Script:** [backend/scripts/benchmark_perf.py](../backend/scripts/benchmark_perf.py).
- **Số liệu gốc (JSON):** `backend/logs/benchmark/perf_inproc_20261222_200249.json`,
  `perf_http_20261222_201408.json` và `perf_http_blas1_20261222_201952.json`.

> **Đọc nhanh:** mục 13 gom các chỉ số cần nhớ và câu trả lời ngắn cho các câu hỏi hội đồng hay hỏi về tốc độ,
> embedding và khả năng mở rộng. Mục 0–12 là số đo chi tiết để tra cứu khi bị hỏi sâu.

## Mục lục

0. [Tóm tắt](#0-tóm-tắt)
1. [Môi trường và phương pháp đo](#1-môi-trường-và-phương-pháp-đo)
2. [Ý nghĩa các chỉ số](#2-ý-nghĩa-các-chỉ-số)
3. [Khởi động hệ thống](#3-khởi-động-hệ-thống)
4. [Mã hóa BGE-M3 (embedding)](#4-mã-hóa-bge-m3-embedding)
5. [BM25 (vector thưa)](#5-bm25-vector-thưa)
6. [Một lần gợi ý bên trong engine](#6-một-lần-gợi-ý-bên-trong-engine)
7. [Dựng lại Markov khi có lượt học mới](#7-dựng-lại-markov-khi-có-lượt-học-mới)
8. [PostgreSQL + pgvector](#8-postgresql--pgvector)
9. [API đầu cuối qua HTTP](#9-api-đầu-cuối-qua-http)
10. [Tải đồng thời](#10-tải-đồng-thời)
11. [Đánh giá, điểm nghẽn và hướng cải thiện](#11-đánh-giá-điểm-nghẽn-và-hướng-cải-thiện)
12. [Cách đo lại](#12-cách-đo-lại)
13. [Kết luận: chỉ số cần nhớ và câu hỏi thường gặp](#13-kết-luận-chỉ-số-cần-nhớ-và-câu-hỏi-thường-gặp)

---

## 0. Tóm tắt

| Chỉ số | Giá trị (trung vị p50) | Ý nghĩa ngắn |
|---|---:|---|
| Máy chủ nhận request sau khi khởi động | 5,1 s | Từ lúc chạy uvicorn đến khi `/api/health` trả lời |
| Engine gợi ý sẵn sàng | 19,7 s | Nạp vector, BM25, XGBoost, dựng Markov từ 359.640 lượt học |
| Mã hóa 1 đoạn 16 token / 512 token (BGE-M3, CPU) | 254 ms / 2,18 s | Thời gian biến 1 đoạn văn thành vector 1.024 chiều |
| Mã hóa 3 chunk hồ sơ (ngành, nghề, sở thích) | 1,19 s | Việc làm khi người học đổi hồ sơ |
| Mã hóa lại toàn bộ 20.931 chunk khóa học | ≈ 6,3 giờ (ngoại suy) | Chỉ làm khi dựng mô hình; nhờ bộ đệm nên không lặp lại |
| Gợi ý qua API: người mới / có hồ sơ / 1 khóa / 9 khóa | 397 / 565 / 732 / 828 ms | Toàn bộ request `GET /api/recommendations` |
| Gợi ý đầu tiên ngay sau khi bấm *Completed* | 3,7 s | Thêm thời gian dựng lại ma trận Markov (≈ 3 s) |
| Tab Compare (4 chế độ), 9 khóa | 1,23 s | Một lần tính điểm, 4 lần lọc + giải thích |
| Trang danh sách / chi tiết khóa học | 15 / 6 ms | Truy vấn SQL thường |
| Tìm ngành CIP / nghề O\*NET theo chữ gõ | 327 / 493 ms | Gồm mã hóa câu gõ bằng BGE-M3 + pgvector |
| Truy vấn kNN pgvector trên 4.114 vector tên khóa | 24,7 ms | Quét tuần tự (chưa cần chỉ mục ANN) |
| Thông lượng gợi ý, 1 / 4 / 8 request đồng thời | 0,94 / 0,42 / 0,19 req/s | Giảm khi tăng tải: OpenBLAS tranh CPU (mục 10) |
| … nếu đặt `OPENBLAS_NUM_THREADS=1` | 0,93 / 1,60 / 1,79 req/s | Tăng tới 9,4 lần ở 8 request đồng thời |

Kết luận ngắn:
- Với **một người dùng**, mọi thao tác thường ngày đều dưới 1 giây.
- Hai trường hợp vượt 1 giây là Compare và gợi ý ngay sau *Completed*. Cả hai vẫn dưới 4 giây.
- Điểm yếu thật sự là **tải đồng thời**: ở cấu hình hiện tại, nhiều người cùng xin gợi ý thì hệ thống chậm đi rõ rệt.
  Nguyên nhân đã đo được; cách khắc phục đã áp dụng từ 25/12/2026 (mục 10, 11.3).

---

## 1. Môi trường và phương pháp đo

### 1.1 Phần cứng và phần mềm

| Thành phần | Giá trị |
|---|---|
| CPU | AMD Ryzen 5 PRO 5650U, 6 nhân / 12 luồng, xung cơ bản 2,3 GHz (laptop) |
| RAM | 14,8 GB |
| GPU | Không dùng: PyTorch bản CPU (`torch 2.15.0+cpu`), 6 luồng tính toán |
| Hệ điều hành | Windows 11 |
| Python / thư viện | Python 3.11.9 · sentence-transformers 6.3.0 · transformers 5.23.0 · XGBoost 3.2.0 · NumPy (OpenBLAS 12 luồng) |
| CSDL | PostgreSQL 17.10 + pgvector 0.8.7, cùng máy (localhost) |
| Máy chủ web | uvicorn 1 tiến trình (giống `run.bat`), cổng riêng 8765 |

### 1.2 Quy mô dữ liệu lúc đo

| Đối tượng | Số lượng | Dung lượng trên đĩa (gồm chỉ mục) |
|---|---:|---:|
| Khóa học | 4.114 | 16,3 MB |
| Chunk khóa học (6 loại) | 20.931 | 17,2 MB |
| Vector BGE-M3 của chunk khóa (1.024 chiều) | 20.931 | 113,2 MB |
| Vector BM25 của chunk khóa (`sparsevec`, 210.215 chiều) | 20.931 | 17,6 MB |
| Vector BGE-M3 của chunk hồ sơ | 17.951 | 98,7 MB |
| Người dùng | 78.514 | 24,6 MB |
| Lượt học (*completed*) | 359.640 | 59,0 MB (bảng `interactions`) |
| Lượt chuyển Markov (A → B) | 281.127 | dựng trong RAM |
| Toàn bộ CSDL | | 439 MB |

### 1.3 Cách đo

- **Đồng hồ:** `time.perf_counter()` của Python, độ phân giải dưới micro giây.
- **Khởi động nóng (warm-up):** mỗi phép đo chạy 1–2 lần trước rồi mới tính, để loại thời gian nạp lần đầu (bộ đệm
  đĩa, biên dịch JIT, kết nối CSDL). Trường hợp lần đầu đáng quan tâm (khởi động, request sau *Completed*) được đo
  riêng.
- **Số lần lặp (n):** 30 cho phần lớn phép đo; 10–15 cho thao tác chậm; 3 cho mã hóa văn bản dài trên 1.000 token. n
  ghi kèm trong từng bảng.
- **Ba lớp đo:**

  | Lớp | Đo gì | Không gồm |
  |---|---|---|
  | Trong tiến trình | Chỉ phần tính toán: hàm `recommend`, `encode`… | Mạng, HTTP, đọc ghi CSDL của request |
  | Phía máy chủ | Header `X-Response-Time-ms` do middleware ghi: từ lúc FastAPI nhận request đến lúc trả response | Mạng |
  | Phía client | Từ lúc gửi đến lúc nhận xong response (httpx, localhost) | — |

  Trên localhost, client chậm hơn máy chủ khoảng 1–2 ms.
- **CSDL:** `EXPLAIN (ANALYZE)` lấy *Execution Time* do PostgreSQL tự đo.
- **Không làm hỏng dữ liệu:**
  - Phần HTTP dùng tài khoản đo `bench_*@example.com` và xóa khi xong (khóa ngoại `ON DELETE CASCADE`).
  - Sau mỗi lần chạy, số lượt học trong `interactions` khớp đúng trước khi đo (359.643 dòng).
  - Script không ghi bộ đệm vector.
- **Sai số:** đây là laptop, xung CPU thay đổi theo nhiệt và chế độ nguồn. Cùng một phép đo, giữa hai lần chạy chênh
  khoảng ±5–10%. Ví dụ: gợi ý cho người có 9 khóa là 828 ms ở lần đo này và 899 ms ở lần đo kia. Nên đọc theo bậc độ
  lớn và tỉ lệ, không nên đọc từng mili giây.

---

## 2. Ý nghĩa các chỉ số

### 2.1 Độ trễ (latency)

**Độ trễ** là thời gian từ lúc bắt đầu đến lúc xong *một* việc, đơn vị ms (1 s = 1.000 ms). Đo nhiều lần sẽ ra một
phân phối, nên tài liệu dùng các thống kê sau:

| Chỉ số | Định nghĩa | Cách đọc |
|---|---|---|
| **mean** (trung bình) | Tổng / số lần | Dễ bị kéo lên bởi vài lần chậm bất thường |
| **p50** (trung vị) | 50% số lần nhanh hơn giá trị này | "Thường thì mất bao lâu"; chỉ số chính của tài liệu |
| **p95** | 95% số lần nhanh hơn | Trải nghiệm của 1/20 lần xấu nhất; quan trọng cho cảm nhận "đôi khi chậm" |
| **p99** | 99% số lần nhanh hơn | Đuôi phân phối. Với n = 30 thì p99 gần như bằng max, chỉ để tham khảo |
| **max** | Lần chậm nhất | Thường do yếu tố ngoài (hệ điều hành, dọn rác bộ nhớ) |
| **std** (độ lệch chuẩn) | Mức dao động quanh mean | Nhỏ nghĩa là ổn định |

> **Ví dụ.** Gợi ý cho người có 4 khóa đo 30 lần: p50 = 718 ms, mean = 781 ms, p95 = 1.047 ms, max = 1.902 ms. Thường
> mất khoảng 0,7 s; 1/20 lần mất hơn 1 s. Mean cao hơn p50 vì vài lần chậm bất thường kéo lên, nên p50 phản ánh "thường
> ngày" tốt hơn.

### 2.2 Thông lượng (throughput)

**Thông lượng** là số việc xong *trong một đơn vị thời gian*:

- **req/s:** số request API mỗi giây;
- **chunk/s:** số đoạn văn mã hóa được mỗi giây;
- **token/s:** số token xử lý mỗi giây.

Độ trễ và thông lượng là hai chuyện khác nhau. Một request mất 0,8 s nghĩa là thông lượng **tối đa 1,25 req/s nếu xử
lý lần lượt**. Nếu xử lý song song tốt, thông lượng có thể cao hơn nhiều.

### 2.3 Tải đồng thời (concurrency)

**Mức đồng thời c** là số request đang chờ xử lý *cùng lúc*, tương đương c người bấm cùng lúc. Một hệ thống tốt có
thông lượng tăng khi c tăng (cho tới khi dùng hết CPU), còn độ trễ tăng chậm. Nếu thông lượng **giảm** khi c tăng thì
có tài nguyên bị tranh chấp (mục 10).

### 2.4 Khởi động lạnh và nóng

- **Khởi động lạnh (cold):** lần đầu, phải nạp mô hình, đọc dữ liệu, dựng ma trận.
- **Nóng (warm):** các lần sau, mọi thứ đã nằm sẵn trong RAM.

Ở hệ thống này, request gợi ý **đầu tiên sau khi có lượt học mới** cũng là một kiểu "lạnh", vì phải dựng lại ma trận
Markov (mục 7).

### 2.5 Các chỉ số riêng của embedding

| Chỉ số | Ý nghĩa |
|---|---|
| **Token** | Đơn vị văn bản mô hình xử lý (một từ, một phần của từ hoặc dấu câu). Đếm bằng bộ tách từ của BGE-M3, gồm 2 token đặc biệt đầu và cuối. Một từ tiếng Anh xấp xỉ 1,3 token |
| **Độ dài tối đa (max length)** | Số token tối đa mô hình đọc: 2.048 cho chunk khóa học và hồ sơ, 512 cho câu gõ tìm ngành/nghề. Phần dài hơn bị **cắt bỏ** |
| **Batch size** | Số đoạn văn đưa vào mô hình trong một lần gọi |
| **Padding** | Trong một batch, mọi đoạn bị độn cho dài bằng đoạn dài nhất. Đoạn ngắn đi chung với đoạn dài thì phải tính cả phần độn vô ích (mục 4.4) |
| **Số chiều (dimension)** | Độ dài vector: 1.024 số thực, mỗi số 4 byte, nên mỗi vector 4 KB |
| **Tham số (parameters)** | Số trọng số của mô hình: BGE-M3 có 567,8 triệu, khoảng 2,3 GB ở dạng float32 |

### 2.6 Các chỉ số riêng của BM25 (vector thưa)

| Chỉ số | Ý nghĩa |
|---|---|
| **Số chiều (vocab)** | Số từ trong từ điển: 210.215. Mỗi từ là một chiều |
| **nnz** (*number of non-zeros*) | Số phần tử khác 0 của vector, tức số từ khác nhau có trong đoạn văn. Chi phí tính toán tỉ lệ với nnz, không tỉ lệ với 210.215 |
| **Mật độ (density)** | nnz / số chiều. Càng nhỏ càng "thưa" |

### 2.7 Bộ nhớ

| Chỉ số | Ý nghĩa |
|---|---|
| **Working set** | Lượng RAM vật lý tiến trình đang chiếm, theo Windows. Có thể giảm khi hệ điều hành thu hồi trang ít dùng |
| **Peak working set** | Mức cao nhất từng đạt. Dùng để biết máy cần bao nhiêu RAM cho lúc căng nhất |

### 2.8 Truy vấn CSDL

| Chỉ số | Ý nghĩa |
|---|---|
| **Execution Time** | Thời gian PostgreSQL thực thi truy vấn, không gồm mạng và chuyển kết quả về Python |
| **Seq Scan** | Đọc lần lượt mọi dòng của bảng. Với vector, đây là tìm kiếm **chính xác** (không bỏ sót) |
| **Index Scan** | Dùng chỉ mục để nhảy thẳng tới dòng cần. Chỉ mục **ANN** (HNSW, IVFFlat) là chỉ mục xấp xỉ cho vector: nhanh hơn trên tập lớn nhưng có thể bỏ sót kết quả |

### 2.9 Ngưỡng cảm nhận của người dùng

Tài liệu dùng ba ngưỡng kinh điển về thời gian phản hồi giao diện (Nielsen, *Usability Engineering*, 1993) để đánh giá:

| Ngưỡng | Cảm nhận |
|---|---|
| ≤ 0,1 s | Tức thì |
| ≤ 1 s | Có nhận ra chờ nhưng mạch suy nghĩ không bị ngắt |
| ≤ 10 s | Giới hạn giữ được sự chú ý; quá mức này cần thanh tiến trình |

---

## 3. Khởi động hệ thống

Khi chạy `run.bat`, uvicorn mở cổng ngay. Mô hình được nạp trong một luồng nền (`_warmup` trong `app/main.py`), nên
trang web dùng được trước khi engine sẵn sàng; góc trái dưới hiện **AI engine ready** khi xong.

| Mốc (tính từ lúc chạy uvicorn) | Lần đo chính | Lần đo với BLAS 1 luồng | Lần chạy thử đầu tiên (bộ đệm đĩa lạnh) |
|---|---:|---:|---:|
| Máy chủ trả lời `/api/health` | 5,1 s | 5,6 s | 5,5 s |
| Engine gợi ý sẵn sàng | 19,7 s | 24,0 s | 22,8 s |
| Hai bộ mã hóa BGE-M3 sẵn sàng | 26,6 s | 31,9 s | 49,7 s |

Mốc "bộ mã hóa sẵn sàng" phụ thuộc mạnh vào việc 2,3 GB trọng số đã nằm trong bộ đệm đĩa của Windows hay chưa. Lần
đầu sau khi bật máy có thể gần 50 giây.

**Phân rã thời gian nạp engine** (đo trong tiến trình, tổng 15,9 s):

| Bước | Thời gian | Việc làm |
|---|---:|---|
| `load_bundle` | 12,85 s | Đọc 20.931 vector 1.024 chiều và 20.931 vector BM25 từ PostgreSQL, dựng ma trận NumPy / SciPy, nạp 2 mô hình XGBoost, kiểm sha256 artifact |
| `markov_model` | 2,73 s | Đọc 359.640 lượt học, sắp theo người và ngày, đếm 281.127 lượt chuyển |
| `popularity` | 0,15 s | Đếm số lượt học mỗi khóa |
| `catalog` | 0,07 s | Đọc thông tin 4.114 khóa |
| Khởi tạo `HybridEngine` | 0,09 s | Dựng chuỗi khóa, kỹ năng đầu vào |

Bước chậm nhất là chuyển 20.931 vector từ PostgreSQL sang Python. Đây là cái giá của việc lưu vector trong CSDL thay
vì file nhị phân. Đổi lại, dữ liệu và mô hình luôn khớp nhau (xem [TECH_STACK.md §4](TECH_STACK.md)).

**Bộ nhớ:**

| Thời điểm | Working set | Peak |
|---|---:|---:|
| Máy chủ sau khởi động (engine + 2 bộ mã hóa) | 1.074 MB | 1.728 MB |
| Máy chủ sau toàn bộ phép đo HTTP | 1.867 – 2.304 MB | 2.602 MB |
| Ma trận vector BGE-M3 của khóa học trong RAM | 96,4 MB | |
| Ma trận BM25 (thưa) trong RAM | 14,4 MB | |

Trong tiến trình đo, nạp BGE-M3 chỉ làm working set tăng từ 464 MB lên 802 MB, ít hơn nhiều so với 2,3 GB trọng số. Lý
do: Windows chỉ đưa vào RAM phần trọng số đã được đọc tới. Khi mã hóa văn bản dài theo batch, peak của tiến trình đo lên tới 3,5 GB, vì phần
tính attention cần thêm bộ nhớ trung gian. Máy 8 GB RAM chạy được, nhưng 16 GB thoải mái hơn.

---

## 4. Mã hóa BGE-M3 (embedding)

**Mô hình:** `BAAI/bge-m3`, kiến trúc XLM-RoBERTa-large, **567,8 triệu tham số**, chạy trên CPU. Vector ra có 1.024
chiều, chuẩn hóa L2. Nạp từ bộ đệm HuggingFace mất **4,4 s** (khi tiến trình đã khởi động sẵn).

### 4.1 Độ dài các chunk khóa học (token)

Tách từ toàn bộ 20.931 chunk mất 4,8 s.

| Chunk | Số chunk | Trung bình | p50 | p95 | Max | % bị cắt ở 2.048 |
|---|---:|---:|---:|---:|---:|---:|
| title | 4.114 | 10,8 | 10 | 18 | 35 | 0 |
| prereq | 2.207 | 36,4 | 25 | 87 | 118 | 0 |
| skills | 4.100 | 58,7 | 59 | 92 | 118 | 0 |
| learn | 2.283 | 63,2 | 58 | 110 | 678 | 0 |
| description | 4.114 | 255,5 | 232 | 504 | 2.486 | 0,02 |
| syllabus | 4.113 | 709,3 | 611 | 1.630 | 9.565 | 2,5 |

Tổng cộng 4,4 triệu token (sau khi cắt). Chỉ 2,5% chunk *syllabus* dài hơn 2.048 token và bị cắt phần đuôi.

### 4.2 Độ trễ mã hóa 1 đoạn văn theo độ dài

Đo trên chunk thật có độ dài gần mức mục tiêu nhất, batch = 1.

| Số token | Chunk mẫu | n | p50 | p95 | ms / token |
|---:|---|---:|---:|---:|---:|
| 16 | title | 10 | 254 ms | 298 ms | 15,9 |
| 64 | learn | 10 | 408 ms | 431 ms | 6,4 |
| 128 | description | 10 | 615 ms | 652 ms | 4,8 |
| 256 | description | 10 | 1,09 s | 1,12 s | 4,2 |
| 512 | description | 10 | 2,18 s | 2,21 s | 4,3 |
| 1.024 | syllabus | 3 | 4,46 s | 4,51 s | 4,4 |
| 2.048 | syllabus | 3 | 10,66 s | 10,79 s | 5,2 |
| 4.105 (cắt còn 2.048) | syllabus | 3 | 10,89 s | 12,08 s | 5,3 |

Cách đọc:

- **Có chi phí cố định khoảng 0,2 s mỗi lần gọi.** Kể cả đoạn 16 token cũng mất 254 ms, vì mô hình vẫn phải chạy qua
  đủ 24 lớp Transformer với 568 triệu tham số. Vì vậy đoạn ngắn có ms/token cao.
- **Từ 128 đến 1.024 token, thời gian tăng gần tuyến tính** theo độ dài: khoảng 4,2–4,8 ms mỗi token.
- **Ở 2.048 token, chi phí mỗi token tăng lên 5,2 ms.** Phép attention có chi phí tăng theo *bình phương* độ dài, và ở
  đoạn dài phần này bắt đầu chiếm đáng kể.
- **Văn bản dài hơn 2.048 token không chậm thêm**, vì bị cắt ở 2.048 trước khi vào mô hình.

### 4.3 Các tác vụ mã hóa thực tế của web

| Tác vụ | Khi nào xảy ra | Số token | p50 | p95 |
|---|---|---|---:|---:|
| 3 chunk hồ sơ (nghề 90, ngành 67, sở thích 11 token) | Lưu hồ sơ với ngành, nghề hoặc sở thích mới | 168 | 1,19 s | 1,31 s |
| Câu gõ tìm ngành / nghề (`data scientist`, độ dài tối đa 512) | Mỗi lần người học gõ vào ô tìm ngành / nghề | 4 | 177 ms | 238 ms |
| Tra bộ đệm sha1 (văn bản đã mã hóa trước đó) | Chunk khóa học khi dựng mô hình; văn bản hồ sơ trùng | — | 0,02 ms | 0,02 ms |

Bộ đệm theo mã băm sha1 (`artifacts/cache/bge_m3_chunks.npz`) nhanh hơn mã hóa lại khoảng **60.000 lần**. Đó là lý do
dựng lại mô hình không phải mã hóa lại 20.931 chunk. Ngoài ra, khi người học lưu hồ sơ, chỉ chunk có nội dung đổi mới
được mã hóa: hệ thống so `content_sha1`.

### 4.4 Thông lượng theo batch size

Mẫu ngẫu nhiên phân tầng 96 chunk (tỉ lệ theo số chunk mỗi loại, seed 42), tổng 20.176 token:

| Batch size | Thời gian | chunk/s | token/s | ms / chunk |
|---:|---:|---:|---:|---:|
| **1** | 103,0 s | **0,93** | **195,9** | 1.073 |
| 4 | 110,9 s | 0,87 | 182,0 | 1.155 |
| 16 | 228,4 s | 0,42 | 88,3 | 2.379 |

Batch càng lớn thì **càng chậm**, ngược với kinh nghiệm trên GPU. Nguyên nhân là padding: chunk dài ngắn rất khác nhau
(tên 11 token, syllabus 709 token). Trong một batch 16 chunk, mọi chunk bị độn cho dài bằng chunk dài nhất, nên CPU phải
tính cả phần độn vô ích. Phần độn lại làm attention (chi phí bình phương) nặng thêm. CPU vốn đã dùng hết 6 luồng cho
mỗi phép nhân ma trận, nên batch lớn không đem lại thêm song song.

**Ước lượng mã hóa lại toàn bộ danh mục:** 20.931 chunk / 0,93 chunk/s ≈ **375 phút ≈ 6,3 giờ** trên laptop này. Đây
là số ngoại suy từ mẫu 96 chunk, không phải số đo trọn vẹn. Việc này chỉ xảy ra khi đổi mô hình embedding hoặc mất bộ
đệm.

---

## 5. BM25 (vector thưa)

| Chunk | nnz trung bình | nnz max |
|---|---:|---:|
| title | 6,8 | 18 |
| prereq | 26,5 | 83 |
| learn | 41,7 | 293 |
| skills | 42,3 | 86 |
| description | 136,1 | 1.031 |
| syllabus | 234,2 | 1.416 |

- **Mật độ trung bình:** 0,0427%. Một chunk *description* chỉ có khoảng 136 trên 210.215 phần tử khác 0, nên lưu dạng
  thưa (`sparsevec` trong CSDL, CSR trong RAM) gọn hơn hàng nghìn lần so với lưu đủ chiều.
- **Toàn bộ 6 ma trận BM25 trong RAM:** 14,4 MB. Cùng 20.931 chunk, ma trận BGE-M3 chiếm 96,4 MB.
- **Vector truy vấn của chunk nghề** (mô tả O\*NET *Data Scientists*): 75 từ khác 0.

Thời gian tính BM25 nằm trong bước "54 ô từ vựng" của mục 6. Phần hồ sơ (18 ô) mất khoảng 60 ms, phần lịch sử (36 ô)
tăng theo số khóa đã học.

---

## 6. Một lần gợi ý bên trong engine

Đo trong tiến trình, n = 30, Top-10, chế độ Hybrid; không gồm HTTP và đọc ghi CSDL của request. Sáu nhóm người học:

| Nhóm | Người học | Số khóa đã học | Hồ sơ | n_u | λ |
|---|---|---:|---|---:|---:|
| Trống | Tài khoản mới | 0 | Không | 0 | 0 |
| Chỉ hồ sơ | Hồ sơ của người học demo 1 | 0 | Có | 0 | 0 |
| 1 khóa | Như bước 5 của [DEMO.md](DEMO.md): hồ sơ demo 1 + *Tools for Data Science* | 1 | Có | 1.629 | 0,3881 |
| 4 khóa | User 1068 (ví dụ xuyên suốt của [DATABASE.md §5](DATABASE.md)) | 4 | Có | 1.090,75 | 0,3825 |
| 9 khóa | Người học demo 1 (`learner217905228`) | 9 | Có | 2.363,9 | 0,3917 |
| Nhiều nhất | User 50322, người học nhiều khóa nhất | 296 | Không | 42,5 | 0,1839 |

Các giá trị λ trùng với DEMO.md (0,388) và DATABASE.md (0,3825), cho thấy engine lúc đo giống engine lúc phục vụ.

### 6.1 Tổng thời gian và phân rã

| Nhóm | p50 tổng | p95 tổng | Tính điểm | Ghép công thức λ | Lọc điều kiện | Sinh giải thích |
|---|---:|---:|---:|---:|---:|---:|
| Trống | 274 ms | 305 ms | 143 ms | 2,2 ms | 0,3 ms | 129 ms |
| Chỉ hồ sơ | 493 ms | 699 ms | 239 ms | 2,8 ms | 0,2 ms | 251 ms |
| 1 khóa | 625 ms | 779 ms | 405 ms | 2,7 ms | 0,4 ms | 212 ms |
| 4 khóa | 718 ms | 1.047 ms | 502 ms | 2,7 ms | 0,2 ms | 215 ms |
| 9 khóa | 712 ms | 1.296 ms | 501 ms | 2,7 ms | 0,3 ms | 208 ms |
| 296 khóa | 1.785 ms | 2.495 ms | 1.589 ms | 2,7 ms | 1,7 ms | 165 ms |

- **Tính điểm:** Markov + 2 × 54 ô + 2 mô hình XGBoost + z-score.
- **Ghép công thức λ:** trộn ba điểm z.
- **Lọc điều kiện:** chuỗi khóa, kỹ năng đầu vào, khóa ẩn, khóa trùng.
- **Sinh giải thích:** các câu của panel *Why this course* cho 10 khóa, gồm giá trị SHAP của XGBoost.

### 6.2 Chi tiết bước tính điểm (p50)

| Bước | Trống | Chỉ hồ sơ | 1 khóa | 4 khóa | 9 khóa | 296 khóa |
|---|---:|---:|---:|---:|---:|---:|
| Markov (`P[hidx]` × trọng số) | 0 | 0 | 0,08 ms | 0,09 ms | 0,11 ms | 2,3 ms |
| 54 ô BM25 | 8 ms | 69 ms | 184 ms | 239 ms | 196 ms | 680 ms |
| 54 ô BGE-M3 | 8 ms | 36 ms | 76 ms | 148 ms | 131 ms | 771 ms |
| XGBoost BM25 (4.114 khóa × 54 ô) | 53 ms | 52 ms | 47 ms | 49 ms | 46 ms | 46 ms |
| XGBoost BGE-M3 | 57 ms | 71 ms | 57 ms | 58 ms | 57 ms | 56 ms |
| z-score (mỗi họ) | 0,3 ms | 0,4 ms | 0,4 ms | 0,4 ms | 0,4 ms | 0,4 ms |

Cách đọc:

- **Markov gần như miễn phí** (dưới 3 ms ngay cả với 296 khóa): chỉ là lấy vài hàng của một ma trận thưa đã dựng sẵn
  rồi cộng có trọng số.
- **Phần đắt nhất là 54 ô so khớp.** 36 ô lịch sử phải so mỗi khóa đã học với cả 4.114 khóa, theo 6 × 6 cặp chunk:
  - với BGE-M3: nhân ma trận (số khóa đã học × 1.024) × (1.024 × 4.114);
  - với BM25: nhân ma trận thưa.

  Vì vậy thời gian tăng theo số khóa đã học: 9 khóa mất khoảng 330 ms, 296 khóa mất khoảng 1,45 s. Nhóm 4 khóa (user
  1068) lại chậm hơn nhóm 9 khóa một chút. Lý do: chi phí BM25 còn phụ thuộc số từ (nnz) trong các chunk của khóa đã
  học, không chỉ số khóa; và dao động giữa các lần đo (p95 của BM25 ở nhóm 4 khóa là 338 ms) lớn hơn chênh lệch.
- **XGBoost tốn khoảng 100–120 ms cố định:** chấm 4.114 khóa × 54 đặc trưng, mỗi họ một mô hình, không phụ thuộc người học.
- **Giải thích tốn 130–250 ms**, tức 30–50% thời gian với người học thông thường (9% với người học 296 khóa): tính SHAP
  và tìm từ khóa chung, khóa nguồn, bằng chứng chuyển tiếp cho 10 khóa.
- **Lọc điều kiện và ghép công thức gần như không đáng kể** (dưới 3 ms).

### 6.3 Tab Compare (4 chế độ)

| Nhóm | p50 | p95 |
|---|---:|---:|
| Trống | 415 ms | 461 ms |
| Chỉ hồ sơ | 889 ms | 1.125 ms |
| 1 khóa | 938 ms | 965 ms |
| 4 khóa | 1.037 ms | 1.468 ms |
| 9 khóa | 1.047 ms | 1.127 ms |
| 296 khóa | 1.943 ms | 2.076 ms |

Compare tính điểm **một lần** (`precomputed`) rồi lọc và giải thích cho 4 chế độ. Vì vậy nó chỉ chậm hơn một lần gợi ý
khoảng 1,1–1,8 lần, không phải gấp 4.

---

## 7. Dựng lại Markov khi có lượt học mới

Mỗi request gợi ý kiểm tra "dấu" của bảng `interactions` (số dòng, `updated_at` mới nhất, `id` lớn nhất). Nếu dấu đổi,
tức có người vừa bấm *Completed* hoặc *Not Learned*, engine dựng lại ma trận Markov và độ phổ biến từ toàn bộ lượt học.

| Phép đo | n | p50 | p95 |
|---|---:|---:|---:|
| Dựng lại Markov + độ phổ biến | 5 | 2,96 s | 3,19 s |
| … trong đó đọc 359.640 dòng ở PostgreSQL | 7 | 111 ms | 112 ms |
| Kiểm tra dấu `interactions_stamp` (mỗi request) | 50 | 85 ms | 156 ms |
| Request gợi ý đầu tiên sau *Completed* (HTTP, 1 khóa) | 1 | 3,73 s | |
| Request gợi ý đầu tiên sau 8 lượt *Completed* liên tiếp (HTTP) | 1 | 3,81 s | |

- Phần lớn 3 s nằm ở Python: chuyển 359.640 dòng thành DataFrame, sắp theo người và ngày, đếm lượt chuyển. Truy vấn SQL
  chỉ mất 0,11 s.
- Dựng lại **một lần cho nhiều lượt học**: 8 lượt *Completed* liên tiếp vẫn chỉ tốn một lần dựng ở request gợi ý kế
  tiếp (3,81 s, gần bằng 3,73 s của 1 lượt).
- Ai xin gợi ý đầu tiên sau một thay đổi bất kỳ trên toàn hệ thống sẽ chịu khoảng 3 s này, không riêng người vừa bấm.
- `interactions_stamp` đếm trên 360 nghìn dòng ở **mọi** request gợi ý, tốn khoảng 85 ms. Đây là một khoản cố định đáng
  kể (mục 11).

---

## 8. PostgreSQL + pgvector

`EXPLAIN (ANALYZE)`, n = 7 sau 1 lần làm nóng. Truy vấn vector dùng vector thật của hồ sơ người học demo 1.

| Truy vấn | Số dòng quét | Kế hoạch | p50 | p95 |
|---|---:|---|---:|---:|
| kNN BGE-M3: 10 tên khóa gần nhất (`<=>` cosine) | 4.114 | Seq Scan `course_chunk_embeddings`¹ | 24,7 ms | 25,7 ms |
| kNN BGE-M3 trên mọi chunk khóa | 20.931 | Seq Scan | 81,9 ms | 82,3 ms |
| BM25: 10 mô tả khớp nhất (`<#>` tích vô hướng `sparsevec`) | 4.114 | Seq Scan `course_chunk_lexical`¹ | 10,1 ms | 14,8 ms |
| kNN ngành CIP 2020 | 2.143 | Seq Scan `cip_programs` | 8,5 ms | 9,1 ms |
| kNN nghề O\*NET | 1.016 | Seq Scan `onet_occupations` | 4,0 ms | 4,8 ms |
| Lịch sử học của 1 người | 9 | Index Scan | 0,04 ms | 0,06 ms |
| Toàn bộ lượt học (nguồn Markov) | 359.640 | Seq Scan | 110,6 ms | 111,6 ms |
| Trang 1 danh sách khóa | 4.114 | Seq Scan + sắp xếp | 1,5 ms | 2,1 ms |

¹ Số đo trên lược đồ cũ (trước 25/12/2026). Từ khi rút gọn còn 19 bảng, hai cột này là `course_chunks.embedding` và `course_chunks.bm25`; truy vấn vẫn là quét tuần tự cùng số dòng ([DATABASE.md](DATABASE.md) §1.3).

Cách đọc:

- **Chưa có chỉ mục ANN** (HNSW / IVFFlat). Mọi truy vấn vector là quét **chính xác**, nên kết quả không bao giờ bỏ
  sót.
- **Thời gian tăng tuyến tính theo số vector:** khoảng 3,9 µs mỗi vector 1.024 chiều khi quét cả bảng (81,9 ms /
  20.931). Truy vấn chỉ lấy tên khóa tốn khoảng 6 µs mỗi vector (24,7 ms / 4.114), vì thêm phép nối với
  `course_chunks` để lọc loại chunk.
- **Vì sao chưa cần chỉ mục ANN:** ở quy mô này, quét chính xác vẫn dưới 0,1 s. Khi danh mục tăng gấp 100 lần (2 triệu
  chunk), ngoại suy khoảng 8 s mỗi truy vấn; lúc đó mới cần bật HNSW.
- **Engine gợi ý không chạy truy vấn vector ở mỗi request.** Nó đọc toàn bộ vector vào RAM lúc khởi động (mục 3) rồi
  nhân ma trận bằng NumPy. pgvector được dùng trực tiếp cho tìm ngành / nghề và để lưu trữ nhất quán.

---

## 9. API đầu cuối qua HTTP

Máy chủ riêng (uvicorn, 1 tiến trình), client trên cùng máy. **Client** là thời gian người dùng thật sự chờ (trừ mạng
Internet và thời gian vẽ giao diện). **Máy chủ** là giá trị header `X-Response-Time-ms`.

### 9.1 Các endpoint thường dùng (lần đo chính)

| Endpoint | n | Client p50 | Client p95 | Máy chủ p50 | Kích thước response | Thành phần chính |
|---|---:|---:|---:|---:|---:|---|
| `GET /api/health` | 30 | 2,1 ms | 2,4 ms | 1,3 ms | 0,3 KB | Ping CSDL |
| `GET /api/courses/{id}` | 30 | 6,1 ms | 7,1 ms | 5,1 ms | 11,5 KB | Vài truy vấn theo khóa chính |
| `GET /api/me/profile` | 30 | 6,6 ms | 7,5 ms | 5,3 ms | 0,8 KB | |
| `GET /api/courses` (trang 1, 12 khóa) | 30 | 14,9 ms | 15,8 ms | 13,6 ms | 23 KB | |
| `GET /api/courses/facets` | 30 | 29,7 ms | 33,2 ms | 28,2 ms | 20,8 KB | 4 truy vấn GROUP BY |
| `GET /api/courses?q=python` | 30 | 269 ms | 332 ms | 267 ms | 20,8 KB | `ILIKE '%python%'` trên 4 cột, gồm mô tả dài; không có chỉ mục hỗ trợ |
| `POST /api/auth/login` | 10 | 274 ms | 280 ms | 273 ms | 0,4 KB | bcrypt 12 vòng (cố ý chậm để chống dò mật khẩu) |
| `POST /api/auth/register` | 5 | 279 ms | 319 ms | | | bcrypt + tạo hồ sơ |
| `GET /api/meta/taxonomy/cip/search?q=data science` | 15 | 327 ms | 348 ms | 325 ms | 6,5 KB | Mã hóa câu gõ (BGE-M3) + kNN 2.143 ngành |
| `GET /api/meta/taxonomy/onet/search?q=data scientist` | 15 | 493 ms | 534 ms | 491 ms | 6,7 KB | Mã hóa + kNN nghề, chức danh thay thế |

Đăng nhập chậm (khoảng 0,27 s) là **có chủ đích**. bcrypt với cost 12 làm mỗi lần thử mật khẩu tốn khoảng 0,27 s, nên
kẻ tấn công dò được rất ít mật khẩu mỗi giây.

### 9.2 Kịch bản người dùng mới

Giống [DEMO.md Phần 1](DEMO.md): đăng ký → xin gợi ý → khai hồ sơ (Data Science, Data Scientists, Machine Learning +
Data Analysis) → học *Tools for Data Science* → học thêm 8 khóa của người học demo 1.

| Bước | n | Client p50 | Client p95 | Response | Ghi chú |
|---|---:|---:|---:|---:|---|
| Gợi ý khi tài khoản trống (cold start) | 30 | 397 ms | 461 ms | 44 KB | Xếp theo độ phổ biến, vẫn tính đủ 54 ô (bằng 0) và lọc chuỗi |
| Lưu hồ sơ lần đầu | 1 | 164 ms | | | Văn bản 3 chunk đã có trong bộ đệm vector nên không cần mã hóa |
| Lưu hồ sơ không đổi gì | 10 | 10,8 ms | 11,3 ms | 2,1 KB | So sha1, không mã hóa |
| Lưu hồ sơ đổi ngành + nghề (2 chunk mới) | 6 | 633 ms | 988 ms | | Mã hóa 2 đoạn bằng BGE-M3 |
| Gợi ý khi có hồ sơ, chưa học khóa nào | 30 | 565 ms | 640 ms | 84 KB | |
| Bấm *Completed* | 1 | 18,9 ms | | | Chỉ ghi 1 dòng |
| **Gợi ý đầu tiên sau *Completed*** | 1 | **3.736 ms** | | | Gồm dựng lại Markov (mục 7); riêng engine 590 ms |
| Gợi ý, 1 khóa đã học | 30 | 732 ms | 828 ms | 94 KB | |
| Gợi ý đầu tiên sau 8 lượt *Completed* | 1 | 3.813 ms | | | Một lần dựng lại cho cả 8 lượt |
| Gợi ý, 9 khóa đã học | 30 | 828 ms | 873 ms | 100 KB | |
| Compare (4 chế độ), 9 khóa | 10 | 1.229 ms | 1.434 ms | 100 KB | |
| Biểu diễn ngữ nghĩa của hồ sơ, 9 khóa | 10 | 115 ms | 160 ms | 4 KB | Cosine hồ sơ với 6 chunk của 4.114 khóa |

**Phần cộng thêm ngoài engine.** Với 9 khóa, máy chủ mất 827 ms, còn riêng engine mất 712 ms. Khoảng 115 ms còn lại
gồm:
- kiểm tra dấu `interactions_stamp` (≈ 85 ms);
- dựng ngữ cảnh người học (≈ 5 ms);
- lấy thông tin thẻ khóa, ghi lần gợi ý vào `recommendation_runs` và nhật ký;
- chuyển kết quả thành JSON khoảng 100 KB.

---

## 10. Tải đồng thời

**Cách đo:** nhiều luồng client cùng gửi `GET /api/recommendations`, 48 request ở mỗi mức. Có 8 tài khoản đo, mỗi tài
khoản có hồ sơ và 9 khóa. Ma trận Markov được dựng lại trước khi đo.

### 10.1 Cấu hình hiện tại (như `run.bat`)

| Đồng thời | Thông lượng | p50 | p95 | Max |
|---:|---:|---:|---:|---:|
| 1 | 0,94 req/s | 0,83 s | 0,97 s | 1,08 s |
| 2 | 0,68 req/s | 2,62 s | 3,38 s | 3,92 s |
| 4 | 0,42 req/s | 10,03 s | 11,30 s | 11,58 s |
| 8 | 0,19 req/s | 42,15 s | 43,17 s | 43,44 s |

Thông lượng **giảm** khi tăng tải: 8 người cùng xin gợi ý thì mỗi người chờ khoảng 42 giây, vượt ngưỡng 10 giây.

### 10.2 Nguyên nhân: tranh chấp luồng OpenBLAS

- FastAPI chạy mỗi request gợi ý trong một luồng riêng.
- Phép nhân ma trận của NumPy đi qua OpenBLAS, mà OpenBLAS mặc định dùng **12 luồng** cho *mỗi* phép nhân (bằng số
  luồng logic của CPU).
- 8 request cùng lúc vì vậy tạo khoảng 96 luồng tính toán trên 6 nhân vật lý. Các luồng liên tục giành CPU và chờ
  nhau, nên tổng công việc xong chậm hơn cả khi làm lần lượt.

**Kiểm chứng trong tiến trình** (cùng hàm `recommend`, người học demo 1). So sánh mặc định với giới hạn OpenBLAS 1 luồng
(`threadpoolctl`):

| Đồng thời | Mặc định | OpenBLAS 1 luồng |
|---:|---:|---:|
| 1 | 1,40 req/s (p50 0,70 s) | 1,30 req/s (p50 0,73 s) |
| 2 | 0,75 req/s (p50 2,61 s) | 1,78 req/s (p50 1,12 s) |
| 4 | 0,40 req/s (p50 9,89 s) | 2,13 req/s (p50 1,82 s) |
| 8 | 0,20 req/s (p50 39,10 s) | 2,12 req/s (p50 3,60 s) |

### 10.3 Chạy máy chủ với `OPENBLAS_NUM_THREADS=1` (qua HTTP)

Chỉ thêm biến môi trường khi khởi động máy chủ, không sửa mã:

| Đồng thời | Thông lượng | p50 | p95 | So với mặc định |
|---:|---:|---:|---:|---|
| 1 | 0,93 req/s | 0,86 s | 0,94 s | Như nhau |
| 2 | 1,25 req/s | 1,20 s | 1,88 s | Thông lượng × 1,8 |
| 4 | 1,60 req/s | 1,90 s | 2,15 s | × 3,8; p50 từ 10,0 s xuống 1,9 s |
| 8 | 1,79 req/s | 3,49 s | 4,80 s | × 9,4; p50 từ 42,1 s xuống 3,5 s |

Đánh đổi:

- **Request đơn lẻ chậm hơn một chút.** Phép nhân ma trận dày chạy 1 luồng chậm hơn: (9 × 1.024) × (1.024 × 4.114) mất
  3,9 ms thay vì 1,8 ms. Gợi ý cho người học 9 khóa đo được 899 ms thay vì 828 ms; mức này nằm trong sai số đã nêu ở mục
  1.3.
- **Mã hóa BGE-M3 không bị ảnh hưởng**, vì PyTorch dùng bộ luồng riêng: tìm nghề 482 ms so với 493 ms, lưu hồ sơ đổi 2
  chunk 665 ms so với 633 ms.

Từ 4 request đồng thời trở lên, thông lượng gần như không tăng nữa (1,6 → 1,8 req/s): CPU 6 nhân đã bận hết. Muốn
phục vụ nhiều hơn thì cần CPU mạnh hơn hoặc nhiều máy.

> Từ 25/12/2026 máy chủ **mặc định** chạy OpenBLAS 1 luồng (`BLAS_THREADS=1` trong `app/core/config.py`, đặt trong
> `app/main.py` trước khi nạp NumPy). Muốn quay lại như cũ: `BLAS_THREADS=0` trong `.env`. Xem mục 11.3.

---

## 11. Đánh giá, điểm nghẽn và hướng cải thiện

### 11.1 Đối chiếu ngưỡng cảm nhận (một người dùng)

| Nhóm thao tác | Thời gian | Ngưỡng |
|---|---|---|
| Xem khóa học, hồ sơ, lịch sử, phân trang | 2–30 ms | ≤ 0,1 s: tức thì |
| Đăng nhập, tìm khóa theo chữ, tìm ngành / nghề, lưu hồ sơ | 0,16–0,67 s | ≤ 1 s |
| Gợi ý (người mới → 9 khóa) | 0,40–0,83 s | ≤ 1 s |
| Compare; gợi ý cho người học rất nhiều khóa (296) | 1,2–1,8 s | ≤ 10 s |
| Gợi ý đầu tiên sau *Completed* | 3,7 s | ≤ 10 s |
| 8 người cùng xin gợi ý (cấu hình hiện tại) | ≈ 42 s | **Vượt 10 s** |

### 11.2 Điểm nghẽn và hướng cải thiện

Cột "Bằng chứng" ghi rõ việc cải thiện **đã đo** hay **chưa đo**.

| # | Điểm nghẽn | Số đo hiện tại | Hướng cải thiện | Bằng chứng |
|---:|---|---|---|---|
| 1 | Tranh chấp luồng OpenBLAS khi nhiều request | 8 đồng thời: 0,19 req/s | Đặt `OPENBLAS_NUM_THREADS=1` cho máy chủ | **Đã áp dụng 25/12/2026** (11.3). Đo: 1,79 req/s (× 9,4), mục 10.3 |
| 2 | Dựng lại toàn bộ Markov sau mỗi thay đổi | 2,96 s | Cộng dồn: chỉ cập nhật hàng / cột của người vừa đổi lịch sử | **Đã giải bằng cách khác** (11.3): dựng lại bằng một truy vấn + NumPy, 781 → 92 ms trên 278 khóa; không cần cộng dồn |
| 3 | `interactions_stamp` đếm 360 nghìn dòng ở mọi request | 85 ms / request | Lưu sẵn một số phiên bản, tăng khi có ghi vào `interactions` | **Đã áp dụng 25/12/2026** (11.3): 28,1 → 0,33 ms |
| 4 | Tìm khóa `?q=` bằng `ILIKE '%…%'` trên mô tả dài | 269 ms | Chỉ mục trigram (`pg_trgm`) hoặc full-text search của PostgreSQL | Không làm trên 278 khóa: `ILIKE` chỉ 8,8 ms |
| 5 | 36 ô lịch sử tăng theo số khóa đã học | 296 khóa: 1,45 s | Chỉ lấy N khóa gần nhất (trọng số 0,5^k của khóa cũ đã gần 0) | Chưa đo; cần đánh giá lại độ chính xác trước khi áp dụng |
| 6 | Sinh giải thích (SHAP) | 130–250 ms | Tính giải thích khi người dùng mở panel *Why* | Chưa đo |
| 7 | Mã hóa lại toàn bộ danh mục | ≈ 6,3 giờ (ngoại suy) | Đã có bộ đệm sha1; nếu cần mã hóa lại thì dùng GPU | — |
| 8 | Truy vấn vector khi danh mục lớn gấp 100 lần | ≈ 8 s (ngoại suy) | Bật chỉ mục HNSW của pgvector | — |

Mục 1–3 đã làm ngày 25/12/2026 (mục 11.3). Mục 4–6 chưa làm. Riêng mục 5 có thể đổi kết quả gợi ý, nên phải đánh giá lại trên tập validation và test theo đúng giao thức của
[HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md).

### 11.3 Đã áp dụng (25/12/2026)

Bốn thay đổi dưới đây **không đổi kết quả gợi ý**: cùng điểm, cùng thứ hạng. Chúng chỉ đổi cách đọc dữ liệu và cách dùng CPU.
Số đo trên nhánh `catalog-278` (278 khóa, 97.719 lượt học), cùng laptop, đo trước và sau trong cùng phiên.
Test `test_hybrid.py::test_online_state_matches_pandas_rebuild` xác nhận Markov và độ phổ biến dựng theo cách mới giống
hệt cách cũ.

| # | Thay đổi | Trước | Sau | Chỗ sửa |
|---:|---|---:|---:|---|
| 1 | **Số phiên bản dữ liệu thay cho đếm bảng.** Bảng `data_versions` + trigger `trg_interactions_version` (mỗi câu lệnh, trong cùng giao dịch) | `interactions_stamp` 28,1 ms; kiểm tra engine 15,9 ms / request | 0,33 ms; 1,65 ms | `ddl_extras.py`, `hybrid_service.interactions_stamp`, `scripts/migrate_perf_tuning.py` |
| 2 | **Dựng lại Markov + độ phổ biến trong một truy vấn.** Sắp thứ tự trong SQL, đọc bằng con trỏ DB-API vào `np.fromiter`, dựng ma trận bằng `MarkovModel.from_sequences` (không qua pandas) | 781 ms | 92 ms (× 8,5) | `hybrid_service.online_state`, `recsys/hybrid/markov.py` |
| 3 | **OpenBLAS 1 luồng** (`BLAS_THREADS=1`, mặc định). Đặt `OPENBLAS_NUM_THREADS` trước khi nạp NumPy, kèm `threadpool_limits(user_api="blas")`. PyTorch (BGE-M3) vẫn 6 luồng | xem bảng dưới | xem bảng dưới | `app/main.py`, `core/config.py` |
| 4 | **Nén gzip** cho phản hồi ≥ 1 KB (`GZipMiddleware`, mức 5) | Phản hồi gợi ý 97.355 B | 19.061 B (−80%); nén mất 1,6 ms | `app/main.py` |

Bằng chứng trước khi sửa #1: `pg_stat_user_tables` của `interactions` ghi nhận **11.805 lần quét tuần tự, đọc 1,39 tỉ
dòng**. Phần lớn đến từ câu đếm chạy ở mọi request.

Tải đồng thời với #3 (trong tiến trình, người học 11651, gọi `recommend` song song):

| Đồng thời | Mặc định (nhiều luồng BLAS) | `BLAS_THREADS=1` |
|---:|---|---|
| 1 | 3,03 req/s · p50 330 ms | 3,97 req/s · p50 251 ms |
| 4 | 3,95 req/s · p50 902 ms | 5,66 req/s · p50 691 ms |
| 8 | 0,52 req/s · p50 16,9 s · p95 22,3 s | 5,92 req/s · p50 1,3 s · p95 1,46 s |

Số này đo trong tiến trình nên không so trực tiếp với số HTTP ở mục 10 (đo trên bản 4.114 khóa). Hai lần đo cho cùng
một kết luận: ở 8 request đồng thời, giới hạn 1 luồng tăng thông lượng khoảng 10 lần.

**Đã cân nhắc nhưng không làm:**

| Hướng | Lý do |
|---|---|
| Chỉ mục trigram `pg_trgm` cho `?q=` | Trên 278 khóa, `ILIKE` chỉ mất 8,8 ms (cả request tìm kiếm 45 ms). Thêm chỉ mục không đổi được cảm nhận |
| Chỉ mục HNSW | Engine chấm điểm chính xác mọi khóa trong RAM; không có truy vấn láng giềng gần nào để tăng tốc ([DATABASE.md](DATABASE.md) §4) |
| Cập nhật Markov cộng dồn | Dựng lại toàn bộ chỉ còn 92 ms; mã cộng dồn phức tạp hơn mà lợi ích nhỏ |
| Tính *Why this course* khi mở panel | Tiết kiệm ≈ 170 ms / request nhưng đổi API và giao diện; để lại làm hướng phát triển |
| Chỉ xét N khóa gần nhất trong lịch sử | Có thể đổi kết quả; phải đánh giá lại trên validation / test trước |

---

## 12. Cách đo lại

Chạy từ thư mục `backend`, khi **không** có tiến trình nặng khác. Máy chủ đo tự chạy ở cổng 8765, nên không đụng tới
máy chủ chính ở cổng 8000.

```powershell
cd backend
$env:PYTHONPATH = "."
# 1. Trong tiến trình: BGE-M3, BM25, engine, pgvector (≈ 22 phút)
.venv\Scripts\python -m scripts.benchmark_perf --phase inproc
# 2. Qua HTTP, cấu hình hiện tại (≈ 11 phút)
.venv\Scripts\python -m scripts.benchmark_perf --phase http
# 3. Qua HTTP, máy chủ chạy với OPENBLAS_NUM_THREADS=1 (≈ 6 phút)
.venv\Scripts\python -m scripts.benchmark_perf --phase http --blas-threads 1
# Chạy thử nhanh để kiểm tra script (ít lần lặp, số liệu không dùng để báo cáo)
.venv\Scripts\python -m scripts.benchmark_perf --phase all --quick
```

- **Kết quả:** `backend/logs/benchmark/perf_<phần>_<thời điểm>.json`.
- **Log máy chủ đo:** `backend/logs/benchmark/bench_server_blas*.log`.
- **Sau phần HTTP**, khóa `cleanup` trong JSON ghi số tài khoản đo đã xóa và số dòng `interactions` trước và sau. Hai số
  này phải bằng nhau.

**Xem nhanh trên giao diện (từ 25/12/2026):** trang *Admin › Performance* hiện thời gian từng bước của các lần gợi ý
thật gần nhất, thời gian từng endpoint API và nút *Run benchmark* đo engine ngay trên máy chủ đang chạy (6 kiểu người
học, trung vị 3 / 5 / 10 lần). Đây là cách trình diễn nhanh khi được hỏi về hiệu suất; các số liệu báo cáo trong tài
liệu này vẫn lấy từ `scripts.benchmark_perf` (nhiều lần lặp hơn, đo cả HTTP và tải đồng thời).

---

## 13. Kết luận: chỉ số cần nhớ và câu hỏi thường gặp

### 13.1 Tám con số cần nhớ

Laptop Ryzen 5 PRO 5650U (6 nhân), chỉ dùng CPU, danh mục 4.114 khóa, 359.640 lượt học.

| # | Tác vụ | Con số | Một câu giải thích |
|---:|---|---:|---|
| 1 | Một lần gợi ý (người học có hồ sơ + 9 khóa) | **≈ 0,8 s** | Dưới ngưỡng 1 s; người mới chỉ ≈ 0,4 s |
| 2 | Mã hóa 1 đoạn văn bằng BGE-M3 | **0,25 s** (16 token) → **2,2 s** (512 token) | Tăng gần tuyến tính theo độ dài; chi phí cố định ≈ 0,2 s / lần |
| 3 | Lưu hồ sơ (mã hóa lại 3 chunk) | **≈ 1,2 s** | Chỉ mã hóa chunk thay đổi; không đổi gì thì ≈ 11 ms |
| 4 | Gợi ý đầu tiên sau khi bấm *Completed* | **≈ 3,7 s** | Dựng lại ma trận Markov từ 360 nghìn lượt học (≈ 3 s) |
| 5 | Truy vấn vector pgvector (kNN chính xác, 4.114 vector) | **≈ 25 ms** | Chưa cần chỉ mục ANN |
| 6 | Khởi động đến khi engine sẵn sàng | **≈ 20 s** | Chủ yếu đọc 20.931 vector từ PostgreSQL vào RAM |
| 7 | RAM của máy chủ | **≈ 1,1 GB** lúc khởi động, đỉnh **≈ 2,6 GB** | Phần lớn là BGE-M3 (568 triệu tham số) |
| 8 | 8 người cùng xin gợi ý | **≈ 42 s / người** mặc định cũ → **≈ 3,5 s** với `OPENBLAS_NUM_THREADS=1` | Đã tìm ra nguyên nhân, đo được, và áp dụng từ 25/12/2026 (mục 10, 11.3) |

**Kết luận chung:**
- Với một người dùng, hệ thống đáp ứng tốt: mọi thao tác thường ngày dưới 1 giây, trường hợp chậm nhất dưới 4 giây.
- Giới hạn hiện tại là **nhiều người dùng cùng lúc**, và đó là giới hạn của một máy CPU 6 nhân.
- Embedding đắt (≈ 1 s / đoạn) nhưng **chỉ tính một lần**. Lúc gợi ý không mã hóa gì, chỉ nhân ma trận các vector đã
  lưu sẵn.

### 13.2 Câu hỏi về tốc độ và embedding

| Câu hỏi | Trả lời ngắn | Số liệu |
|---|---|---|
| Một lần gợi ý mất bao lâu, tốn thời gian ở đâu? | ≈ 0,4–0,8 s. Hai phần đắt nhất là 54 ô so khớp (BM25 + BGE-M3) và sinh câu giải thích. Markov và bước lọc gần như không tốn thời gian | Mục 6.1, 6.2: 9 khóa = 54 ô ≈ 330 ms, XGBoost ≈ 105 ms, giải thích ≈ 210 ms, Markov 0,1 ms |
| Có phải mã hóa BGE-M3 mỗi lần gợi ý không? | Không. Vector của 20.931 chunk khóa học và 3 chunk hồ sơ đã lưu sẵn trong PostgreSQL; lúc gợi ý chỉ nhân ma trận trong RAM | Mục 3, 6 |
| Khi nào mới phải mã hóa? | Khi người học đổi ngành / nghề / sở thích (≈ 0,6–1,2 s), khi gõ tìm ngành / nghề (≈ 0,18 s), và khi thêm khóa học mới vào danh mục | Mục 4.3, 9.2 |
| Mã hóa lại cả danh mục mất bao lâu? | ≈ 6,3 giờ trên CPU này (ngoại suy). Bộ đệm sha1 tránh mã hóa lại văn bản cũ, nên thực tế chỉ làm một lần | Mục 4.4 |
| Vì sao chạy BGE-M3 trên CPU mà không dùng GPU? | Máy không có GPU CUDA. Trên CPU vẫn đủ, vì embedding chỉ tính khi dữ liệu đổi. GPU sẽ cần thiết nếu phải mã hóa lại toàn bộ thường xuyên (chưa đo trên GPU) | Mục 1.1, 4.4 |
| Vì sao batch lớn lại chậm hơn? | Chunk dài ngắn rất khác nhau (11 đến 709 token), batch lớn phải độn (padding) theo chunk dài nhất, nên CPU tính cả phần độn vô ích | Mục 4.4: batch 1 = 0,93 chunk/s, batch 16 = 0,42 chunk/s |
| BM25 có chậm vì vector 210 nghìn chiều không? | Không. Vector rất thưa: trung bình chỉ 7–234 phần tử khác 0, mật độ 0,04%. Chi phí tỉ lệ với số phần tử khác 0 | Mục 5 |
| Vì sao chưa dùng chỉ mục HNSW của pgvector? | Quét chính xác trên 4.114–20.931 vector chỉ mất 25–82 ms và không bỏ sót kết quả. Chỉ mục xấp xỉ chỉ đáng dùng khi dữ liệu lớn hơn nhiều | Mục 8 |
| Vì sao đăng nhập mất ≈ 0,27 s? | Cố ý: bcrypt cost 12 làm chậm việc dò mật khẩu | Mục 9.1 |

### 13.3 Nếu dữ liệu tăng lên thì sao?

Các con số dưới đây là **ngoại suy tuyến tính** từ số đo hiện tại, chưa đo thật ở quy mô lớn hơn.

| Tình huống | Ảnh hưởng | Ước lượng | Hướng xử lý |
|---|---|---|---|
| **Danh mục tăng 10 lần** (≈ 41 nghìn khóa) | Mỗi lần gợi ý phải chấm điểm 10 lần nhiều khóa hơn: nhân ma trận và XGBoost đều tỉ lệ với số khóa | Gợi ý ≈ 7 s (0,7 s × 10); ma trận BGE-M3 trong RAM ≈ 1 GB (hiện 96 MB) | Lọc sơ bộ ứng viên trước (ví dụ lấy vài trăm khóa gần nhất bằng chỉ mục HNSW) rồi mới chấm 54 ô |
| **Danh mục tăng 100 lần** (≈ 2 triệu chunk) | Quét vector chính xác trong pgvector chậm | ≈ 8 s mỗi truy vấn (3,9 µs × 2 triệu) | Bật chỉ mục HNSW |
| **Thêm khóa học mới** | Phải mã hóa 6 chunk của khóa mới | ≈ 5–6 s mỗi khóa (trung bình 5,1 chunk × ≈ 1,1 s / chunk) | Chỉ làm một lần; khóa cũ dùng bộ đệm |
| **Lượt học tăng 10 lần** (≈ 3,6 triệu) | Dựng lại Markov sau mỗi thay đổi lâu hơn; mỗi lần gợi ý thì gần như không đổi (Markov chỉ lấy vài hàng của ma trận) | Dựng lại ≈ 30 s; kiểm tra thay đổi ≈ 0,85 s / request | Cập nhật Markov cộng dồn thay vì dựng lại toàn bộ; lưu số phiên bản thay vì đếm bảng |
| **Người học có lịch sử rất dài** | 36 ô lịch sử tỉ lệ với số khóa đã học | Đã đo: 296 khóa ≈ 1,8 s | Chỉ xét N khóa gần nhất (khóa cũ có trọng số 0,5^k gần 0); cần đánh giá lại độ chính xác trước khi áp dụng |

### 13.4 Nếu nhiều người dùng cùng lúc thì sao?

Đây là câu hỏi quan trọng nhất về hiệu năng. Số liệu dưới đây là **đo thật** (mục 10).

| Số người cùng xin gợi ý | Cấu hình hiện tại: thông lượng / thời gian chờ | Với `OPENBLAS_NUM_THREADS=1` |
|---:|---|---|
| 1 | 0,94 req/s / 0,83 s | 0,93 req/s / 0,86 s |
| 2 | 0,68 req/s / 2,6 s | 1,25 req/s / 1,2 s |
| 4 | 0,42 req/s / 10,0 s | 1,60 req/s / 1,9 s |
| 8 | 0,19 req/s / 42,1 s | 1,79 req/s / 3,5 s |

Cách trả lời hội đồng:

1. **Trước khi sửa:** với cấu hình mặc định, nhiều người cùng lúc làm hệ thống chậm đi rất nhiều. NumPy (OpenBLAS) dùng
   12 luồng cho mỗi phép nhân ma trận. 8 request cùng lúc tạo khoảng 96 luồng trên 6 nhân, các luồng giành CPU của nhau
   nên tổng thông lượng còn giảm.
2. **Đã kiểm chứng và áp dụng (25/12/2026) cách khắc phục:** giới hạn OpenBLAS 1 luồng mỗi request. Không cần sửa mã, chỉ đặt một biến môi
   trường. 8 người cùng lúc: thông lượng tăng 9,4 lần, thời gian chờ từ 42 s xuống 3,5 s. Request đơn lẻ gần như không
   đổi.
3. **Giới hạn của một máy:** từ 4 request đồng thời trở lên, thông lượng dừng ở ≈ 1,8 req/s (≈ 108 lượt gợi ý mỗi
   phút), vì CPU 6 nhân đã bận hết.
4. **Muốn phục vụ nhiều hơn** (chưa đo):
   - chạy nhiều máy chủ sau một bộ cân bằng tải; mỗi tiến trình cần ≈ 1–2,6 GB RAM vì tự nạp BGE-M3 và engine;
   - lưu tạm kết quả gợi ý theo người học, chỉ tính lại khi hồ sơ hoặc lịch sử đổi;
   - tính giải thích khi người dùng mở panel *Why*, thay vì tính sẵn cho cả 10 khóa.

   Ý cần nhấn mạnh: thêm tiến trình trên **cùng** máy 6 nhân sẽ không giúp nhiều, vì CPU đã bão hòa.
5. **Bối cảnh:** đây là đồ án chạy trên một laptop, mục tiêu là đúng thuật toán và giải thích được. Tài liệu đo được giới
   hạn, tìm ra nguyên nhân và chỉ ra cách mở rộng có bằng chứng, thay vì khẳng định hệ thống chịu được tải lớn.
