# Ràng buộc Ngành học → ISCED-F 2013 và Mục tiêu nghề nghiệp → O\*NET-SOC 2019

> Cơ sở: `D:\DATN\grouping\cach_gom_nhom_nganh_muctieu.md` (notebook `phan_tich_nganh_muctieunghenghiep.ipynb`, Kaggle).
> Mã nguồn: `backend/app/services/taxonomy_service.py`, `backend/scripts/migrate_taxonomy.py`,
> `frontend/src/components/TaxonomyPicker.tsx`.

## 1. Mục tiêu

Trước đây ô **Field of Study** và **Career Goal** trong User Profile là ô chữ tự do. Vì vậy cùng một ngành có nhiều cách ghi, ví dụ `MBA`, `Business Administration` và `business admin`.

Bây giờ hai ô này bị **ràng buộc theo danh mục chuẩn**, giống cách notebook gom nhóm:

| Ô trên hồ sơ   | Danh mục                                       | Mã được lưu                                         | Văn bản lưu (dùng cho vector BGE-M3)     |
| -------------- | ---------------------------------------------- | --------------------------------------------------- | ---------------------------------------- |
| Field of Study | **ISCED-F 2013** detailed: 110 mã, 109 chọn được (bỏ `9999 Field unknown`) | `field_isced_code`, ví dụ `0613` | Tên ISCED, ví dụ *Software and applications development and analysis* |
| Career Goal    | **O\*NET-SOC 2019** (db 31.0): 1.016 nghề      | `career_onet_code` (ví dụ `15-1252.00`) + `career_soc_major` | Tên nghề O\*NET, ví dụ *Software Developers* |
| Career Goal (lùi) | **23 nhóm SOC major**                       | chỉ `career_soc_major`, ví dụ `15-0000`             | Tên nhóm, ví dụ *Computer and Mathematical Occupations* |

Người học vẫn **gõ tự do để tìm**, nhưng chỉ lưu được giá trị **đã chọn trong danh sách**.

**Siết chặt (08/12/2026):**

- Chữ tự do chỉ được nhận khi khớp tất định **đúng một mục** của danh mục (trùng tên, mã, chức danh thay thế duy nhất, quy ước, bảng tra). Mọi trường hợp khác trả 422 kèm danh sách ứng viên.
- Chữ cũ chưa có mã (`legacy_text`) **không còn được giữ khi lưu**: gửi lại đúng chữ đó cũng bị 422. Giao diện chặn nút Save, đưa người học về bước *Field & Career* để chọn lại hoặc xóa.
- Ô tìm kiếm báo *"Chưa chọn – chữ gõ tự do không được lưu"* khi người học gõ mà chưa chọn mục nào.
- Giá trị chưa có mã **không được đưa vào mô hình gợi ý**: không tạo chunk hồ sơ, cả lúc huấn luyện lẫn lúc phục vụ. Hiện có 9 ngành và 14 mục tiêu của tài khoản dataset ở trạng thái này; dữ liệu gốc vẫn giữ nguyên trong DB.
- Văn bản đưa vào mô hình cho mục tiêu nghề là **mô tả nghề O\*NET** của mã đã chọn, không phải tên nghề ([RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md) §1).

## 2. Quy trình: giống notebook, chỉ khác người phân xử

| Bước | Notebook (gom dữ liệu cũ)                         | Web app (người học nhập mới)                                     |
| ---- | ------------------------------------------------- | ---------------------------------------------------------------- |
| 1    | `nganh_key` / `goal_key`: làm sạch chữ, mở rộng viết tắt, bỏ tiền tố bằng cấp | **Giữ nguyên hàm**, chép từ notebook cell 16 |
| 2    | Khớp tất định: quy ước dự án `QUY_TAC_NGANH`; trùng tên nghề O\*NET; trùng **đúng một** chức danh thay thế | Giống notebook, thêm: trùng tên ISCED, nhập thẳng mã, **bảng tra kết quả Kaggle** (`taxonomy_aliases`, 228 dòng) |
| 3    | —                                                 | Gợi ý theo chữ: tên / phạm vi ISCED; tên nghề và 58.575 chức danh thay thế |
| 4    | bge-m3: top-6 ISCED / top-12 O\*NET = max(tên+mô tả, tên, chức danh thay thế) | bge-m3, **cùng mẫu câu** (`Field of study / academic major: …`, `Career goal / target job: …`). Vector nằm trong pgvector |
| 5    | **Qwen3-14B** chọn 1 mã trong danh sách ứng viên  | **Người học** chọn 1 mã trong danh sách ứng viên                 |
| 6    | Mã ngoài danh mục bị loại                         | **Khóa ngoại + CHECK** trong PostgreSQL: không lưu được mã ngoài danh mục, không lưu được `9999` |

Mỗi gợi ý có nhãn cho biết **vì sao** nó xuất hiện:

- *Quy ước dự án*
- *Trùng tên ISCED / O\*NET*
- *Trùng chức danh thay thế*
- *Bảng tra từ dữ liệu*
- *Khớp theo chữ*
- *Gần nghĩa (bge-m3)*, kèm điểm cosine

Cách ra mã được lưu vào `field_match` / `career_match`, để truy vết như cột `phuong_phap` của notebook.

**Vì sao không gọi LLM khi người học nhập?** Notebook cần LLM vì không thể hỏi lại 2.289 người. Trên web, người học có mặt nên tự chọn đáp án. Cách này nhanh hơn, không tốn quota, và không có rủi ro LLM đoán sai.

## 3. Cơ sở dữ liệu

Có 5 bảng danh mục mới. Chúng được nạp từ `backend/data/taxonomy/`, là bản chép từ `D:\DATN\grouping`.

| Bảng               | Số dòng | Nội dung                                                                                 |
| ------------------ | ------: | ---------------------------------------------------------------------------------------- |
| `isced_fields`     |     110 | mã, tên, narrow, broad, mô tả phạm vi, `selectable` (`9999` = false), `vector` bge-m3        |
| `soc_major_groups` |      23 | `11-0000` … `55-0000`                                                                    |
| `onet_occupations` |   1.016 | mã, tên, mô tả, `soc_detailed/broad/minor/major`, `vector_doc`, `vector_title`           |
| `onet_alt_titles`  |  58.575 | Alternate Titles + Short Title + Sample of Reported Titles; `vector` halfvec là tùy chọn |
| `taxonomy_aliases` |     228 | giá trị đã làm sạch → mã. Gồm quy ước dự án và kết quả Kaggle (`bang_tra_*.csv`), kèm cờ `needs_review` |

Bảng `learner_profiles` có thêm 7 cột:

- mã: `field_isced_code` (FK), `career_onet_code` (FK), `career_soc_major` (FK);
- chữ người học đã gõ: `field_input`, `career_input`;
- cách ra mã: `field_match`, `career_match`.

Hai ràng buộc CHECK:

- `ck_profile_isced_known`: `field_isced_code <> '9999'`.
- `ck_profile_onet_major`: nhóm SOC major phải khớp 2 chữ số đầu của mã nghề.

## 4. Hồ sơ đã có trước khi ràng buộc

| Loại tài khoản          | Xử lý khi chạy migration                                                                              |
| ----------------------- | ----------------------------------------------------------------------------------------------------- |
| Dataset (14.237 người)  | Gán mã từ bảng tra Kaggle (`field_match = dataset_map`). **Giữ nguyên văn bản gốc**, vì vector User Profile phải khớp notebook. Ngành `9999` không được gán mã. |
| Web (người đăng ký mới) | Khớp tất định được thì đổi văn bản sang tên chuẩn. Không khớp thì giữ chữ cũ; giao diện báo *"chưa thuộc danh mục, hãy chọn lại"*. |

Khi lưu hồ sơ, giá trị nào **không được chọn lại** thì giữ nguyên văn bản. Vì vậy tài khoản dataset chỉ đổi sang tên chuẩn khi người học chủ động chọn lại ngành hoặc nghề.

## 5. API

| Phương thức | Đường dẫn                                | Mô tả                                                         |
| ----------- | ---------------------------------------- | ------------------------------------------------------------- |
| GET         | `/api/meta/taxonomy/isced`               | 109 mã ISCED chọn được (để duyệt danh mục)                    |
| GET         | `/api/meta/taxonomy/isced/search?q=`     | Ứng viên ISCED: tất định → chữ → bge-m3 top-6                 |
| GET         | `/api/meta/taxonomy/onet/search?q=`      | Ứng viên O\*NET: tất định → chữ (cả chức danh thay thế) → bge-m3 top-12, kèm `soc_majors` để lùi về nhóm nghề |
| GET         | `/api/meta/taxonomy/soc-majors`          | 23 nhóm SOC major                                             |
| PUT         | `/api/me/profile`                        | Nhận `field_isced_code`, `career_onet_code`, `career_soc_major` (+ `*_input`, `*_match`). Nếu chỉ gửi chữ (`field_of_study` / `career_goal`), chữ đó phải khớp tất định; nếu không, trả **422 `taxonomy_unresolved`** kèm `details.candidates`. |
| GET         | `/api/me/profile`                        | Thêm khối `taxonomy`: mã, thứ bậc, cách ra mã, trạng thái `ok` / `legacy_text` / `empty` |
| GET         | `/api/meta/profile-options`              | Thêm `popular_fields`, `popular_careers` (theo mã), dùng làm chip chọn nhanh |

Thêm `semantic=false` vào hai API search để bỏ bước bge-m3, chỉ dùng tra cứu. Nếu bộ mã hóa chưa nạp, API tự bỏ bước này và trả `semantic_used: false`.

## 6. Giao diện (User Profile → bước *Field & Career*)

- **Ô tìm có gợi ý:** gõ tên ngành hoặc nghề để tìm. Dùng phím ↑/↓/Enter để chọn. Mỗi dòng có mã, tên, thứ bậc và nhãn cách khớp.
- **Ô sau khi chọn:** hiển thị mã, tên chuẩn, thứ bậc (broad › narrow, hoặc nhóm SOC major) và chữ người học đã gõ. Có nút *Change* và nút xóa.
- **Chọn nhanh:** chip các ngành và nghề phổ biến trong dữ liệu.
- **Duyệt danh mục:** danh sách 109 ngành ISCED, nhóm theo broad.
- **Career Goal:** nếu không có nghề phù hợp, chọn **chỉ nhóm nghề lớn**. Đây là tầng lùi của file gom nhóm.

## 7. Vận hành

```powershell
cd app\backend
.venv\Scripts\python -m scripts.migrate_taxonomy status
.venv\Scripts\python -m scripts.migrate_taxonomy apply                 # ~5 phút (mã hóa 109 + 2×1.016 văn bản, có cache)
.venv\Scripts\python -m scripts.migrate_taxonomy apply --alt-vectors   # thêm vector 58.575 chức danh (~70 phút CPU)
.venv\Scripts\python -m scripts.migrate_taxonomy rollback              # khôi phục văn bản từ backup, gỡ cột + bảng
```

- **Phải chạy `apply` trước khi khởi động backend** bản mới, vì model đã khai báo các cột mới.
- Mỗi lần `apply` đều ghi backup `backend/backups/taxonomy_migration_<thời gian>.json`.
- Chạy lại nhiều lần vẫn an toàn.

## 8. Hạn chế

- Không có `--alt-vectors` thì bước gần nghĩa chỉ so với *tên + mô tả* và *tên nghề*. Notebook so thêm với chức danh thay thế gần nhất. Chức danh thay thế vẫn được tra theo chữ (trùng hẳn, chứa cụm từ).
- Bảng tra Kaggle có cờ `needs_review` (22 ngành, 18 mục tiêu chưa duyệt tay). Gợi ý từ các dòng này vẫn hiện, nhưng người học là người quyết định cuối.
- Văn bản ngành và nghề của tài khoản dataset vẫn là chữ gốc. Nếu muốn đồng bộ tên chuẩn cho cả dataset, cần huấn luyện và kiểm tra lại parity với notebook.
