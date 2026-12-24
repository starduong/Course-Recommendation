# Ràng buộc Ngành học → CIP 2020 và Mục tiêu nghề nghiệp → O\*NET-SOC 2019

> Cơ sở: notebook `D:\DATN\BaoCao54_Final_can_bang.ipynb` (bảng tra `data_Final_can_bang/nganh_cip.json`) và
> `D:\DATN\grouping\cach_gom_nhom_nganh_muctieu.md` (mục tiêu nghề).
> Mã nguồn: `backend/app/services/taxonomy_service.py`, `backend/scripts/migrate_taxonomy.py`,
> `frontend/src/components/TaxonomyPicker.tsx`.

## 1. Mục tiêu

Trước đây ô **Field of Study** và **Career Goal** trong User Profile là ô chữ tự do. Vì vậy cùng một ngành có nhiều cách ghi, ví dụ `MBA`, `Business Administration` và `business admin`.

Bây giờ hai ô này bị **ràng buộc theo danh mục chuẩn**:

| Ô trên hồ sơ   | Danh mục                                       | Mã được lưu                                         | Văn bản đưa vào mô hình (chunk BGE-M3 / BM25) |
| -------------- | ---------------------------------------------- | --------------------------------------------------- | ---------------------------------------- |
| Field of Study | **CIP 2020** (NCES): 2.325 mã 6 chữ số, **2.143 chọn được** | `field_cip_code`, ví dụ `11.0701` | **Định nghĩa CIP** (`CIPDefinition`) của mã đã chọn; không có định nghĩa thì dùng tên |
| Career Goal    | **O\*NET-SOC 2019** (O\*NET 31.0): **1.016 nghề** | `career_onet_code` (ví dụ `15-1252.00`); `career_soc_major` suy từ 2 chữ số đầu của mã | Mô tả nghề O\*NET (xem §1.1) |

Mục tiêu nghề luôn là **1 nghề cụ thể**. Nhóm nghề lớn chỉ dùng để duyệt danh mục, không lưu riêng: PUT chỉ có
`career_soc_major` trả 422; CHECK `ck_profile_career_onet` và `ck_profile_major_from_onet` chặn ở DB.

Mã CIP **không chọn được** (`selectable = false`): 145 mã *Moved to* (đã chuyển sang mã khác), 7 mã *Deleted*, 30 mã *Reserved*. Các mã này vẫn có trong bảng để tra cứu, nhưng API tìm kiếm không trả về và PUT hồ sơ từ chối chúng.

Người học vẫn **gõ tự do để tìm**, nhưng chỉ lưu được giá trị **đã chọn trong danh sách**.

Các quy tắc chặt:

- Chữ tự do chỉ được nhận khi khớp tất định **đúng một mục** của danh mục (trùng tên, mã, chức danh thay thế duy nhất, quy ước, bảng tra). Mọi trường hợp khác trả 422 kèm danh sách ứng viên.
- `field_of_study` / `career_goal` luôn là **tên chuẩn** của mã đã lưu (tên CIP / tên nghề O\*NET). Chữ người học gõ
  (hoặc chữ gốc của dữ liệu) nằm ở `field_input` / `career_input`. CHECK `ck_profile_field_coded` /
  `ck_profile_career_onet`: có chữ thì phải có mã, nên DB không còn chữ tự do ngoài danh mục.
- Hồ sơ đã có mã: giao diện hiện **ô đã chọn** (mã, tên, thứ bậc). Hồ sơ chưa có mã: hiện **khung tìm và chọn**.

### 1.1. O\*NET được dùng như thế nào

O\*NET 31.0 (Bộ Lao động Hoa Kỳ, 08/2026) mô tả 1.016 nghề, gồm tên nghề, đoạn mô tả công việc, 54.269 tên gọi khác
(*Job Titles*), 18.838 nhiệm vụ (*Task Statements*) và 31.821 phần mềm, công cụ (*Software Skills*). Các con số này đã
được đối chiếu với file gốc `db_31_0_text.zip`; tên và mô tả của 1.016 nghề trong bảng `onet_occupations` trùng 100%.

**Quan hệ với SOC 2018.** O\*NET-SOC 2019 xây trên SOC 2018 (Standard Occupational Classification, BLS). SOC 2018 có
4 cấp: 23 nhóm lớn → 98 nhóm nhỏ → 459 nhóm nghề → 867 nghề chi tiết. O\*NET lấy 867 nghề chi tiết làm gốc (mã đuôi
`.00`) rồi tách 76 nghề trong số đó thành 149 nghề con (đuôi `.01`, `.02`…): 867 + 149 = **1.016**. Mã O\*NET =
`<nghề chi tiết SOC>.<đuôi>`, ví dụ `15-2051.01` *Business Intelligence Analysts* là nghề con của `15-2051` (gốc
`15-2051.00` *Data Scientists*), thuộc nhóm lớn `15-0000` *Computer and Mathematical Occupations*. Bảng
`onet_occupations` chỉ lưu hai cấp SOC suy **chắc chắn** từ mã: `soc_detailed` (7 ký tự đầu) và `soc_major` (2 chữ số
đầu). Nhóm nhỏ / nhóm nghề không suy được bằng cách cắt mã (ví dụ nhóm nhỏ `15-1200` nhưng `15-2000`) nên không lưu.
Test `test_onet_codes_follow_soc_2018` kiểm tra các con số trên.

| Thành phần O\*NET | Dùng trong app |
|---|---|
| Tên nghề | Hiển thị, tra mã (trùng tên), vector `vector_title` để gợi ý gần nghĩa; chunk mục tiêu khi nghề không có mô tả |
| Đoạn mô tả | **Chunk mục tiêu nghề** của hồ sơ (BM25 + BGE‑M3); vector `vector_doc` = tên + mô tả để gợi ý gần nghĩa |
| 54.269 tên gọi khác | Chỉ để tra mã từ chữ người học gõ, cùng Short Title và 8.189 *Sample of Reported Titles* (bảng `onet_alt_titles`, 58.575 dòng sau khi bỏ trùng) |
| Nhiệm vụ, phần mềm / công cụ | Không dùng |

Chunk mục tiêu nghề theo đúng biến thể notebook dùng cho kết quả chính (`os_cuoi` = *"mô tả thay tên"*): đoạn mô tả
thay cho tên nghề, tên chỉ được dùng khi không có mô tả. Notebook có thử biến thể *"tên. mô tả"* (bước 6b) nhưng không
chọn làm kết quả chính.

## 2. Quy trình gán mã

| Bước | Ngành (CIP 2020)                                   | Mục tiêu nghề (O\*NET)                                    |
| ---- | -------------------------------------------------- | --------------------------------------------------------- |
| 1    | `nganh_key`: làm sạch chữ, mở rộng viết tắt, bỏ tiền tố bằng cấp | `goal_key` (chép từ notebook gom nhóm)       |
| 2    | Khớp tất định theo thứ tự: nhập thẳng mã (`11.0701` hoặc `110701`) → quy ước dự án `QUY_TAC_NGANH` → bảng tra notebook `nganh_cip.json` → trùng tên CIP | Nhập thẳng mã → bảng tra notebook `mo_ta_nghe.json` → trùng tên nghề O\*NET → trùng **đúng một** chức danh thay thế |
| 3    | Gợi ý theo chữ: tên (trọng số 1,0), tên series 4 chữ số (0,9), định nghĩa (0,7) | Tên nghề và 58.575 chức danh thay thế |
| 4    | bge-m3 top-6 trên `cip_programs.vector` (pgvector) | bge-m3 top-12 = max(tên + mô tả, tên)                     |
| 5    | **Người học** chọn 1 mã trong danh sách ứng viên   | như bên trái                                              |
| 6    | **Khóa ngoại + CHECK** trong PostgreSQL: không lưu được mã ngoài danh mục hay sai định dạng | như bên trái |

Trùng tên CIP chấp nhận cả tên đầy đủ, tên bỏ đuôi *", General"* và từng vế quanh dấu "/" (ví dụ *Data Science* của `30.7001 Data Science, General`). Khóa phụ chỉ được dùng khi nó trỏ tới **đúng một** mã.

Bảng tra notebook đứng **trước** trùng tên CIP, vì một số tên ngành trùng tên một mã CIP khác mã notebook đã chọn (ví dụ *Music*: notebook `50.0901`, trùng tên ra `36.0115` – nhạc giải trí). `QUY_TAC_NGANH` dùng **đúng mã của notebook** cho mọi khóa có trong `nganh_cip.json`. `migrate_taxonomy apply` dừng với lỗi nếu hai nguồn lệch nhau; test `test_rules_agree_with_notebook_map` và `test_every_notebook_field_resolves_to_notebook_code` kiểm tra lại điều này.

Mục tiêu nghề làm tương tự: bảng tra `mo_ta_nghe.json` của notebook (67 mục tiêu gốc → tên nghề O\*NET, phủ 2.212/2.284
người) đứng trước mọi cách khớp khác; test `test_every_notebook_goal_resolves_to_notebook_occupation`. Bảng tra gom
nhóm cũ (Kaggle, LLM gán) **không dùng**: notebook không lấy nó, và nó có ca sai rõ (*"It would have been a great help
10 years ago…"* → *Wind Turbine Service Technicians*) cùng 60 dòng chỉ trỏ tới nhóm nghề.

Mỗi gợi ý có nhãn cho biết **vì sao** nó xuất hiện: *Quy ước dự án*, *Trùng tên CIP / O\*NET*, *Trùng chức danh thay thế*, *Bảng tra từ dữ liệu*, *Khớp theo chữ*, *Gần nghĩa (bge-m3)* kèm điểm cosine. Cách ra mã được lưu vào `field_match` / `career_match` để truy vết.

**Vì sao không gọi LLM khi người học nhập?** Notebook cần LLM vì không thể hỏi lại người trong dữ liệu. Trên web, người học có mặt nên tự chọn đáp án: nhanh hơn, không tốn quota, không có rủi ro LLM đoán sai.

## 3. Cơ sở dữ liệu

Bảng danh mục được nạp từ `backend/data/taxonomy/`:

| Bảng               | Số dòng | Nguồn / nội dung                                                                          |
| ------------------ | ------: | ---------------------------------------------------------------------------------------- |
| `cip_programs`     |   2.325 | `cip_2020.csv` (tạo từ `CIPCode2020_nces.csv` của NCES): mã, tên, định nghĩa, series 4 chữ số, nhóm 2 chữ số, `action`, tham chiếu chéo, ví dụ, `selectable`, `vector` bge-m3 |
| `soc_major_groups` |      23 | `11-0000` … `55-0000`                                                                    |
| `onet_occupations` |   1.016 | mã, tên, mô tả, `soc_detailed` (867 giá trị), `soc_major` (23), `vector_doc`, `vector_title` |
| `onet_alt_titles`  |  58.575 | Alternate Titles + Short Title + Sample of Reported Titles; `vector` halfvec là tùy chọn |
| `taxonomy_aliases` |     162 | giá trị đã làm sạch → mã. Ngành: quy ước dự án (`quy_tac`) + bảng tra notebook `nganh_cip.json`; mục tiêu: bảng tra notebook `mo_ta_nghe.json` (`method = notebook`, kèm số người trong dữ liệu) |

Văn bản dùng để mã hóa vector cho mỗi mã CIP: `"{tên}. Field of education: {series}; {nhóm}. {định nghĩa}"`. Chỉ mã chọn được mới có vector.

Cột của `learner_profiles` liên quan (ngành / nghề **chính** = lựa chọn thứ nhất):

- mã: `field_cip_code` (FK → `cip_programs`), `career_onet_code` (FK), `career_soc_major` (FK, luôn = nhóm của nghề);
- chữ người học đã gõ: `field_input`, `career_input`;
- cách ra mã: `field_match`, `career_match`.

**Nhiều ngành / nhiều nghề (từ 23/12/2026).** Người học chọn tối đa **5 ngành và 5 mục tiêu nghề**. Lựa chọn thứ 2…5 nằm ở bảng `learner_profile_extras` (`kind` = `field` | `career`, `position` 2–5, `cip_code` / `onet_code` là FK tới danh mục, `input_text`, `match_method`). Mọi lựa chọn chịu cùng ràng buộc với lựa chọn chính: phải thuộc danh mục, chữ hiển thị là tên chuẩn của mã, không trùng mã trong một hồ sơ. Chi tiết bảng: [DATABASE.md](DATABASE.md) §2.1.

Ràng buộc CHECK:

- `ck_profile_cip_format`: `field_cip_code` có dạng `NN.NNNN`.
- `ck_profile_onet_major`: nhóm SOC major phải khớp 2 chữ số đầu của mã nghề.
- `ck_profile_field_coded`: `field_of_study` khác NULL thì `field_cip_code` phải khác NULL.
- `ck_profile_career_onet`: `career_goal` khác NULL thì `career_onet_code` phải khác NULL.
- `ck_profile_major_from_onet`: `career_soc_major` khác NULL thì `career_onet_code` phải khác NULL (không lưu riêng nhóm).

## 4. Gán mã cho hồ sơ đã có

`migrate_taxonomy apply` gồm:

1. **backfill** – tài khoản dataset: gán lại mã cho **mọi** hồ sơ từ chữ gốc (`field_input` / `career_input`), nên mã
   luôn theo bảng tra hiện hành. Tài khoản web: chỉ gán cho giá trị chưa có mã (lựa chọn của người học được giữ).
2. **sync_text** – `field_of_study` / `career_goal` := tên chuẩn của mã; chữ gốc ở `*_input`. Giá trị không có mã (kể
   cả hồ sơ cũ chỉ có nhóm SOC major) chuyển sang `*_input`, `field_of_study` / `career_goal` / `career_soc_major` = NULL.
3. **add_checks** – `ck_profile_field_coded`, `ck_profile_career_onet`, `ck_profile_major_from_onet` (gỡ
   `ck_profile_career_coded` cũ, vốn cho phép chỉ có nhóm nghề).

`migrate_taxonomy sync` chạy riêng bước 2–3. Đổi mã ⇒ phải dựng lại chunk hồ sơ và mô hình (§7). Kết quả: §8.

## 5. API

| Phương thức | Đường dẫn                                | Mô tả                                                         |
| ----------- | ---------------------------------------- | ------------------------------------------------------------- |
| GET         | `/api/meta/taxonomy/cip/families`        | 50 nhóm CIP 2 chữ số, kèm số mã chọn được                     |
| GET         | `/api/meta/taxonomy/cip?family=11`       | Mã CIP chọn được (lọc theo nhóm nếu có `family`), không kèm định nghĩa |
| GET         | `/api/meta/taxonomy/cip/search?q=`       | Ứng viên CIP: tất định → chữ → bge-m3 top-6, kèm định nghĩa   |
| GET         | `/api/meta/taxonomy/onet/search?q=`      | Ứng viên O\*NET: tất định → chữ (cả chức danh thay thế) → bge-m3 top-12 |
| GET         | `/api/meta/taxonomy/soc-majors`          | 23 nhóm SOC major, kèm `n_occupations` (tổng = 1.016)         |
| GET         | `/api/meta/taxonomy/onet?major=15-0000`  | Danh mục 1.016 nghề O\*NET (lọc theo nhóm nếu có `major`), không kèm mô tả |
| PUT         | `/api/me/profile`                        | Nhận `fields` / `careers` = **danh sách đầy đủ** theo thứ tự (tối đa 5 mỗi loại; mỗi phần tử `{code, text?, input?, match?}`; phần tử đầu = ngành / nghề chính; `[]` = xóa). API cũ một giá trị vẫn nhận: `field_cip_code`, `career_onet_code`, `career_soc_major` (+ `*_input`, `*_match`). Nếu chỉ gửi chữ, chữ đó phải khớp tất định; nếu không, trả **422 `taxonomy_unresolved`** kèm `details.candidates` và `details.field` (ví dụ `fields[1]`). Một phần tử sai → cả hồ sơ không bị ghi. |
| GET         | `/api/me/profile`                        | `fields_of_study`, `career_goals` (mọi lựa chọn) + `field_of_study`, `career_goal` (lựa chọn chính). Khối `taxonomy`: `field_cip` (mã, tên, series, nhóm, định nghĩa), nghề, cách ra mã, trạng thái `ok` / `empty`, cùng `fields`, `careers` (đủ danh sách) và `max_choices` = 5 |
| GET         | `/api/meta/profile-options`              | `popular_fields` (mã CIP + thứ bậc + số người), `popular_careers`, dùng làm chip chọn nhanh |

Thêm `semantic=false` vào hai API search để bỏ bước bge-m3. Nếu bộ mã hóa chưa nạp, API tự bỏ bước này và trả `semantic_used: false`.

## 6. Giao diện (User Profile → bước *Field & Career*)

- **Ô tìm có gợi ý:** gõ tên ngành hoặc mã CIP. Dùng phím ↑/↓/Enter để chọn. Mỗi dòng có mã, tên, thứ bậc và nhãn cách khớp.
- **Chọn nhiều (từ 23/12/2026):** mỗi ngành / nghề đã chọn là một thẻ (tên, thứ bậc *nhóm › series*, nút *Change* và nút xóa); các thẻ xếp chồng theo thứ tự chọn, thẻ đầu là ngành / nghề chính. **Ô tìm, chip phổ biến và *Browse by category* luôn hiện bên dưới** để thêm lựa chọn tiếp theo; nhãn `n/5 selected` cạnh tiêu đề. Đủ 5 thì ô tìm ẩn và hiện nhắc gỡ bớt. Mục đã chọn không còn trong chip, danh mục duyệt; trong kết quả tìm thì hiện nhãn *Added* và không chọn lại được. *Change* mở ô tìm ngay tại thẻ đó để thay đúng lựa chọn ấy.
- **Chọn nhanh:** chip các ngành phổ biến trong dữ liệu.
- **Duyệt danh mục:** 2 bước — chọn 1 trong 50 nhóm, rồi chọn ngành trong nhóm (xếp theo series 4 chữ số).
- **Career Goal:** chọn **tối đa 5 trong 1.016 nghề O\*NET**. Gõ tên nghề hoặc tên gọi khác (54.269 *Job Titles* + 8.189 *Reported
  Titles*), hoặc duyệt 2 bước: chọn 1 trong 23 nhóm SOC major (chỉ để thu hẹp), rồi chọn nghề trong nhóm.

## 7. Vận hành

```powershell
cd app\backend
.venv\Scripts\python -m scripts.migrate_taxonomy status
.venv\Scripts\python -m scripts.migrate_taxonomy apply                 # mã hóa 2.143 CIP + 2×1.016 O*NET (có cache)
.venv\Scripts\python -m scripts.migrate_taxonomy apply --alt-vectors   # thêm vector 58.575 chức danh (~70 phút CPU)
.venv\Scripts\python -m scripts.migrate_taxonomy sync                  # chỉ đồng bộ chữ hồ sơ theo mã

# Sau khi đổi danh mục: dựng lại chunk hồ sơ và mô hình
.venv\Scripts\python -m scripts.backfill_profile_chunks
.venv\Scripts\python -m scripts.build_hybrid
.venv\Scripts\python -m scripts.extend_hybrid_catalog --from-build logs\hybrid_eval_<thời gian>.pkl
```

- **Phải chạy migration trước khi khởi động backend**, vì model đã khai báo các cột danh mục.
- `apply` / `sync` ghi `backend/backups/taxonomy_migration_<thời gian>.json` (chữ + mã của mọi hồ sơ trước khi chạy).
  `rollback` trả chữ từ file này rồi gỡ cột và bảng danh mục.

## 8. Trạng thái dữ liệu và hạn chế

Trạng thái 13/12/2026 (sau `migrate_taxonomy apply`):

| Nhóm hồ sơ | Kết quả |
|---|---|
| Ngành, dataset | Dữ liệu gốc có 2.317 hồ sơ ghi ngành. **2.293 có mã CIP** (2.129 theo quy ước dự án, 164 theo bảng tra notebook / trùng tên CIP); `field_of_study` = tên CIP, chữ gốc ở `field_input`. Mọi tên ngành có trong `nganh_cip.json` ra đúng mã notebook |
| Ngành, dataset chưa có mã: 24 | 21 tên ngoài bảng tra notebook, phần lớn không phải tên ngành (*University*, *Ph.D.*, *DL*, *BA*, *dissertation*, *research*, *science*…), một số là ngành hẹp hoặc tiếng nước ngoài (*Quantity Surveying*, *nonlinear optics*, *Psicología*, *jornalismo*). Chữ gốc ở `field_input`, `field_of_study` = NULL; không tạo chunk ngành |
| Mục tiêu, dataset | Dữ liệu gốc có 2.284 hồ sơ ghi mục tiêu. **2.212 có nghề O\*NET**, đúng bằng số người notebook có mô tả nghề, và trùng nghề notebook 2.212/2.212; `career_goal` = tên nghề, chữ gốc ở `career_input` |
| Mục tiêu, dataset chưa có mã: 72 | Câu ngoài bảng tra notebook, phần lớn không nêu nghề (*apply to your work*, *strengthen my career*, *show off to potential employers*…). Chữ gốc ở `career_input`, `career_goal` = NULL; không tạo chunk mục tiêu |
| Web | Mọi hồ sơ có ngành / mục tiêu đều có mã |

Mô hình đang phục vụ: `hybrid-lambda-20261220-213451` ([HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md) §5).

**Hạn chế:**

- Notebook giữ chữ gốc làm chunk cho giá trị ngoài bảng tra; app không tạo chunk cho giá trị chưa có mã (24 ngành,
  72 mục tiêu).
- Không có `--alt-vectors` thì bước gần nghĩa cho nghề chỉ so với *tên + mô tả* và *tên nghề*.
