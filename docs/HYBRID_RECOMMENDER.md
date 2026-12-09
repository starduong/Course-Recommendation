# Luồng gợi ý: Lai CombSUM · CF + từ vựng + ngữ nghĩa, và 3 mô hình đi kèm

> **Phương pháp:** `D:\DATN\DaiDien_MoHinh.ipynb`, tập `coursera`. Bảng kết quả ở ô 6, thành phần lai ở ô 16.
> **Mã nguồn:**
> - Phương pháp: `backend/recsys/hybrid/`, gồm `config.py`, `core.py`, `cf.py`, `encoder.py`, `engine.py`.
> - Phía app: `backend/app/services/hybrid_service.py` và `recommendation_service.py`.
> - Huấn luyện: `backend/scripts/build_hybrid.py`.
> - Giao diện: `frontend/src/pages/Recommendations.tsx` và `Insights.tsx`.
> **Lưu trữ vector:** xem [VECTOR_DB.md](VECTOR_DB.md).

## 1. Bốn chế độ phục vụ

Mỗi chế độ là một tab trên trang *Recommended for you*. Tab *Compare 4* đặt 4 danh sách cạnh nhau.

| `mode` | Tên trong notebook | Thành phần (CombSUM: cộng z-score, trọng số bằng nhau) |
|---|---|---|
| **`hybrid`** (mặc định) | Lai CombSUM · CF + từ vựng + ngữ nghĩa (không Markov) | ItemKNN + BPR-MF + NCF + **từ vựng** + **ngữ nghĩa** |
| `cf` | Lai CombSUM · CF (không Markov) | ItemKNN (cosine), BPR-MF, NCF (NeuMF) |
| `lexical` | BM25 · 36 ô + hồ sơ | BM25 trên 36 cặp chunk + 24 cặp chunk hồ sơ, ghép bằng hồi quy logistic |
| `semantic` | e5-base-v2 · 36 ô + hồ sơ | e5-base-v2 trên 36 cặp chunk + 24 cặp chunk hồ sơ, ghép bằng hồi quy logistic |

> **Bỏ Markov (07/12/2026, theo yêu cầu):** thuật toán Markov bậc 1 (Chuyển tiếp) của notebook đã gỡ khỏi ứng dụng –
> CF còn 3 mô hình, lai còn 5 thành phần. Cấu hình này **khác notebook**; số liệu ở mục 4 là của cấu hình mới.

**Vì sao chọn đúng 3 mô hình này:**
- Đây chính là các thành phần mà notebook chọn trên val cho tập coursera. Lai nào cũng là tổng của chúng.
- Mỗi mô hình là cách xử lý tốt nhất của họ đó, trong số các cách **giải thích được bằng số liệu**:
  - **36 ô + hồ sơ** tốt hơn toàn văn ở cả BM25 lẫn dense (slide 15: +0,096 so với toàn văn).
  - Bản XGBoost cao hơn một chút trên val, nhưng val đó là **trong mẫu**, nên notebook không dùng để chọn thành phần lai.
  - Bản XGBoost cũng không phân rã được thành "ô nào đóng góp bao nhiêu".

## 2. Các bước cho một người học

1. **Lịch sử:** khóa "đã học" (in_progress, completed), sắp theo thời gian. Trọng số wⱼ = 0,5^k, khóa gần nhất có w = 1.
2. **Hồ sơ:** 3 chunk (ngành, mục tiêu nghề, sở thích). Văn bản của chunk mục tiêu nghề là **mô tả nghề O\*NET** của mã nghề đã chọn, không phải tên nghề (từ 08/12/2026, xem [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) §1). Mỗi chunk có một vector e5 riêng, lưu cache trong DB.
3. **CF:**
   - ItemKNN `W·S` tính từ **mọi lượt học trong DB**. Có lượt học mới thì tự tính lại.
   - BPR-MF và NCF: người có trong dữ liệu huấn luyện dùng vector đã học. Người đăng ký mới dùng **fold-in**: giữ nguyên mô hình, tối ưu vector người theo đúng hàm mất mát, trong 200 bước.
4. **Từ vựng và ngữ nghĩa:** với mỗi ô p:
   - ô lịch sử: Σ hoặc max theo w của `G_p[j, i]`;
   - ô hồ sơ: điểm chunk hồ sơ × chunk khóa;
   - sau đó tính zₚ, rồi `z(Σ coefₚ · zₚ)`.
5. **Xếp hạng:** mọi khóa chưa học, theo điểm của chế độ đang chọn. Nếu hòa điểm (người chưa có dữ liệu), khóa phổ biến hơn đứng trước.
6. **Tái xếp hạng** (chi tiết: [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md)):
   - loại khóa đã học, khóa đang ẩn, khóa trùng tên;
   - **chuỗi:** khóa thứ n > 1 chỉ được gợi ý khi đã học khóa liền trước; khóa bị chặn được thay bằng bước kế tiếp của chuỗi;
   - **kỹ năng đầu vào:** kỹ năng hiện có phải phủ đủ `yeu_cau_dau_vao`; khóa bị chặn được thay bằng khóa bắc cầu dạy kỹ năng còn thiếu;
   - **đa dạng hóa MMR** trên 30 khóa hợp lệ đầu, λ = 0,5 ([RANKER.md](RANKER.md));
   - **cấp độ:** trong 2×k khóa hợp lệ điểm cao nhất, khóa vượt trình độ hiện tại (cấp độ cao nhất đã học) xếp sau; người mới: Beginner trước.
7. **Giải thích:** xem mục 3.

## 3. Giải thích: mọi con số lấy từ chính phép tính xếp hạng

| Thành phần | Bằng chứng đưa ra | Ví dụ |
|---|---|---|
| ItemKNN | Số người học **cả hai** khóa, và độ tương đồng cosine | *2.140 người học cả “…” và khóa này (cosine 0,41)* |
| BPR-MF / NCF | Mức z (độ lệch chuẩn so với trung bình), có ghi chú nếu là fold-in | *Người học có lịch sử giống bạn thường chọn khóa này (+1,8σ)* |
| Từ vựng | **Cặp chunk đóng góp nhiều nhất** (coef·z), khóa nguồn, và các **thuật ngữ chung** xếp theo trọng số BM25 | *Từ khóa chung giữa kỹ năng đạt được của “A” và yêu cầu đầu vào của khóa này: sql, data analysis, spreadsheets* |
| Ngữ nghĩa | Cặp chunk đóng góp nhiều nhất, cosine, và top % trong danh mục | *Mục tiêu nghề nghiệp của bạn gần nghĩa với mục tiêu học tập của khóa này (cosine 0,84, top 3% khóa)* |

Hai nơi hiển thị (tầng giải thích rule-based và AI/Gemini đã **gỡ ngày 07/12/2026**: lời giải thích nay chỉ là bằng
chứng do engine tính trực tiếp, không diễn đạt lại, không gọi LLM):

1. **Trên thẻ gợi ý:** 2 bằng chứng mạnh nhất (sắp theo đóng góp).
2. **"Why this course":**
   - đóng góp theo **3 họ** (CF, từ vựng, ngữ nghĩa) rồi theo **6 mô hình**;
   - từng bằng chứng kèm cặp chunk, hệ số, z, cách gộp và đoạn văn bản của chunk.

Trang *Pipeline Insights* có thêm:
- bảng **hệ số hồi quy của các ô**: ô nào kéo điểm lên hay xuống;
- bảng z của cả 6 thành phần;
- benchmark kèm khoảng tin cậy.

## 4. Kết quả đánh giá trên dữ liệu của ứng dụng

> Bảng dưới đo trên **178 khóa** (catalog trước 08/12/2026). Phiên bản đang phục vụ `hybrid-combsum-20261208-025307` mở rộng
> mô hình này sang **4.014 khóa** (giữ nguyên tham số đã học, tính lại BM25 / e5 / giá trị fill) – metrics chép từ phiên
> bản nguồn. Ảnh hưởng của catalog lớn đo riêng: [CATALOG_4K.md](CATALOG_4K.md) mục 4.

**Thiết lập:**
- Script: `build_hybrid.py`.
- Dữ liệu: `data_Final`, gồm 14.237 người học và 178 khóa Coursera.
- Val: 5.000 người, chọn theo mã băm. Test: 14.237 người. Khóa cuối của mỗi người là đáp án; xếp hạng mọi khóa chưa học.

Phiên bản `hybrid-combsum-20261207-220207` (không Markov):

| Phương pháp | val nDCG@10 | **test nDCG@10** | HR@10 | MRR | Notebook (coursera) test nDCG@10 |
|---|---:|---:|---:|---:|---:|
| **Hybrid CombSUM** · CF + từ vựng + ngữ nghĩa | 0,6135 | **0,5902** | 0,7704 | 0,5399 | – (notebook có Markov) |
| CF · CombSUM ItemKNN + BPR-MF + NCF | 0,5983 | 0,5778 | 0,7707 | 0,5232 | – (notebook có Markov) |
| *CF + từ vựng (đối chiếu)* | 0,6155 | 0,5909 | 0,7712 | 0,5404 | – |
| *CF + ngữ nghĩa (đối chiếu)* | 0,6130 | 0,5855 | 0,7721 | 0,5330 | – |
| Từ vựng · BM25 36 ô + hồ sơ | 0,5499 | 0,5284 | 0,7205 | 0,4745 | 0,5837 |
| Ngữ nghĩa · e5-base-v2 36 ô + hồ sơ | 0,5384 | 0,5185 | 0,7197 | 0,4621 | 0,5918 |
| ItemKNN | 0,5947 | 0,5837 | 0,7610 | 0,5338 | 0,6150 |
| BPR-MF (f = 64) | 0,5414 | 0,5198 | 0,7523 | 0,4532 | 0,5539 |
| NCF (f = 64) | 0,5500 | 0,5151 | 0,7336 | 0,4536 | 0,5266 |
| MostPop | 0,1468 | 0,1236 | 0,2379 | 0,1105 | 0,1303 |

**So cặp đôi trên cùng người** (test, khoảng tin cậy 95% bootstrap):

| So sánh | Chênh | KTC 95% |
|---|---:|---|
| Hybrid − CF | +0,0124 | [+0,0097; +0,0154] |
| Hybrid − ItemKNN | +0,0065 | [+0,0036; +0,0095] |
| Hybrid − từ vựng | +0,0618 | [+0,0588; +0,0650] |
| Hybrid − ngữ nghĩa | +0,0717 | [+0,0684; +0,0753] |
| CF + từ vựng − CF | +0,0131 | [+0,0106; +0,0158] |
| CF + ngữ nghĩa − CF | +0,0076 | [+0,0056; +0,0096] |
| Ngữ nghĩa − từ vựng | −0,0099 | [−0,0133; −0,0069] |

**Đọc kết quả:**
- Không còn Markov, **hybrid hơn có ý nghĩa thống kê** CF (+0,012), ItemKNN (+0,007), từ vựng và ngữ nghĩa: phần từ vựng
  + ngữ nghĩa giờ bổ sung thực sự cho CF (đúng xu hướng của notebook). Bản đối chiếu *CF + từ vựng* (0,5909) ngang hybrid
  (0,5902) ở test; hybrid giữ thêm ngữ nghĩa như cấu hình đã chọn.
- **Cái giá của việc bỏ Markov:** test nDCG@10 của hybrid giảm từ 0,6209 (có Markov) xuống **0,5902** (−0,031). Dữ liệu này
  có tín hiệu "khóa kế tiếp trong chuỗi" rất mạnh mà Markov nắm bắt trực tiếp; ItemKNN / BPR / NCF chỉ bù được một phần.
- 36 ô + hồ sơ tốt hơn toàn văn: BM25 36 ô + hồ sơ đạt 0,528, BM25 toàn văn của hệ thống cũ đạt 0,500.
- Ở đây từ vựng tốt hơn ngữ nghĩa, ngược với tập coursera của notebook.
- Người chưa có lịch sử (cold start) chỉ có tín hiệu từ chunk hồ sơ; tập test không có nhóm này nên chưa đo được lợi ích đó.

## 5. Khác biệt so với notebook (ghi rõ để không hiểu nhầm)

| Điểm | Notebook | Ứng dụng |
|---|---|---|
| Dữ liệu | Bộ đại diện coursera: 150 khóa, 15.062 người | `data_Final`: 178 khóa, 14.237 người (dữ liệu của app) |
| Hệ số, k1/b, cách gộp | Học trên val của tập coursera | **Học lại** trên val của `data_Final`, **cùng quy trình** (không chép số) |
| BPR / NCF lúc đánh giá | Huấn luyện lại theo từng quý (sạch theo thời gian) | Huấn luyện một lần trên lịch sử của tập (CPU). ItemKNN, MostPop vẫn sạch theo quý |
| Thành phần CF | Markov + ItemKNN + BPR-MF + NCF | **ItemKNN + BPR-MF + NCF** (bỏ Markov theo yêu cầu) |
| Người mới | Không có | Fold-in cho BPR / NCF, và chunk hồ sơ từ hồ sơ web (ngành / nghề đã chuẩn hóa ISCED / O\*NET) |
| Mô tả nghề O\*NET | Tra theo tên nghề | Tra theo **mã** O\*NET đã chọn; dữ liệu huấn luyện vẫn tra theo tên như notebook |

## 6. API

| Đường dẫn | Ghi chú |
|---|---|
| `GET /api/recommendations?k=10&mode=hybrid\|cf\|lexical\|semantic` | `preset=lai_tat_ca` cũ vẫn chạy, tương ứng hybrid |
| `GET /api/recommendations/insights?mode=…` | Có thêm `fusion` (hệ số các ô) và `profile_chunks` |
| `GET /api/recommendations/compare?k=10` | 4 danh sách cạnh nhau và số khóa trùng với hybrid |
| `GET /api/recommendations/presets` | 4 chế độ, kết quả val/test của phiên bản đang chạy, số tham chiếu của notebook |
| `GET /api/recommendations/benchmark` | Mọi phương pháp, kết quả theo nhóm người học, so cặp đôi kèm KTC |

**Những phần không đổi:**
- Trang **Tìm kiếm** vẫn dùng chỉ mục BGE-M3 / BM25 toàn văn.
- Trang chi tiết khóa học (mục *khóa tương tự*) vẫn dùng vector bge-m3 của khóa trong `course_embeddings`.
