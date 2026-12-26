# Công nghệ sử dụng

Phiên bản ghi trong bảng là bản đang cài trong môi trường phát triển (21/12/2026). Ràng buộc phiên bản tối thiểu nằm ở `backend/requirements.txt` và `frontend/package.json`.

## 1. Tổng hợp theo lớp

| Lớp | Công nghệ chính |
|---|---|
| Giao diện | React 18 + TypeScript, Vite, Tailwind CSS, TanStack Query, React Router |
| API | FastAPI trên Uvicorn, Pydantic 2 |
| Truy cập dữ liệu | SQLAlchemy 2 (ORM), psycopg 3 |
| Cơ sở dữ liệu | PostgreSQL 17 + pgvector |
| Mô hình ngôn ngữ | BAAI/bge-m3 qua sentence-transformers, PyTorch CPU |
| Học máy | XGBoost (LambdaMART), scikit-learn (tách từ BM25), NumPy / SciPy / pandas |
| Kiểm thử | pytest, httpx (TestClient), `tsc` cho frontend |
| Vận hành | Windows: `run.bat` / `stop.bat`, PowerShell |

## 2. Frontend

| Thư viện | Phiên bản | Dùng để |
|---|---|---|
| React, React DOM | 18.3.1 | Xây giao diện theo component |
| TypeScript | 5.6.3 | Kiểu tĩnh; kiểu trong `src/types` khớp response của API |
| Vite | 5.4.21 | Máy chủ phát triển (cổng 5173, proxy `/api` sang backend) và đóng gói bản build |
| @vitejs/plugin-react | 4.7.0 | Hỗ trợ JSX và nạp lại nhanh khi sửa mã |
| React Router | 6.30.6 | Định tuyến trang, chặn trang cần đăng nhập / quyền admin |
| TanStack Query | 5.107.1 | Gọi API, lưu cache, làm mới dữ liệu sau khi học / lưu khóa hoặc sửa hồ sơ |
| axios | 1.21.1 | HTTP client; gắn JWT vào mọi request, đổi lỗi API về một dạng |
| Tailwind CSS (+ PostCSS, Autoprefixer) | 3.4.19 | Định dạng giao diện bằng lớp tiện ích |
| lucide-react | 0.453.0 | Bộ biểu tượng |
| clsx | 2.1.1 | Ghép tên lớp CSS theo điều kiện |

Môi trường chạy: Node.js 20.

## 3. Backend

| Thư viện | Phiên bản | Dùng để |
|---|---|---|
| Python | 3.11.9 | Ngôn ngữ backend và script |
| FastAPI | 0.163.1 | Khai báo REST API, kiểm tra dữ liệu vào, sinh OpenAPI / Swagger (`/docs`) |
| Uvicorn | 0.54.0 | Máy chủ ASGI |
| Pydantic, pydantic-settings | 2.14.3 / 2.16.3 | Schema request / response; đọc cấu hình từ `.env` |
| SQLAlchemy | 2.1.8 | ORM; `app/db/models.py` là nguồn duy nhất của lược đồ |
| psycopg | 3.3.9 | Driver PostgreSQL; `COPY` khi nạp dữ liệu lớn |
| pgvector (Python) | 0.5.1 | Kiểu `Vector`, `SPARSEVEC`, `HALFVEC` cho SQLAlchemy |
| PyJWT | 2.15.1 | Tạo và kiểm tra token HS256 |
| bcrypt | 5.0.0 | Băm mật khẩu |
| email-validator | – | Kiểm tra định dạng email khi đăng ký |

## 4. Cơ sở dữ liệu

| Thành phần | Phiên bản | Dùng để |
|---|---|---|
| PostgreSQL | 17.10 | Lưu toàn bộ dữ liệu: người học, khóa học, lịch sử, danh mục, mô hình |
| pgvector | 0.8.7 | Kiểu `vector` (BGE-M3 1.024 chiều), `sparsevec` (trọng số BM25), `halfvec`; toán tử `<=>` (cosine), `<#>` (tích vô hướng) |

> **Tóm tắt lý do chọn.** Trong hệ thống này, vector luôn gắn với dữ liệu nghiệp vụ: mỗi vector thuộc một khóa học hoặc một hồ sơ, và mỗi trọng số BM25 thuộc một phiên bản mô hình. Vì vậy yêu cầu quan trọng nhất là **dữ liệu và mô hình luôn nhất quán**, chứ không phải tìm vector thật nhanh. PostgreSQL + pgvector đặt vector ngay cạnh dữ liệu quan hệ trong **một CSDL duy nhất**, có giao dịch, khóa ngoại và ràng buộc. Nhờ đó cả phiên bản mô hình được ghi và kích hoạt trọn vẹn trong một giao dịch. Với khoảng 39 nghìn vector, hệ thống không cần CSDL vector chuyên dụng: dùng loại đó chỉ thêm một kho dữ liệu phải đồng bộ mà không có lợi ích thực tế. pgvector lại miễn phí, chạy được trên Windows, có đủ cả vector dense (BGE-M3) lẫn vector thưa (BM25), và có sẵn chỉ mục HNSW để mở rộng khi danh mục lớn lên.
>
> Phân tích đầy đủ ở các mục 4.1–4.4 bên dưới.

### 4.1 Các loại hệ thống lưu trữ vector hiện nay

**Vector embedding** là một dãy số thực biểu diễn ý nghĩa của văn bản, ví dụ BGE-M3 biến một đoạn văn thành 1.024 số. Truy vấn điển hình trên vector là **tìm k vector gần nhất** (k-NN) theo cosine hoặc tích vô hướng. Có hai cách tìm:

| Cách tìm | Nguyên lý | Ưu điểm | Nhược điểm |
|---|---|---|---|
| **Chính xác** (_exact / brute-force_) | So truy vấn với mọi vector | Kết quả đúng tuyệt đối | Chi phí tăng tuyến tính theo số vector |
| **Xấp xỉ** (_ANN_: HNSW, IVF, PQ…) | Dựng chỉ mục (đồ thị, phân cụm, nén) để chỉ so với một phần vector | Nhanh hơn nhiều lần trên tập lớn | Có thể bỏ sót một phần kết quả đúng (đo bằng _recall_); chỉ mục tốn bộ nhớ và thời gian xây |

Các hệ thống lưu trữ vector hiện nay chia thành 6 nhóm:

| # | Nhóm | Ví dụ tiêu biểu | Cách hoạt động |
|---:|---|---|---|
| 1 | Tệp tin + tính trong bộ nhớ | `.npy`, Parquet + NumPy | Ghi ma trận vector ra file, nạp vào RAM rồi tính trực tiếp |
| 2 | Thư viện ANN | Faiss (Meta), hnswlib, Annoy (Spotify), ScaNN (Google) | Thư viện nhúng trong ứng dụng, dựng chỉ mục ANN trong bộ nhớ |
| 3 | CSDL vector chuyên dụng | Milvus, Qdrant, Weaviate, Chroma; Pinecone (dịch vụ đám mây) | Hệ quản trị riêng cho vector: lưu vector kèm metadata, chỉ mục ANN, lọc theo thuộc tính, mở rộng phân tán |
| 4 | Công cụ tìm kiếm có vector | Elasticsearch, OpenSearch, Apache Solr | Công cụ tìm kiếm toàn văn (chỉ mục đảo, BM25) bổ sung trường vector và k-NN |
| 5 | CSDL NoSQL / in-memory có vector | MongoDB Atlas Vector Search, Redis | CSDL tài liệu hoặc key-value bổ sung chỉ mục vector |
| 6 | CSDL quan hệ có kiểu vector | **PostgreSQL + pgvector**, Oracle Database 23ai, SQL Server 2025 | Vector là một kiểu cột như mọi kiểu khác; dùng chung SQL, giao dịch, ràng buộc |

**Điểm mạnh, điểm yếu và trường hợp nên dùng:**

| # | Nhóm | Điểm mạnh | Điểm yếu | Nên dùng khi |
|---:|---|---|---|---|
| 1 | Tệp tin + NumPy | Đơn giản nhất, không cần dịch vụ; tính chính xác rất nhanh nhờ thư viện đại số tuyến tính | Không giao dịch, không ràng buộc, không truy vấn; khó cập nhật từng phần; file dễ lệch phiên bản với dữ liệu | Thực nghiệm, notebook, dữ liệu nhỏ và tĩnh |
| 2 | Thư viện ANN | Hiệu năng ANN cao nhất; Faiss chạy được trên GPU và nén vector để xử lý đến hàng tỷ vector | Chỉ là thư viện: không lưu bền, không metadata, không phân quyền, không giao dịch; sửa / xóa vector bị hạn chế tùy loại chỉ mục | Cần tốc độ tối đa trên tập vector rất lớn và ít thay đổi; làm thành phần bên trong một hệ thống khác |
| 3 | CSDL vector chuyên dụng | Tối ưu cho ANN từ hàng triệu đến hàng tỷ vector; mở rộng ngang; lọc metadata ngay khi tìm; nhiều sản phẩm hỗ trợ vector thưa và tìm kiếm lai; API tiện cho RAG | Là **kho dữ liệu thứ hai**: không chung giao dịch với CSDL nghiệp vụ, phải tự đồng bộ; không có khóa ngoại, JOIN hạn chế; thêm hạ tầng phải vận hành; dịch vụ đám mây phát sinh chi phí và đưa dữ liệu ra ngoài | Vector là dữ liệu chính, quy mô rất lớn, nhiều truy vấn đồng thời, ví dụ tìm kiếm ngữ nghĩa / RAG trên hàng chục triệu tài liệu |
| 4 | Công cụ tìm kiếm | BM25 và tìm kiếm toàn văn mạnh nhất; kết hợp từ khóa + vector trong một truy vấn; phân tán sẵn | Nặng (JVM, nhiều RAM); dữ liệu chỉ hiện ra sau một chu kỳ làm mới (_near real-time_), không có giao dịch nhiều bản ghi; công thức chấm điểm do công cụ quyết định nên khó tái lập đúng một công thức tự thiết kế | Sản phẩm tìm kiếm cần toàn văn, gợi ý từ khóa, bộ lọc trên lượng tài liệu lớn |
| 5 | NoSQL / in-memory | Dùng ngay nếu hệ thống đã chạy trên CSDL đó; Redis có độ trễ rất thấp | Redis giữ toàn bộ dữ liệu trong RAM nên tốn bộ nhớ; tính năng vector gắn với nền tảng cụ thể (Atlas Vector Search là dịch vụ đám mây); ràng buộc quan hệ yếu | Hệ thống sẵn có trên MongoDB / Redis; cần bộ đệm vector độ trễ thấp |
| 6 | CSDL quan hệ có kiểu vector | Vector nằm cạnh dữ liệu nghiệp vụ: chung giao dịch ACID, khóa ngoại, JOIN, sao lưu; không thêm hạ tầng; có chỉ mục ANN đủ cho quy mô vừa | Ở quy mô hàng trăm triệu vector, hiệu năng và khả năng mở rộng ngang kém CSDL chuyên dụng; chỉ mục HNSW tốn RAM và thời gian xây; với pgvector, chỉ mục cho kiểu `vector` giới hạn 2.000 chiều | Vector gắn chặt với dữ liệu quan hệ; quy mô đến vài triệu vector; cần nhất quán và vận hành gọn |

### 4.2 Yêu cầu lưu trữ của hệ thống

Hệ thống có hai loại dữ liệu:

- **Dữ liệu nghiệp vụ** mang tính quan hệ: người học, hồ sơ, lịch sử học, khóa học, danh mục ngành / nghề.
- **Trạng thái của mô hình gợi ý**: văn bản chunk, vector BGE-M3, trọng số BM25, từ điển, 54 ô của XGBoost.

Trạng thái mô hình **không độc lập** với dữ liệu nghiệp vụ: mỗi vector thuộc về một chunk của một khóa học cụ thể; mỗi vector thưa BM25 chỉ có nghĩa với đúng từ điển của phiên bản đã sinh ra nó; mỗi chunk hồ sơ thuộc về một người học. Vì vậy yêu cầu cốt lõi không phải là "tìm vector nhanh", mà là **giữ cho dữ liệu và mô hình luôn nhất quán với nhau**. Cụ thể:

| Mã | Yêu cầu | Lý do |
|---|---|---|
| R1 | **Nhất quán giữa dữ liệu và mô hình**: giao dịch, khóa ngoại, ràng buộc | Một phiên bản mô hình gồm khoảng 270 nghìn dòng phải được ghi và kích hoạt trọn vẹn; xóa phiên bản thì xóa hết phần phụ thuộc |
| R2 | Lưu **cả vector dense lẫn vector thưa** | Dense: BGE-M3 1.024 chiều. Thưa: trọng số BM25 trên từ điển 210.215 chiều, tính **theo đúng notebook** (idf riêng từng loại chunk, k1 / b chọn trên tập val), nên phải lưu trọng số đã tính sẵn thay vì để một công cụ tìm kiếm tự chấm BM25 |
| R3 | Tính độ tương đồng **chính xác** | Kết quả xếp hạng khi phục vụ phải trùng với kết quả đã đánh giá; sai số của ANN làm lệch số liệu báo cáo |
| R4 | **Truy vấn quan hệ** phong phú | Lọc khóa học theo lĩnh vực / kỹ năng / chuỗi, lịch sử học, thống kê, JOIN giữa hồ sơ, danh mục và khóa học |
| R5 | Chạy **cục bộ trên Windows**, không tốn phí, một người vận hành, sao lưu đơn giản | Phạm vi đồ án tốt nghiệp |
| R6 | Có hướng **mở rộng** khi danh mục lớn lên | Nhánh `catalog-278`: 278 khóa, khoảng 19 nghìn vector (1.504 chunk khóa + 17.953 chunk hồ sơ); nhánh `main`: 4.114 khóa, khoảng 39 nghìn vector |

### 4.3 So sánh các nhóm theo yêu cầu

✔ đáp ứng · ◐ đáp ứng một phần · ✘ không đáp ứng

| Yêu cầu | 1. Tệp tin | 2. Thư viện ANN | 3. CSDL vector | 4. Công cụ tìm kiếm | 5. NoSQL | **6. PostgreSQL + pgvector** |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| R1 Nhất quán dữ liệu – mô hình | ✘ | ✘ | ✘ kho thứ hai | ✘ | ◐ | **✔** |
| R2 Vector dense + thưa tự tính | ✔ | ◐ chủ yếu dense | ✔ | ◐ BM25 do công cụ tính | ◐ chủ yếu dense | **✔** `vector` + `sparsevec` |
| R3 Tính chính xác | ✔ | ✔ | ◐ tối ưu cho ANN | ◐ | ◐ | **✔** quét chính xác khi không có chỉ mục |
| R4 Truy vấn quan hệ | ✘ | ✘ | ◐ chỉ lọc metadata | ◐ không JOIN | ◐ | **✔** |
| R5 Cục bộ, miễn phí, vận hành gọn | ✔ | ✔ | ◐ thêm một dịch vụ | ✘ nặng | ◐ | **✔** một dịch vụ cho cả hệ thống |
| R6 Mở rộng | ✘ | ✔ | ✔ | ✔ | ◐ | ◐ HNSW / IVFFlat đến vài triệu vector |

**Kết luận.**

- R1 và R4 là hai yêu cầu cốt lõi, và chỉ nhóm 6 đáp ứng đầy đủ cả hai. Các nhóm 2–4 mạnh ở R6 (quy mô hàng triệu vector trở lên), nhưng đó không phải là điểm nghẽn của hệ thống này, trong khi cái giá phải trả là một kho dữ liệu thứ hai phải đồng bộ.
- Trong nhóm 6, **PostgreSQL + pgvector** được chọn vì: mã nguồn mở, miễn phí, chạy được trên Windows; pgvector có đủ ba kiểu `vector`, `sparsevec`, `halfvec` và hai loại chỉ mục ANN. Oracle Database 23ai là sản phẩm thương mại, nặng so với phạm vi đồ án. SQL Server 2022, hệ quản trị ứng dụng dùng ban đầu, không có kiểu vector; kiểu vector chỉ được bổ sung từ SQL Server 2025.
- Ứng dụng từng dùng các cách khác: dữ liệu ban đầu nằm trên SQL Server 2022 (chuyển sang PostgreSQL ngày 19/11/2026), và ma trận BM25 từng được tính sẵn, lưu trong file `.npy` tách khỏi CSDL (nhóm 1). Hiện toàn bộ trạng thái mô hình nằm cùng một CSDL với dữ liệu nghiệp vụ.

### 4.4 Lý do chọn PostgreSQL + pgvector: chi tiết

**1. Toàn vẹn dữ liệu được bảo đảm ở tầng cơ sở dữ liệu, không phụ thuộc mã ứng dụng.**

| Cơ chế | Bảo đảm |
|---|---|
| Khóa ngoại + `ON DELETE CASCADE` | Xóa một phiên bản mô hình thì từ điển BM25, vector thưa và 54 ô của nó bị xóa theo; xóa một chunk thì vector của chunk đó bị xóa theo. Không còn dữ liệu mồ côi |
| Ràng buộc `UNIQUE`, `CHECK` | Một người học chỉ có một bản ghi cho mỗi khóa; trạng thái chỉ nhận `completed` / `not_learned`; mã ngành / nghề đúng định dạng và thuộc danh mục |
| Chỉ mục duy nhất có điều kiện (`WHERE is_active`) | Tại mọi thời điểm chỉ có **một** phiên bản mô hình đang phục vụ |
| Trigger | Vector phải đúng số chiều của mô hình mã hóa; vector thưa phải đúng kích thước từ điển của phiên bản |

**2. Xuất bản mô hình là một thao tác nguyên tử (ACID).**

- Một lần xuất bản ghi khoảng 270 nghìn dòng (21 nghìn chunk, 21 nghìn vector dense, 21 nghìn vector thưa, 210 nghìn từ, 108 ô) rồi chuyển `is_active` sang phiên bản mới.
- Toàn bộ nằm trong **một giao dịch**: backend chỉ thấy phiên bản cũ hoặc phiên bản mới hoàn chỉnh, không bao giờ thấy trạng thái nửa chừng. Lỗi giữa chừng thì giao dịch bị hủy, phiên bản cũ vẫn phục vụ bình thường.
- Nếu tách vector sang một CSDL vector riêng (Faiss, Milvus, Pinecone…), hai kho lưu trữ không chung giao dịch. Khi đó phải tự viết cơ chế đồng bộ, và luôn có rủi ro phục vụ vector của phiên bản này với từ điển của phiên bản khác.

**3. pgvector cung cấp đủ các kiểu dữ liệu mà phương pháp cần.**

| Kiểu | Dùng cho | Ghi chú |
|---|---|---|
| `vector` | Vector BGE-M3 1.024 chiều của chunk khóa học, chunk hồ sơ, ngành CIP, nghề O\*NET | Lưu vector đã mã hóa; engine nạp vào RAM và tính cosine bằng NumPy. Ô tìm ngành / nghề không dùng vector (chỉ khớp chữ từ 26/12/2026) |
| `sparsevec` | Trọng số BM25 của chunk trên từ điển 210.215 chiều | Chỉ lưu các phần tử khác 0, nên một vector có hàng trăm nghìn chiều vẫn gọn; toán tử `<#>` cho tích vô hướng |
| `halfvec` | Vector tùy chọn của 58.575 chức danh nghề | Số thực 16 bit, giảm một nửa dung lượng |

**4. Quy mô hiện tại không cần một hệ quản trị vector chuyên dụng.**

- Toàn bộ khoảng 39 nghìn vector chunk (khoảng 210 MB) vừa trong bộ nhớ. Engine nạp một lần cho mỗi phiên bản và tính cosine **chính xác** bằng NumPy, nên kết quả xếp hạng trùng với thực nghiệm, không có sai số của tìm kiếm xấp xỉ (ANN).
- CSDL vector chuyên dụng mạnh ở tìm kiếm xấp xỉ trên hàng triệu vector. Đó không phải là điểm nghẽn của hệ thống này.
- Khi danh mục tăng lên hàng trăm nghìn khóa, pgvector có sẵn chỉ mục HNSW / IVFFlat. Có thể bật tìm kiếm xấp xỉ mà không phải đổi nơi lưu trữ.

**5. Vận hành đơn giản.**

- Một dịch vụ duy nhất thay vì hai. Một lệnh `pg_dump` sao lưu được dữ liệu và trạng thái mô hình **tại cùng một thời điểm**, nên bản khôi phục luôn nhất quán.
- `JSONB` lưu cấu hình và kết quả đánh giá của từng phiên bản (μ, β, λmax, nDCG…) ngay cạnh mô hình, truy vấn được bằng SQL.
- SQLAlchemy 2 và psycopg 3 hỗ trợ đầy đủ PostgreSQL. Lệnh `COPY` của PostgreSQL được dùng để nạp nhanh hàng trăm nghìn lượt học (bộ `data_cf_4114`).

**Đánh đổi.**

- Tìm kiếm chính xác có chi phí tăng tuyến tính theo số vector. Khi quy mô lớn cần bật chỉ mục HNSW và chấp nhận kết quả xấp xỉ.
- Trên Windows, pgvector phải được biên dịch từ mã nguồn và cài một lần (`install-pgvector.ps1`: cài Visual Studio Build Tools, build bằng `nmake`; cần quyền Administrator).

Chi tiết lược đồ: [DATABASE.md](DATABASE.md).

## 5. Mô hình và học máy

| Thành phần | Phiên bản | Dùng để |
|---|---|---|
| BAAI/bge-m3 | – | Mã hóa văn bản thành vector 1.024 chiều (CLS, chuẩn hóa L2, tối đa 2.048 token, không tiền tố). Dùng cho chunk khóa học và chunk hồ sơ |
| sentence-transformers | 6.3.0 | Nạp và chạy BGE-M3 |
| transformers | 5.23.0 | Thư viện nền của sentence-transformers |
| PyTorch (CPU) | 2.15.0 | Suy luận BGE-M3. Cài từ `https://download.pytorch.org/whl/cpu` |
| XGBoost | 3.2.0 | LambdaMART (`rank:ndcg`) ghép 54 ô của mỗi họ BM25 / BGE-M3; TreeSHAP (`pred_contribs`) cho giải thích |
| scikit-learn | 1.9.1 | `CountVectorizer` (unigram + bigram, bỏ stop word) làm từ điển BM25 |
| NumPy | 2.4.6 | Tính điểm, z-score, công thức λ trong bộ nhớ |
| SciPy | 1.17.1 | Ma trận thưa (BM25, Markov) |
| pandas | 3.1.1 | Xử lý dữ liệu trong script và dựng ma trận Markov |

Thuật toán tự cài đặt trong `backend/recsys/hybrid` (không dùng thư viện gợi ý có sẵn): BM25 trên chunk, Markov bậc 1, z-score, công thức λ, luật lọc, câu giải thích.

## 6. Công cụ phát triển và kiểm thử

| Công cụ | Dùng để |
|---|---|
| pytest 9.2.0, httpx 0.28.1 | Test API qua `TestClient`, test engine, lược đồ, danh mục ([TESTING.md](TESTING.md)) |
| `tsc --noEmit` | Kiểm tra kiểu của frontend |
| Swagger UI (`/docs`) | Thử API trực tiếp; `docs/openapi.json` là bản xuất của lược đồ API |
| Jupyter / Google Colab / Kaggle | Thực nghiệm so sánh phương pháp (notebook `BaoCao54_Final_can_bang.ipynb`), huấn luyện NCF tham chiếu |
| Git, GitHub | Quản lý mã nguồn |

## 7. Môi trường chạy

| Mục | Giá trị |
|---|---|
| Hệ điều hành | Windows 11; PostgreSQL chạy dưới dạng dịch vụ `postgresql-x64-17` |
| Cổng | Backend 8000, frontend 5173, PostgreSQL 5432 |
| Khởi động | `run.bat` kiểm tra môi trường, bật PostgreSQL nếu chưa chạy, mở hai cửa sổ backend / frontend; `stop.bat` dừng cả hai |
| Cài pgvector trên Windows | `install-pgvector.ps1` (cần quyền Administrator, chạy một lần) |
| Tài nguyên | Engine lai dùng khoảng 0,5 GB RAM; BGE-M3 khoảng 2,3 GB. Nạp engine khi khởi động mất 10–20 giây, chạy trong luồng nền |
