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
| 4    | **Không gợi ý gần nghĩa** (bỏ bge-m3 từ 26/12/2026): chữ gõ không khớp bước 2–3 thì danh sách trống | như bên trái |
| 5    | **Người học** chọn 1 mã trong danh sách ứng viên   | như bên trái                                              |
| 6    | **Khóa ngoại + CHECK** trong PostgreSQL: không lưu được mã ngoài danh mục hay sai định dạng | như bên trái |

Trùng tên CIP chấp nhận cả tên đầy đủ, tên bỏ đuôi *", General"* và từng vế quanh dấu "/" (ví dụ *Data Science* của `30.7001 Data Science, General`). Khóa phụ chỉ được dùng khi nó trỏ tới **đúng một** mã.

Bảng tra notebook đứng **trước** trùng tên CIP, vì một số tên ngành trùng tên một mã CIP khác mã notebook đã chọn (ví dụ *Music*: notebook `50.0901`, trùng tên ra `36.0115` – nhạc giải trí). `QUY_TAC_NGANH` dùng **đúng mã của notebook** cho mọi khóa có trong `nganh_cip.json`. `migrate_taxonomy apply` dừng với lỗi nếu hai nguồn lệch nhau; test `test_rules_agree_with_notebook_map` và `test_every_notebook_field_resolves_to_notebook_code` kiểm tra lại điều này.

Mục tiêu nghề làm tương tự: bảng tra `mo_ta_nghe.json` của notebook (67 mục tiêu gốc → tên nghề O\*NET, phủ 2.212/2.284
người) đứng trước mọi cách khớp khác; test `test_every_notebook_goal_resolves_to_notebook_occupation`. Bảng tra gom
nhóm cũ (Kaggle, LLM gán) **không dùng**: notebook không lấy nó, và nó có ca sai rõ (*"It would have been a great help
10 years ago…"* → *Wind Turbine Service Technicians*) cùng 60 dòng chỉ trỏ tới nhóm nghề.

Mỗi gợi ý có nhãn cho biết **vì sao** nó xuất hiện: *Quy ước dự án*, *Trùng tên CIP / O\*NET*, *Trùng chức danh thay thế*, *Bảng tra từ dữ liệu*, *Khớp theo chữ* kèm điểm khớp. Cách ra mã được lưu vào `field_match` / `career_match` để truy vết.

**Vì sao bỏ gợi ý gần nghĩa (26/12/2026)?** Bước bge-m3 luôn trả top-6 / top-12 mã gần nhất, kể cả khi người học gõ bừa (*asdfgh*, *hello world*), nên danh sách hiện các mục không liên quan. Nay mọi ứng viên phải khớp chữ: mỗi từ gõ vào là đầu một từ trong tên, series, định nghĩa (ngành) hoặc tên nghề, chức danh thay thế (nghề). Không khớp thì hiện *No matching field / occupation* kèm nút *browse by category*. Đánh đổi: gõ sai chính tả (*computr science*) cũng ra danh sách trống. Test `test_search_needs_real_word_match`, `test_search_items_contain_typed_words`.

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
| GET         | `/api/meta/taxonomy/cip/search?q=`       | Ứng viên CIP: tất định → khớp chữ (tối đa `k` = 10), kèm định nghĩa; không khớp → `items: []` |
| GET         | `/api/meta/taxonomy/onet/search?q=`      | Ứng viên O\*NET: tất định → khớp chữ (cả chức danh thay thế, tối đa `k` = 12); không khớp → `items: []` |
| GET         | `/api/meta/taxonomy/soc-majors`          | 23 nhóm SOC major, kèm `n_occupations` (tổng = 1.016)         |
| GET         | `/api/meta/taxonomy/onet?major=15-0000`  | Danh mục 1.016 nghề O\*NET (lọc theo nhóm nếu có `major`), không kèm mô tả |
| PUT         | `/api/me/profile`                        | Nhận `fields` / `careers` = **danh sách đầy đủ** theo thứ tự (tối đa 5 mỗi loại; mỗi phần tử `{code, text?, input?, match?}`; phần tử đầu = ngành / nghề chính; `[]` = xóa). API cũ một giá trị vẫn nhận: `field_cip_code`, `career_onet_code`, `career_soc_major` (+ `*_input`, `*_match`). Nếu chỉ gửi chữ, chữ đó phải khớp tất định; nếu không, trả **422 `taxonomy_unresolved`** kèm `details.candidates` và `details.field` (ví dụ `fields[1]`). Một phần tử sai → cả hồ sơ không bị ghi. |
| GET         | `/api/me/profile`                        | `fields_of_study`, `career_goals` (mọi lựa chọn) + `field_of_study`, `career_goal` (lựa chọn chính). Khối `taxonomy`: `field_cip` (mã, tên, series, nhóm, định nghĩa), nghề, cách ra mã, trạng thái `ok` / `empty`, cùng `fields`, `careers` (đủ danh sách) và `max_choices` = 5 |
| GET         | `/api/meta/profile-options`              | `popular_fields` (mã CIP + thứ bậc + số người), `popular_careers`, dùng làm chip chọn nhanh |

Hai API search không gọi bộ mã hóa nên chạy được cả khi BGE-M3 chưa nạp. Tham số `semantic` và trường `semantic_used` đã bỏ (26/12/2026).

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
.venv\Scripts\python -m scripts.migrate_taxonomy sync                  # chỉ đồng bộ chữ hồ sơ theo mã
.venv\Scripts\python -m scripts.build_curated_taxonomy                   # dựng data\taxonomy\curated_texts.json (§9)
.venv\Scripts\python -m scripts.migrate_taxonomy curate                # áp curated_texts.json lên DB (có backup)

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
- Cột vector của `cip_programs`, `onet_occupations`, `onet_alt_titles` vẫn được `migrate_taxonomy apply` ghi nhưng ô tìm không còn đọc (bỏ gợi ý gần nghĩa 26/12/2026); gõ sai chính tả không ra ứng viên, người học dùng *Browse by category*.

## 9. Văn bản bổ sung: định nghĩa mã "Other" và chip *Suggested* (26/12/2026)

Định nghĩa ngành (CIP) và mô tả nghề (O\*NET) vừa hiện khi rê chuột lên thẻ đã chọn, vừa là **chunk hồ sơ** mà BGE-M3 và
BM25 so với khóa học. Có hai vấn đề:

- **236 mã "Other" chọn được** (xx.xx99, ví dụ 30.7099 *Data Science, Other*) chỉ có câu NCES *"Any instructional
  program in … not listed above."*. Câu này không nói gì về nội dung. Chữ *instructional*, *program* lại khớp BM25 với
  khóa lạc đề, ví dụ *Stanford Introduction to Food and Health* lọt Top-10 của 11.0299 *Computer Programming, Other*.
- **6 chip *Suggested*** (3 ngành, 3 nghề) phải cho Top-10 nhìn tên là thấy đúng ngành / nghề.

**Cách làm.** File gốc NCES / O\*NET giữ nguyên. Văn bản mới nằm ở `backend/data/taxonomy/curated_texts.json`, do
`scripts/build_curated_taxonomy.py` dựng; `migrate_taxonomy` áp lên khi nạp danh mục (`load_sources`) và qua lệnh
`curate` (§7). Mỗi mục lưu `text`, `original` (văn bản gốc), `basis` (lấy từ đâu), `method`, và kết quả chấm. Giao diện
ghi *"CIP 2020 definition · expanded"* (hoặc *O\*NET occupation description · expanded*) kèm dòng nghiêng nêu nguồn
(`definition_basis` / `description_basis` của API chi tiết). Mọi câu đều lấy từ NCES CIP 2020 hoặc O\*NET 31.0 (Task
Statements, Software Skills › Hot Technology), không viết thêm.

### 9.1. 234 mã "Other" (cách C)

Định nghĩa mới ghép từ chính file NCES: chủ đề của mã + tên các chương trình cụ thể cùng series + định nghĩa đầy đủ của
chúng + ví dụ NCES. Với mã xx.9999 ("Other" của cả nhóm): các series của nhóm + định nghĩa nhóm 2 chữ số.

Chấm trên engine (người dùng mới chỉ chọn ngành, Top-10, 278 khóa) cho 128 mã thuộc các nhóm có khóa học. *Đúng lĩnh
vực* = khóa có lĩnh vực hợp với nhóm CIP. *Bạn giả* = khóa lĩnh vực không hợp, chỉ khớp ngành qua chữ khuôn mẫu
(*instructional*, *program*…).

| Biến thể | Văn bản | Đúng lĩnh vực @10 | #1 đúng lĩnh vực | Bạn giả |
|---|---|---:|---:|---:|
| A | gốc NCES | 32,7% | 42,4% | 578 |
| B | tên + "không thuộc các chương trình: …" + ví dụ | 38,2% | 51,1% | 254 |
| **C** | **B + định nghĩa các chương trình cùng series** | **42,8%** | **61,2%** | **13** |
| D | tên + định nghĩa mã General cùng series + ví dụ | 41,5% | 52,5% | 51 |

Áp C cho 234 mã. Hai mã "Other" còn lại là chip *Suggested* (§9.2).

### 9.2. 6 chip *Suggested*

Thước đo: số khóa Top-10 có **tên** chứa từ của ngành / nghề (người dùng mới, chỉ chọn 1 mục; cặp = chọn cả ngành và
nghề). Thử nhiều văn bản cho mỗi mã; bỏ văn bản nào kéo khóa lạc đề lên đầu dù tăng số đếm.

| Chip | Văn bản dùng | Trước | Sau |
|---|---|---:|---:|
| 30.7099 Data Science, Other ⁴ ⁵ | câu đầu định nghĩa 30.7101 *Data Analytics, General* + 5 chủ đề giảng dạy của 30.7001 *Data Science, General* / 27.0501 *Statistics, General* | 6/10 | 10/10 |
| 11.0299 Computer Programming, Other | task "programming and program coding" + 9 ngôn ngữ trong Hot Technologies của O\*NET 15-1251.00 *Computer Programmers* | 8/10 | 7/10 ¹ |
| 52.1402 Marketing Research | định nghĩa gốc + danh mục nội dung của 52.1404 *Digital Marketing* | 2/10 | 3/10 ² |
| 15-2051.00 Data Scientists ⁵ | 2 task quan trọng nhất của nghề trên O\*NET (thay mô tả gốc) | 10/10 | 10/10 |
| 15-1254.00 Web Developers | mô tả gốc + 1 task + Hot Technologies của nghề | 5/10 | 9/10 |
| 13-1199.06 Online Merchants | giữ nguyên mô tả O\*NET ³ | 4/10 | 4/10 |
| Cặp Data Science, Other + Data Scientists ⁵ | | 9/10 | 10/10 |
| Cặp Computer Programming, Other + Web Developers | | 8/10 | 9/10 ¹ |
| Cặp Marketing Research + Online Merchants | | 4/10 | 4/10 ² |

¹ Thước đo bằng tên không bắt *Introduction to Front-End Development*, *Introduction to TensorFlow*. Đọc tên: ngành riêng
có #1 *Tools for Data Science*, 9 khóa còn lại là lập trình (bản gốc cũng 9/10, lệch *Technical Support Fundamentals* ở
#5); cặp với Web Developers cả 10 khóa là lập trình / web (bản gốc 9/10, cũng lệch *Technical Support Fundamentals*). Lợi
ích chính là thay được câu rỗng; chất lượng Top-10 của ngành riêng giữ nguyên. Bản liệt kê
đủ 12 ngôn ngữ đưa *Technical Support Fundamentals* lên #2; các bản diễn giải định nghĩa NCES 11.0201 chỉ đạt 4–5/10 vì chữ
*design*, *methods* kéo *Fundamentals of Graphic Design*, *Foundations of UX Design* lên.

² **Trần của nhóm kinh doanh:** với người dùng mới chỉ có khoảng 5 khóa marketing / e-commerce đủ điều kiện (*Foundations of
Digital Marketing and E-commerce*, *Introduction to Social Media Marketing*, *Brand Management*, *Google SEO Fundamentals*,
*Supply Chain Logistics*). Khóa 2–7 của chuỗi Google Digital Marketing & E-commerce bị luật chuỗi chặn; *The Strategy of
Content Marketing*, *Marketing in a Digital World* thiếu kỹ năng đầu vào. Văn bản mới đưa 2 khóa marketing lên #1–#2 (trước
là *Successful Negotiation*, *Brand Management*) và tăng số khóa thuộc lĩnh vực Business trong Top-10 từ 6 lên 8. Không văn
bản nào vượt được trần này mà không kéo khóa lạc đề (bản rút gọn kéo *Ecology*, *The Science of Well-Being* lên #3–#4).

³ Đã thử thêm 2 task O\*NET của nghề (*online storefront marketing… search engine criteria*, *e-mail marketing programs*).
Số đếm lên 5/10 nhưng khóa thứ 5 là *Write Professional Emails in English* (chỉ trùng chữ *email*); khóa đúng chủ đề vẫn là 4.
Văn bản đó còn đẩy *Business English: Networking* lên #2 thay *Introduction to Social Media Marketing*, cả khi ghép với
Marketing Research. Vì vậy giữ mô tả gốc.

⁴ Văn bản này được chấm khi chip còn là 30.7199 *Data Analytics, Other* (cột *Trước* = câu gốc "Any instructional program in
data analytics not listed above."). Vì Top-10 toàn khóa *Data Science*, chip chuyển sang mã CIP có thật 30.7099 *Data
Science, Other* và mang theo nguyên văn bản; 30.7199 về định nghĩa cách C như các mã "Other" khác. Chunk ngành chỉ dùng
định nghĩa nên Top-10 không đổi (đã chạy lại: 5 bước Phần 1, 9 danh sách chip và kịch bản 1B-A giống hệt).

⁵ **Chọn theo luồng demo Phần 1 (26/12/2026).** Yêu cầu: chỉ ngành 30.7099, chỉ nghề Data Scientists và cặp ngành +
nghề đều **không có khóa lạc đề** (tên không có chữ *data*) và **không có khóa AI thuần** (tên có *AI / Artificial
Intelligence / ChatGPT / LangChain / Generative / GPT / LLM* mà không có *data*); khóa AI về dữ liệu (*Data Analytics
Course with Generative AI*, *Python for Data Science, AI & Development*) được phép; thêm sở thích Machine Learning thì khóa
AI thuần phải xuất hiện. Văn bản trước đó vi phạm: câu 30.7101 đơn lẻ có #4 *AI Agents 101*, #5 *AI For Everyone*; mô tả
gốc O\*NET có câu *"Apply data mining, data modeling, natural language processing, and machine learning…"* kéo
*Introduction to Artificial Intelligence (AI)* lên #3 khi ghép với 30.7099.

Cách chọn (người dùng mới, 278 khóa, chỉ đọc DB; script nháp: hill climbing):

1. **Ngành:** 2.665 văn bản = 1 trong 6 câu mở đầu dựng từ NCES (30.7101, 30.7103, 30.7001, 52.1302, 11.0802) + 0–6 chủ đề
   giảng dạy lấy nguyên cụm từ danh sách *Includes instruction in…* của 30.7001, 30.7101, 30.7103, 27.0501, 52.1302,
   11.0802. Chỉ 1 văn bản cho 10/10 khóa *data*: *"A program in data science that prepares individuals to generate
   insights from data and identify and predict trends. Includes instruction in computer databases, trend spotting,
   regression analysis, data storage, and data representation."* Các bản lân cận đều có ≥ 1 khóa lạc đề; bỏ hẳn khóa AI
   (kể cả khóa AI về dữ liệu) thì luôn kéo 2–8 khóa lạc đề (*Wind Energy*, *Algorithms, Part I*, *Technical Support…*).
2. **Nghề:** tổ hợp 1–6 câu từ 17 task O\*NET + 4 câu mô tả gốc, chấm đồng thời cặp ngành + nghề và nghề riêng. Nhiều tổ
   hợp đạt 0 lạc đề / 0 AI thuần ở cả hai; chọn 2 task có độ quan trọng cao nhất trên O\*NET (83, 81): *"Analyze,
   manipulate, or process large sets of data using statistical software. Test, validate, and reformulate models to ensure
   accurate prediction of outcomes of interest."* – bản gọn nhất cho 2 khóa AI thuần quay lại khi thêm Machine Learning.

| Hồ sơ | Văn bản trước | Văn bản mới |
|---|---|---|
| Chỉ ngành | 8 khóa *data*, 2 AI thuần (#4, #5) | **10/10 khóa *data***, 0 AI thuần |
| Chỉ nghề | 9 khóa *data* + #3 *Introduction to Artificial Intelligence* | **10/10 khóa *data***, 0 AI thuần |
| Ngành + nghề | 9 khóa *data* + *Introduction to Artificial Intelligence* | **10/10 khóa *data***, 0 AI thuần |
| + sở thích Machine Learning | – | 2 AI thuần (#6 *AI Agents 101*, #9 *AI For Everyone*), 8 khóa *data* |
| + học *Tools for Data Science* (bước 5) | – | 9 khóa *data* (có *What is Data Science?* #6) + *Introduction to Programming with MATLAB* (MATLAB là Hot Technology của nghề) |

Khóa lại bằng test `test_demo_flow_ai_courses_follow_the_machine_learning_interest` (backend/tests/test_api.py).

### 9.3. Ảnh hưởng tới người học trong dữ liệu

- Không người học dataset nào có ngành là mã "Other" (chỉ 2 tài khoản web có 30.7199 / 52.1402; tài khoản 30.7199 nay nhận định nghĩa cách C).
- Online Merchants giữ nguyên văn bản.
- Data Scientists có 92 người học dataset (có khóa test): so với mô tả gốc O\*NET, nDCG@10 0,6300 → 0,6247 (Δ −0,0053,
  KTC95% [−0,0157; +0,0018] chứa 0 – không khác biệt có ý nghĩa), HR@10 0,783 → 0,761 (2/92 người), hạng trung vị của khóa
  đáp án giữ nguyên 2.
- Web Developers có 250 người học dataset: nDCG@10 0,7258 → 0,7273 (Δ +0,0015, khoảng tin cậy 95% [−0,0066; +0,0098]
  chứa 0), tức không đổi có ý nghĩa. Số đo chính của mô hình ([CATALOG_278.md](CATALOG_278.md)) không bị ảnh hưởng.

### 9.4. Tệp và sao lưu

| Tệp | Nội dung |
|---|---|
| `backend/scripts/build_curated_taxonomy.py` | dựng `curated_texts.json` (cách C + chip) |
| `backend/data/taxonomy/curated_texts.json` | 237 mã CIP (234 "Other" + 3 chip ngành), 2 nghề O\*NET (Web Developers, Data Scientists) |
| `backend/scripts/migrate_taxonomy.py` (`curate`) | so mọi mã với *bản gốc + curated_texts.json*, ghi phần khác vào `cip_programs.definition` / `onet_occupations.description` và mã hóa lại vector; mã bị bỏ khỏi file về lại bản gốc; DB đã khớp thì không làm gì |
| `backend/backups/taxonomy_curate_<thời gian>.json` | văn bản + vector cũ trước mỗi lần `curate` (26/12/2026: 07:11, 07:21, 07:23, 07:35, 07:38, 07:41, 08:07, 08:40, 09:35, 09:49 – bản cuối 30.7099 + Data Scientists) |

Chunk hồ sơ tự cập nhật: lần gợi ý sau, `sync_profile_chunks` thấy văn bản ngành / nghề đổi thì mã hóa lại chunk của người
học đó. Không cần huấn luyện lại XGBoost (54 ô không đổi).
