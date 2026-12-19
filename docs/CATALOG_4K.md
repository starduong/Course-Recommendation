# Catalog 4.014 khóa (mở rộng ngày 07–08/12/2026)

> **Ghi chú 13/12/2026:** tài liệu này ghi lại thay đổi ở thời điểm phương pháp **Lai CombSUM** (e5-base-v2, hồi quy logistic) còn phục vụ; các số liệu bên dưới là của phương pháp đó. Phương pháp hiện tại: **Công thức λ · Markov + BGE-M3 + BM25** (mục 3b, `BaoCao54_Final_can_bang.ipynb`), NCF là chế độ CF riêng (từ 13/12/2026, phiên bản `hybrid-lambda-20261213-125022`), xem [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md). Các luật tái xếp hạng (chuỗi, kỹ năng đầu vào, cấp độ, MMR) và chunk nghề = mô tả O\*NET vẫn giữ nguyên.
>
> **Ghi chú 17/12/2026:** `build_artifacts`, `migrate_catalog`, bảng `course_embeddings` ("Similar courses") và chỉ mục HNSW nhắc đến bên dưới **đã gỡ** ([DATABASE.md](DATABASE.md), mục 6). Mã cũ lưu ở `D:\DATN\_archive\app_backups_20261217\removed_code\`.

Từ ngày này, ứng dụng phục vụ **4.014 khóa Coursera** thay cho 178 khóa:

- **178 khóa của `data_Final`**: giữ nguyên `id` và `vector_index` 0–177.
- **3.836 khóa tiếng Anh phổ biến**: `vector_index` 178–4.013.

Người dùng, lượt học, khóa đã lưu và lịch sử gợi ý **không đổi**.

## 1. Dữ liệu

| Bước | Script | Kết quả |
|---|---|---|
| Thống kê review, chọn số khóa | `baseline/thong_ke_khoa_hoc_review.ipynb` | Chọn top-4.000 theo số review (đề xuất ở mức phủ ~95% review) |
| Dựng 32 cột như `data_Final/khoa_hoc.csv` | `baseline/tao_khoa_hoc_4k.py` (`--validate`: dựng lại 178 khóa cũ, khớp 178/178 ở 28 cột) | `data_4k/khoa_hoc.csv`: 4.000 khóa tiếng Anh, mỗi khóa ≥ 21 review, phủ 97,0% review tiếng Anh |
| Ghép với 178 khóa cũ | `baseline/tao_du_lieu_app_4k.py` | `data_app_4k/` (xem `data_app_4k/README.md`) |

- **Kiểm tra 178 khóa cũ:** 164 khóa có trong top-4.000. 14 khóa còn thiếu đều thuộc nhóm `khoa_moi` (ít người học) và **vẫn được giữ**.
- **Lượt học** (`train/val/test`) chép nguyên từ `data_Final`, nên chỉ có trên 178 khóa cũ.
- **Chuỗi:** khóa mới chỉ nhận `chuoi` khi chuỗi đó có đủ toàn bộ khóa trong catalog và không đụng tới khóa cũ hay chuỗi cũ. Có 266 chuỗi mới, gồm 1.102 khóa. Thứ tự 14 chuỗi cũ không đổi.

## 2. Các bước đã chạy (tái lập được)

```powershell
cd D:\DATN\app\backend                                         # DATA_DIR=../../data_app_4k trong .env
.venv\Scripts\python -m scripts.build_artifacts                # bge-m3: tái dùng 178 vector, mã hóa 3.836 khóa (~140 phút CPU)
.venv\Scripts\python -m scripts.migrate_catalog apply          # thêm khóa + kỹ năng + lĩnh vực + vector (1 giao dịch, ~10 s)
.venv\Scripts\python -m scripts.extend_hybrid_catalog          # e5 cho 19.343 chunk mới + BM25 + xuất bản (~63 phút CPU)
.venv\Scripts\python -m scripts.eval_catalog --tag after       # đo ảnh hưởng (so với --tag before)
```

- **Backup trước khi migrate:** `backend/backups/catalog4k_20261207_233015/` (`pg_dump` toàn bộ DB + 3 file artifact).
- **Hoàn tác:**
  1. `pg_restore -h localhost -U postgres -d courserec --clean --if-exists <thư mục backup>\courserec_before.dump`;
  2. chép lại 3 file artifact vào `artifacts/`;
  3. đặt `DATA_DIR=../../data_Final`.

## 3. Mô hình lai trên catalog mới: giữ gì, tính lại gì

Script `extend_hybrid_catalog.py` tạo phiên bản `hybrid-combsum-20261208-025307` từ phiên bản nguồn `hybrid-combsum-20261207-220207`.

**Cập nhật 08/12/2026:** phiên bản đang hoạt động là `hybrid-combsum-20261208-204644`. Phiên bản này được học lại (chunk nghề = mô tả O*NET) rồi mở rộng bằng `extend_hybrid_catalog --from-build logs/hybrid_eval_20261208_204500.pkl`, xem [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md). Muốn quay lại phiên bản trước: đặt `is_active` cho `hybrid-combsum-20261208-025307` trong `rec_model_versions`, rồi khởi động lại backend.

| Giữ nguyên (đã chọn trên val của data_Final) | Tính lại trên 4.014 khóa (cùng công thức, không thêm tham số) |
|---|---|
| k1 = 0,9 và b = 0,75 của BM25 | Chunk 6 key cho mọi khóa |
| Cách gộp tổng/max của 36 ô | Từ điển CountVectorizer: 13.378 → **207.043** thuật ngữ; IDF và độ dài trung bình của BM25 |
| 120 hệ số hồi quy logistic | Vector e5-base-v2: 20.356 chunk (1.013 tái dùng) |
| BPR-MF / NCF (artifact chép sang, sha256 khớp) | Giá trị fill của 72 cặp chunk và của ô hồ sơ |

**Vì sao không huấn luyện lại** bằng `build_hybrid`:

- Không có lượt học trên khóa mới, nên không có dữ liệu để chọn lại tham số cho chúng.
- Quy trình notebook cần ma trận 14.237 × 4.014 cho từng phương pháp và 72 ma trận 4.014², tức hơn 10 GB RAM.

**Khóa mới với CF:**

| Thành phần | Cách xử lý khóa mới |
|---|---|
| BPR-MF / NCF | Không có vector → điểm NaN → **z = 0 (trung lập)** sau `zt`: không bị phạt, cũng không được cộng |
| ItemKNN / độ phổ biến | Tính trực tuyến từ bảng `interactions`. Khóa chưa ai học: ItemKNN = NaN → z = 0. Khi người dùng web học các khóa này thì chúng tự có tín hiệu |
| Chế độ CF thuần | Khóa không có dữ liệu CF xếp sau mọi khóa có điểm CF; chuẩn hóa z chỉ tính trên khóa có dữ liệu CF |
| Người chỉ học khóa mới | Không fold-in được (`cf_mode = none`); gợi ý dựa vào từ vựng, ngữ nghĩa và hồ sơ |

### Thay đổi engine (`recsys/hybrid/engine.py`)

- **Trước:** engine tính sẵn 72 ma trận khóa × khóa. Với 4.014 khóa sẽ cần khoảng 4,6 GB RAM.
- **Nay:** mỗi request chỉ tính các hàng của khóa trong lịch sử (`HybridBundle.pair_rows`). Giá trị fill của từng cặp lưu trong `rec_model_versions.config["pair_fill"]`.
- **Kiểm chứng trên 178 khóa, trước khi migrate**, với 120 ngữ cảnh (40 người × 3 lịch sử):
  - top-10 **trùng 120/120**;
  - z của họ từ vựng / ngữ nghĩa lệch dưới 1e-5 (sai số làm tròn float32);
  - giá trị fill lệch 5e-7.
- Có test tự động: `test_pair_rows_equal_full_filled_matrix` và `test_items_outside_cf_model_are_neutral`.
- **Các thay đổi khác:**
  - dịch vụ chỉ nạp những khóa cần hiển thị, không nạp cột văn bản dài (`common.courses_by_index(db, idxs)`);
  - manual test chỉ dựng giải thích cho Top-N (`explain_top`);
  - "Similar courses" vẫn **quét chính xác** 4.014 vector bge-m3, không dùng chỉ mục ANN.

## 4. Ảnh hưởng tới chất lượng gợi ý

Script: `scripts/eval_catalog.py`. Đo trên **cùng 2.000 người test**, cùng cách tính, trước và sau khi mở rộng:

- lịch sử = train + val, đáp án = khóa test;
- ItemKNN tính từ train + val;
- vector người BPR/NCF lấy từ mô hình phục vụ, đã huấn luyện trên toàn bộ dữ liệu, nên **số tuyệt đối lạc quan** (nhất là CF);
- **chỉ dùng để so sánh tương đối** trước/sau, không thay thế bảng trong HYBRID_RECOMMENDER.md.

| Chế độ | nDCG@10 (178 khóa) | nDCG@10 (4.014 khóa) | Δ [KTC 95%] | HR@10 trước → sau | Tỷ lệ khóa mới trong top-10 |
|---|---:|---:|---|---|---:|
| Hybrid | 0,6279 | 0,5155 | −0,113 [−0,121; −0,104] | 0,858 → 0,777 | 44,9% |
| CF | 0,6874 | 0,6874 | 0 | 0,952 → 0,952 | 0% |
| Từ vựng | 0,5225 | 0,3850 | −0,138 [−0,147; −0,128] | 0,705 → 0,586 | 76,1% |
| Ngữ nghĩa | 0,5136 | 0,4055 | −0,108 [−0,117; −0,099] | 0,696 → 0,557 | 82,8% |

(Tỷ lệ khóa mới đo trên 300 người đầu của mẫu.)

**Cách đọc kết quả:**

- **Phép đo này thiên lệch bất lợi cho catalog lớn.** Đáp án luôn là một khóa cũ, vì lượt học chỉ có trên 178 khóa. Một khóa mới phù hợp vượt lên trên đáp án vẫn bị tính là đẩy đáp án xuống, dù đó có thể là một gợi ý tốt. Mức giảm nDCG vì vậy là **cận trên** của thiệt hại thật, không phải bằng chứng gợi ý kém đi.
- Gợi ý lai giờ có khoảng **45% khóa mới** trong top-10, nên catalog mới thực sự được dùng. HR@10 vẫn ở mức 0,78.
- **CF thuần không đổi** (Δ = 0): CF không chấm được khóa chưa ai học, nên các khóa này xếp sau mọi khóa có điểm CF.
- **Đã sửa trong quá trình đo:** ban đầu khóa chưa ai học có ItemKNN thô = 0. Hàng nghìn số 0 làm độ lệch chuẩn rất nhỏ, khiến mọi khóa cũ có người học chung bị kẹp z = 10, và ItemKNN mất khả năng xếp thứ tự (CF −0,344, lai −0,131). Nay khóa chưa ai học có ItemKNN = "không có dữ liệu" (z = 0). Ở chế độ CF thuần, bước chuẩn hóa z chỉ tính trên khóa có dữ liệu CF.
- Muốn đo đúng chất lượng trên 4.014 khóa thì cần lượt học thật trên các khóa mới, ví dụ dựng lại bộ người học từ `reviews.jsonl` cho 4.014 khóa rồi chạy `build_hybrid`. Việc này nằm ngoài phạm vi lần mở rộng này.

## 5. Ảnh hưởng lưu trữ và tài nguyên (đo thực tế)

| Hạng mục | 178 khóa | 4.014 khóa | Ghi chú |
|---|---:|---:|---|
| **Database PostgreSQL** | 76 MB | **336 MB** | +260 MB |
| · `course_chunk_embeddings` (e5, 768 chiều + HNSW) | 11 MB | 161 MB | 20.356 vector, dùng chung cho mọi phiên bản |
| · `lexical_terms` | 3 MB | 26 MB | **Mỗi phiên bản** lưu từ điển riêng (207 nghìn dòng) |
| · `course_chunk_lexical` (BM25 sparsevec) | 1,5 MB | 19 MB | **Mỗi phiên bản** lưu trọng số riêng |
| · `courses` | 1,4 MB | 26 MB | Văn bản đầy đủ của khóa |
| · `course_embeddings` (bge-m3, 1024 chiều) | 1 MB | 23 MB | |
| · `course_chunks` | 1,8 MB | 18 MB | |
| Artifacts (`backend/artifacts`) | ~39 MB | 68 MB | +16 MB bge-m3, +15 MB thư mục CF của phiên bản mới (chép từ nguồn) |
| Dữ liệu `data_4k` + `data_app_4k` | – | 83 MB | |
| Backup trước migrate | – | 19 MB | |
| **RAM backend: engine lai** | vài chục MB | **~470 MB** | Nếu vẫn tính sẵn ma trận thì khoảng 4,6 GB, máy 14,8 GB không đáp ứng nổi |
| RAM mô hình mã hóa (bge-m3 + e5) | ~2,8 GB | ~2,8 GB | Không đổi |
| Thời gian nạp engine khi khởi động | ~1–2 s | 10–15 s | Đọc 22 nghìn hàng sparsevec + 20 nghìn vector |
| Độ trễ một request gợi ý (đã khởi động) | | 150–400 ms | Lần fold-in đầu cho người mới ~2–2,5 s, như trước |

**Các điểm cần lưu ý:**

1. **Mỗi lần xuất bản phiên bản mô hình mới, DB tăng khoảng 45 MB** (từ điển + trọng số BM25), và các phiên bản cũ không tự xóa. Hiện có 3 phiên bản; 2 phiên bản cũ chỉ chiếm khoảng 4,5 MB vì chúng là bản 178 khóa. Nếu sau này xuất bản nhiều lần trên 4.014 khóa, nên dọn bớt phiên bản cũ: xóa dòng `rec_model_versions` (CASCADE sang `lexical_terms`, `course_chunk_lexical`, `fusion_weights`) và thư mục `artifacts/hybrid/<version>`.
2. **Mã hóa lại toàn bộ trên CPU tốn khoảng 3,4 giờ** (bge-m3 ~140 phút, e5 ~63 phút). Cả hai bước đều tái dùng vector có sẵn và có cache tạm, nên bị ngắt thì chạy lại sẽ tiếp tục từ chỗ dừng. Nếu cần nhanh, mã hóa trên GPU (Colab) rồi dùng `build_artifacts --emb-from`.
3. **Từ điển BM25 tăng 15 lần.** Phần này không ảnh hưởng thời gian request, vì truy vấn chỉ nhân trên các hàng của lịch sử.
