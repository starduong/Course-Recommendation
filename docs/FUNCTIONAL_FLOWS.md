# Luồng hoạt động của các chức năng

Tài liệu mô tả từng chức năng chạy thế nào: người dùng bấm gì, frontend gọi API nào, backend kiểm tra gì, đọc / ghi bảng nào, trả về gì và lỗi nào có thể xảy ra. Đọc từ tổng quan (mục 0) xuống chi tiết từng chức năng (mục 1–10).

- Kiến trúc tổng thể: [ARCHITECTURE.md](ARCHITECTURE.md)
- Endpoint và định dạng dữ liệu: [API.md](API.md)
- Bảng dữ liệu, cách lưu vector: [DATABASE.md](DATABASE.md)
- Thuật toán gợi ý: [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md)

**Ký hiệu trong sơ đồ:** **FE** = frontend (React), **API** = route FastAPI, **SV** = service, **ENG** = `HybridEngine` (bộ máy gợi ý trong bộ nhớ), **DB** = PostgreSQL.

## Mục lục

0. [Tổng quan](#0-tổng-quan)
1. [Đăng ký, đăng nhập, tài khoản demo](#1-đăng-ký-đăng-nhập-tài-khoản-demo)
2. [Cập nhật hồ sơ người học](#2-cập-nhật-hồ-sơ-người-học)
3. [Duyệt và tìm khóa học](#3-duyệt-và-tìm-khóa-học)
4. [Lịch sử học](#4-lịch-sử-học)
5. [Gợi ý khóa học](#5-gợi-ý-khóa-học)
6. [Giải thích *Why this course*](#6-giải-thích-why-this-course)
7. [Tab Compare](#7-tab-compare)
8. [Quản trị](#8-quản-trị)
9. [Nhật ký hoạt động](#9-nhật-ký-hoạt-động)
10. [Khởi động backend và cập nhật mô hình](#10-khởi-động-backend-và-cập-nhật-mô-hình)

## 0. Tổng quan

### 0.1 Hành trình của người học

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG1[" "]
    direction LR
    A["1. Đăng ký /<br/>đăng nhập"] --> B["2. Điền hồ sơ:<br/>ngành, nghề, sở thích"]
    B --> C["3. Duyệt<br/>khóa học"]
    C --> D["4. Đánh dấu<br/>đã học"]
    D --> E["5. Xem gợi ý<br/>Top-10"]
    E --> F["6. Why this course<br/>7. Compare"]
    E -. "mở khóa được gợi ý,<br/>học thêm, gợi ý đổi theo" .-> C
  end
  style BG1 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

Hai thứ quyết định gợi ý là **hồ sơ** và **lịch sử học**. Mỗi khi một trong hai thay đổi, lần gợi ý tiếp theo dùng ngay dữ liệu mới, không cần huấn luyện lại hay khởi động lại backend.

### 0.2 Bảng tra nhanh

| Chức năng | Trang (FE) | Endpoint chính | Bảng ghi | Đăng nhập |
|---|---|---|---|---|
| Đăng ký / đăng nhập | `/register`, `/login` | `POST /api/auth/register`, `/login`, `/demo-login` | `users`, `learner_profiles`, `activity_logs` | Không |
| Hồ sơ | `/profile` | `GET`, `PUT /api/me/profile`; `GET /api/meta/taxonomy/*` | `learner_profiles`, `learner_profile_extras`, `learner_profile_chunks` | Có |
| Khóa học | `/courses`, `/courses/:id` | `GET /api/courses`, `/courses/facets`, `/courses/{id}` | `activity_logs` (`view_course`) | Trang: có. API: không bắt buộc |
| Lịch sử học | `/history`, `/courses/:id` | `GET`, `POST /api/me/courses`; `PATCH`, `DELETE /api/me/courses/{id}` | `interactions` | Có |
| Gợi ý | `/recommendations` | `GET /api/recommendations` | `recommendation_runs`, `recommendation_items`, `activity_logs` | Có |
| Compare | `/recommendations` (tab Compare) | `GET /api/recommendations/compare` | Không ghi | Có |
| Quản trị | `/admin` | `/api/admin/*` | `users`, `courses` | Admin |

### 0.3 Một request đi qua hệ thống như thế nào

Mọi chức năng đều theo cùng một khuôn:

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG2[" "]
    direction LR
    FE["FE<br/>axios gắn Bearer token"] --> R["Route FastAPI<br/>kiểm tra tham số (pydantic)"]
    R --> D["deps.py<br/>giải mã JWT, đọc users"]
    D --> S["Service<br/>nghiệp vụ"]
    S --> DB[("PostgreSQL")]
    S --> ENG["HybridEngine<br/>(chỉ luồng gợi ý)"]
    S --> R2["JSON trả về"]
    S -. "lỗi" .-> ER["errors.py<br/>{error: {code, message, details}}"]
  end
  style BG2 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

| Bước | Xử lý | Lỗi có thể trả |
|---|---|---|
| 1. FE gửi | `api/client.ts` đọc token từ `localStorage` (`courserec.token`), gắn `Authorization: Bearer <token>` | Không kết nối được → FE báo "Không kết nối được máy chủ" |
| 2. Kiểm tra tham số | Pydantic kiểm kiểu, độ dài, giá trị liệt kê | `422 validation_error`, `details.errors` liệt kê từng trường sai |
| 3. Xác thực | `current_user` (bắt buộc), `optional_user` (không bắt buộc) hoặc `admin_user` (phải là admin) | `401 not_authenticated`, `token_expired`, `invalid_token`, `inactive_user`; `403 forbidden` |
| 4. Nghiệp vụ | Service đọc / ghi DB, gọi engine | Mã lỗi riêng của từng chức năng (các mục dưới) |
| 5. Lỗi chung | `errors.py` đổi mọi lỗi sang một định dạng JSON | `503 database_unavailable`, `500 database_error`, `500 internal_error` |

Khi FE nhận `401` với mã `token_expired`, `invalid_token` hoặc `inactive_user`, nó xóa token, xóa cache dữ liệu và đưa người dùng về trạng thái chưa đăng nhập.

## 1. Đăng ký, đăng nhập, tài khoản demo

**Mục đích:** tạo tài khoản, cấp token JWT để gọi các API cần đăng nhập.

### 1.1 Đăng ký

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
sequenceDiagram
  participant FE as FE /register
  participant API as API /api/auth
  participant DB
  rect rgb(255, 255, 255)
    FE->>API: POST /register {full_name, email, password}
    Note over API: kiểm tra: email hợp lệ, mật khẩu<br/>8-128 ký tự có cả chữ và số, tên<br/>từ 2 ký tự
    API->>DB: tìm email (không phân biệt hoa thường)
    alt email đã có
      API-->>FE: 409 email_taken
    else email mới
      API->>DB: INSERT users (mật khẩu băm bcrypt, role = user)
      API->>DB: INSERT learner_profiles (hồ sơ rỗng)
      API->>DB: activity_logs register, cập nhật last_login_at, activity_logs login
      API-->>FE: 201 {access_token, expires_in, user}
      Note over FE: lưu token, chuyển tới<br/>/profile?onboarding=1
    end
  end
```

Tài khoản mới có **hồ sơ rỗng và lịch sử rỗng**. FE đưa người dùng thẳng tới trang hồ sơ ở chế độ *onboarding* để điền thông tin trước khi xem gợi ý.

### 1.2 Đăng nhập

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
sequenceDiagram
  participant FE as FE /login
  participant API as API /api/auth
  participant DB
  rect rgb(255, 255, 255)
    FE->>API: POST /login {email, password}
    API->>DB: tìm users theo email (không phân biệt hoa thường)
    alt không có email hoặc sai mật khẩu
      API-->>FE: 401 bad_credentials
    else tài khoản bị khóa (is_active = false)
      API-->>FE: 403 inactive_user
    else hợp lệ
      API->>DB: cập nhật last_login_at, activity_logs login
      API-->>FE: {access_token (JWT hạn 8 giờ), user}
      Note over FE: lưu token, xóa cache cũ
      Note over FE: chuyển tới trang trước đó, hoặc<br/>/admin (admin), hoặc<br/>/recommendations
    end
  end
```

- Sai email và sai mật khẩu trả **cùng một lỗi** `bad_credentials`, để không lộ email nào đã đăng ký.
- Token chứa `sub` (id người dùng) và `role`, hạn 8 giờ (`JWT_EXPIRE_MINUTES`).

### 1.3 Kiểm tra token ở mọi request (`api/deps.py`)

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG5[" "]
    direction TB
    A["Request có header Authorization?"] -->|"không"| N["current_user: 401 not_authenticated<br/>optional_user: coi như khách"]
    A -->|"có"| B{"Giải mã JWT"}
    B -->|"hết hạn"| E1["401 token_expired"]
    B -->|"sai chữ ký / hỏng"| E2["401 invalid_token"]
    B -->|"hợp lệ"| C{"users theo sub<br/>tồn tại và is_active?"}
    C -->|"không"| E3["401 inactive_user"]
    C -->|"có"| D{"Route cần admin?"}
    D -->|"có, role khác admin"| E4["403 forbidden"]
    D -->|"không, hoặc là admin"| OK["Chạy service"]
  end
  style BG5 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

Vì mỗi request đều đọc lại `users`, admin khóa một tài khoản thì token cũ của tài khoản đó bị từ chối ngay ở request kế tiếp.

### 1.4 Tài khoản demo, đăng xuất, phân trang theo vai trò

| Chức năng | Cách chạy |
|---|---|
| Danh sách demo | Trang đăng nhập gọi `GET /api/auth/demo-accounts`: 3 người học thật của bộ dữ liệu (Data Science, UX / Graphic Design, Public Health), kèm hồ sơ và số khóa đã học. Kịch bản: [DEMO.md](DEMO.md) |
| Đăng nhập nhanh | Nút của từng tài khoản gọi `POST /api/auth/demo-login {user_id}`. Chỉ chạy khi `ENV=development`, nếu không: `403 demo_disabled`. Tài khoản không phải người học của bộ dữ liệu: `404` |
| Đăng xuất | `POST /api/auth/logout` ghi log `logout`. JWT không bị thu hồi ở máy chủ; FE xóa token và cache |
| Đổi tên / mật khẩu | `PUT /api/auth/me`, `PUT /api/auth/me/password` (sai mật khẩu cũ: `400 bad_password`; mật khẩu mới yếu: `422 weak_password`) |
| Điều hướng theo vai trò | Chưa đăng nhập → `/login`. Tài khoản `admin` chỉ dùng `/admin`; mở trang khác bị chuyển về `/admin`. Người học mở `/admin` bị chuyển về `/recommendations` |

## 2. Cập nhật hồ sơ người học

**Mục đích:** ghi ba thông tin dùng cho gợi ý: **ngành học** (mã CIP 2020), **mục tiêu nghề** (mã O\*NET-SOC 2019), **sở thích** (danh sách chữ). Ngành và nghề bắt buộc là mã trong danh mục chuẩn; chi tiết danh mục: [TAXONOMY.md](TAXONOMY.md).

Luồng gồm hai giai đoạn: **chọn mã** khi gõ, và **lưu hồ sơ**.

### 2.1 Chọn ngành / nghề khi gõ

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
sequenceDiagram
  participant FE as FE TaxonomyPicker
  participant API
  participant TX as SV taxonomy
  participant DB
  rect rgb(255, 255, 255)
    Note over FE: người học gõ "data science", chờ<br/>300 ms không gõ thêm
    FE->>API: GET /api/meta/taxonomy/cip/search?q=data science
    API->>TX: search_fields(q)
    Note over TX: (1) khớp tất định: mã, quy ước,<br/>bảng tra, trùng tên
    Note over TX: (2) khớp chữ trên tên, tên nhóm,<br/>định nghĩa
    TX-->>FE: danh sách ứng viên {mã, tên, cách khớp, điểm}<br/>(không khớp → danh sách trống)
    Note over FE: người học chọn một ứng viên (hoặc<br/>duyệt theo nhóm)
  end
```

| Bước | Ngành (CIP) | Nghề (O\*NET) |
|---|---|---|
| 1. Khớp tất định | Gõ đúng mã (`30.7001`) → quy ước → bảng tra của bộ dữ liệu → trùng tên | Gõ đúng mã (`15-2051.00`) → bảng tra → trùng tên → chức danh thay thế (chỉ khi thuộc đúng một nghề) |
| 2. Khớp chữ | So từ với tên ngành, tên nhóm, định nghĩa | So từ với tên nghề và 58.575 chức danh thay thế |
| Không khớp | Danh sách trống, hiện *No matching field* + *browse by category*. Không gợi ý gần nghĩa (BGE-M3 đã bỏ ở bước này từ 26/12/2026) | như bên trái (*No matching occupation*) |
| Duyệt không gõ | `GET /api/meta/taxonomy/cip/families` → chọn nhóm → `GET /api/meta/taxonomy/cip?family=30` | `GET /api/meta/taxonomy/soc-majors` → chọn nhóm → `GET /api/meta/taxonomy/onet?major=15-0000` |

Mỗi ứng viên mang nhãn *cách khớp* (mã, quy ước, trùng tên, khớp chữ…) để người học biết vì sao mã đó được gợi ý.

### 2.2 Lưu hồ sơ

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
sequenceDiagram
  participant FE as FE /profile
  participant API
  participant PR as SV profile
  participant TX as SV taxonomy
  participant HY as SV hybrid
  participant DB
  rect rgb(255, 255, 255)
    FE->>API: PUT /api/me/profile {field_cip_code, career_onet_code, interests[]}
    API->>PR: update(user, data)
    PR->>TX: apply_field, apply_career
    alt mã không có hoặc không được chọn
      TX-->>FE: 422 taxonomy_unresolved (kèm ứng viên)
    else hợp lệ
      TX->>PR: đặt tên chuẩn theo mã
      PR->>DB: UPDATE learner_profiles, COMMIT
      PR->>HY: sync_profile_chunks(user)
      HY->>DB: đọc định nghĩa CIP, mô tả nghề O*NET
      Note over HY: dựng tối đa 3 chunk, so<br/>content_sha1 với bản đã lưu
      Note over HY: chỉ mã hóa BGE-M3 các chunk mới<br/>hoặc đã đổi
      HY->>DB: UPSERT learner_profile_chunks (văn bản + vector)
      PR->>DB: activity_logs profile_update
      API-->>FE: hồ sơ mới (Knowledge and Skills, độ hoàn thiện, trạng thái vector)
      Note over FE: làm mới cache gợi ý, onboarding<br/>thì chuyển tới /recommendations
    end
  end
```

**Logic gán ngành (`apply_field`, nghề tương tự):**

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG8[" "]
    direction TB
    A["Nhận field_cip_code, field_of_study"] --> B{"Cả hai trống?"}
    B -->|"có"| C["Xóa ngành khỏi hồ sơ"]
    B -->|"không"| D{"Có mã?"}
    D -->|"không, chỉ có chữ"| E{"Chữ khớp tất định<br/>đúng một mã?"}
    E -->|"không"| X1["422 taxonomy_unresolved<br/>+ 8 ứng viên"]
    E -->|"có"| F["Dùng mã vừa khớp"]
    D -->|"có"| G{"Mã có trong CIP 2020<br/>và được chọn?"}
    F --> G
    G -->|"không có"| X2["422: mã không có trong danh mục"]
    G -->|"mã giữ chỗ / đã dời / đã xóa"| X3["422: mã không được chọn"]
    G -->|"hợp lệ"| H["Lưu mã + tên chuẩn của mã<br/>+ chữ đã gõ + cách khớp"]
  end
  style BG8 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

**Ví dụ:** người học chọn *Data Science, General* (30.7001), *Data Scientists* (15-2051.00), sở thích *Data Analysis, Business Essentials, Math and Logic*.

| Lưu ở | Giá trị |
|---|---|
| `learner_profiles` | `field_cip_code` = 30.7001, `career_onet_code` = 15-2051.00, `career_soc_major` = 15-0000, `interests` = "Data Analysis; Business Essentials; Math and Logic" |
| `learner_profile_chunks` | `field` = định nghĩa CIP của 30.7001; `career` = mô tả nghề O\*NET của 15-2051.00; `interests` = "Data Analysis, Business Essentials, Math and Logic". Mỗi dòng kèm cột `embedding`: vector BGE-M3 1.024 chiều. Ví dụ đầy đủ: [DATABASE.md](DATABASE.md) §5.6 |

**Các điểm cần lưu ý:**

- FE gửi **mã**, máy chủ tự đặt tên chuẩn. Ràng buộc CHECK trong DB bảo đảm tên luôn khớp mã.
- Chunk hồ sơ dùng **văn bản mô tả**, không dùng tên: tên ngắn như "Data Scientists" mang ít thông tin cho mô hình.
- Đổi một trường thì chỉ vector của trường đó được mã hóa lại; hai vector kia giữ nguyên (so `content_sha1`).
- Nếu bộ mã hóa BGE-M3 chưa sẵn sàng (backend vừa khởi động), hồ sơ và chunk vẫn được lưu; vector được mã hóa ở lần gợi ý kế tiếp.
- **Knowledge & Skills** không nhập tay. Đây là hợp các kỹ năng đạt được (`courses.skills_text`) của mọi khóa `completed`, tính mỗi khi đọc hồ sơ.
- **Độ hoàn thiện** = số mục đã có trên 4 mục (ngành, sở thích, nghề, có ít nhất một khóa đã học), quy ra phần trăm.
- **Tác động lên gợi ý:** lần gọi `/api/recommendations` kế tiếp đọc vector hồ sơ mới, nên 18 ô hồ sơ của BM25 và BGE-M3 đổi theo (mục 5.2).

## 3. Duyệt và tìm khóa học

**Mục đích:** xem danh mục 278 khóa (nhánh `main`: 4.114), lọc, tìm và mở chi tiết khóa.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
sequenceDiagram
  participant FE as FE /courses
  participant API
  participant CS as SV course
  participant DB
  rect rgb(255, 255, 255)
    FE->>API: GET /api/courses/facets
    API->>DB: đếm lĩnh vực, cấp độ, chuỗi, 60 kỹ năng phổ biến
    API-->>FE: giá trị cho bộ lọc
    FE->>API: GET /api/courses?q=excel&level=ADVANCED&sort=popular&page=1
    API->>CS: list_courses
    CS->>DB: WHERE is_active AND (tên, mô tả, kỹ năng, đối tác ILIKE %excel%) AND level
    CS->>DB: đếm tổng, lấy 12 khóa của trang 1
    CS->>DB: trạng thái cá nhân: khóa đã học, khóa đã lưu
    API-->>FE: {items, total, page, pages}
    FE->>API: GET /api/courses/48
    API->>CS: detail
    CS->>DB: khóa, các khóa cùng chuỗi, khóa liền trước, đánh giá của người dùng
    CS->>DB: activity_logs view_course
    API-->>FE: chi tiết khóa
  end
```

**Tham số của danh sách (`GET /api/courses`):**

| Tham số | Ý nghĩa |
|---|---|
| `q` | Tìm chuỗi con, không phân biệt hoa thường, trên tên, mô tả, kỹ năng, đối tác (tối đa 200 ký tự) |
| `domain`, `subdomain` | Lĩnh vực / lĩnh vực con (`course_tags`, loại `domain` / `subdomain`) |
| `skill` | Kỹ năng đạt được / đầu vào (`course_tags`, loại `gained` / `required`) |
| `level` | `BEGINNER`, `INTERMEDIATE`, `ADVANCED`, `MIXED` |
| `series` | Tên chuỗi khóa học |
| `sort` | `popular` (số người học trong dữ liệu, mặc định), `rating`, `enrollment`, `duration_asc`, `title`. Bằng nhau thì theo `id` |
| `page`, `page_size` | Mặc định 12 khóa / trang, tối đa 60 |

**Trang chi tiết (`GET /api/courses/{id}`)** trả thêm: nội dung tách thành từng module, mục tiêu học, kỹ năng đạt được, kỹ năng yêu cầu, các khóa cùng chuỗi theo thứ tự, khóa liền trước (khi khóa nằm giữa chuỗi), trạng thái, đánh giá sao nguồn bản ghi lịch sử (`history_source`: `dataset`, `web` hoặc rỗng) của người dùng, và số người học khóa này hiện có trong dữ liệu (`learners_count`, đếm trực tiếp lượt *Completed* trong `interactions`, gồm cả lượt trên web; khác `learners_in_data` là số của file CSV gốc lúc nạp).

**Lưu ý:**

- Khóa bị admin ẩn (`is_active = false`) không có trong danh sách. Mở chi tiết khóa ẩn trả `404`, trừ admin.
- Trạng thái trên thẻ chỉ tính khóa `completed`. Khóa `not_learned` hiện như chưa học.
- API danh sách và chi tiết không bắt buộc đăng nhập (`optional_user`). Trên FE, `/courses` và `/courses/:id` hiện nằm trong vùng cần đăng nhập; khách mở sẽ bị chuyển tới `/login`.

## 4. Lịch sử học

**Mục đích:** ghi khóa nào người học đã học. Đây là đầu vào chính của gợi ý (Markov và 36 ô lịch sử) và của Knowledge & Skills.

### 4.1 Trạng thái của một bản ghi

Mỗi cặp (người học, khóa) có tối đa **một** dòng trong `interactions`.

| Trạng thái | Ý nghĩa | Dùng cho gợi ý và Knowledge & Skills? |
|---|---|---|
| `completed` | Đã học | Có |
| `not_learned` | Chưa học. Bản ghi được giữ để truy vết và có thể đổi lại | Không, khóa được coi như chưa học |

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG10[" "]
    direction LR
    none(["Chưa có bản ghi"])
    done(["completed<br/>(đã học)"])
    notl(["not_learned<br/>(chưa học)"])
    none -->|"Completed<br/>POST, tạo dòng source web"| done
    done -->|"Mark as Not Learned<br/>PATCH"| notl
    notl -->|"Mark completed (PATCH)<br/>hoặc Completed (POST)"| done
    done -.->|"Remove, DELETE<br/>chỉ dòng source web"| none
    notl -.->|"Remove, DELETE<br/>chỉ dòng source web"| none
  end
  style BG10 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

### 4.2 Các thao tác

| Thao tác | Ở đâu | Endpoint | Backend làm gì | Log |
|---|---|---|---|---|
| **Completed** | Nút trên trang chi tiết khóa (khi khóa chưa học) | `POST /api/me/courses {course_id}` | Chưa có dòng → INSERT `status = completed`, `source = web`, ngày = hôm nay. Đã có dòng (`not_learned`) → chỉ đổi `status`, **giữ ngày gốc** | `complete` |
| **Chấm sao** | Trang chi tiết khóa (khi đã học) | `PATCH /api/me/courses/{id} {rating}` | Cập nhật `rating` 1–5 | Theo trạng thái hiện tại |
| **Mark as Not Learned** | Menu trên `/history` và trên trang chi tiết khóa | `PATCH /api/me/courses/{id} {status: not_learned}` | Đổi `status`, giữ nguyên dòng. Lượt học bị loại khỏi lịch sử, kỹ năng, **bộ đếm Markov và độ phổ biến** (dựng lại ở lần gợi ý kế tiếp): kết quả như xóa dòng | `mark_not_learned` |
| **Mark completed** | Menu trên `/history` (dòng `not_learned`) | `PATCH /api/me/courses/{id} {status: completed}` | Đổi `status` | `complete` |
| **Remove** | Menu trên `/history` và trên trang chi tiết khóa, **chỉ hiện với dòng `source = web`** (trang chi tiết biết nguồn qua trường `history_source`) | `DELETE /api/me/courses/{id}` | `source = web` → xóa dòng. `source = dataset` → `409 dataset_history` | `unenroll` |

**Lỗi:** khóa không tồn tại hoặc bị ẩn → `404`; ngày học ở tương lai → `422`; xóa lịch sử gốc của bộ dữ liệu → `409 dataset_history` (dùng *Not Learned* thay cho xóa).

### 4.3 Sau mỗi thao tác

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG11[" "]
    direction LR
    A["Thao tác ghi interactions"] --> B["FE làm mới cache:<br/>courses, course, myCourses,<br/>profile, recs, recs-compare"]
    A --> C["Dấu thời gian interactions đổi:<br/>số dòng, max(updated_at), max(id)"]
    C --> D["Lần gợi ý kế tiếp:<br/>đếm lại Markov và độ phổ biến (mục 10)"]
    B --> E["Trang gợi ý tự gọi lại API<br/>và hiện kết quả mới"]
    D --> E
  end
  style BG11 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

**Ví dụ:** người học đánh dấu *Completed* khóa "Excel Skills for Business: Intermediate II".

1. `interactions` có thêm một dòng `completed`, `source = web`.
2. Knowledge & Skills có thêm các kỹ năng của khóa này.
3. Ở lần gợi ý kế tiếp, khóa này thành khóa gần nhất trong lịch sử (trọng số 1). Ma trận Markov được đếm lại nên "Excel Skills for Business: Advanced", khóa mà 45,5% người học chọn ngay sau Intermediate II, được đẩy lên.
4. Các khóa trong chuỗi Excel cần Intermediate II làm khóa liền trước không còn bị luật chuỗi chặn.

### 4.4 Trang `/history`

- Gọi `GET /api/me/courses`: mọi bản ghi của người học, mới nhất trước (theo ngày, rồi `id`).
- Bảng gồm tên khóa, đánh giá, ngày học và menu thao tác. Dòng `not_learned` hiện mờ.
- Nguồn của bản ghi (`dataset` / `web`) không hiển thị; FE chỉ dùng nó để ẩn mục *Remove* với lịch sử gốc.

### 4.5 Khóa đã lưu

API `PUT` / `DELETE /api/me/saved/{id}` và `GET /api/me/saved` ghi bảng `saved_courses` (log `save` / `unsave`). Khóa đã lưu **không ảnh hưởng** điểm gợi ý. Giao diện hiện chưa có nút lưu.

## 5. Gợi ý khóa học

Đây là luồng chính của hệ thống. Công thức và lý do chọn tham số: [HYBRID_RECOMMENDER.md](HYBRID_RECOMMENDER.md).

### 5.1 Trình tự một request

Trang `/recommendations` luôn xin Top-10 ở chế độ đang chọn (mặc định `hybrid`). Đổi tab chế độ hoặc bấm *Refresh* sẽ gọi lại API.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
sequenceDiagram
  participant FE as FE /recommendations
  participant API as API /api/recommendations
  participant RS as SV recommendation
  participant HY as SV hybrid
  participant ENG
  participant DB
  rect rgb(255, 255, 255)
    FE->>API: GET ?k=10 và mode=hybrid
    API->>RS: recommend(user, k, mode)
    RS->>HY: hybrid_runtime.engine(db)
    HY->>DB: phiên bản is_active, dấu thời gian interactions
    HY-->>RS: engine trong bộ nhớ, nạp lại hoặc đếm lại Markov nếu cần
    RS->>HY: build_context(user)
    HY->>DB: hồ sơ, chunk và vector hồ sơ, lịch sử completed, Knowledge and Skills
    RS->>DB: các khóa đang bị ẩn
    RS->>ENG: recommend(ctx, k, mode, hidden)
    Note over ENG: tính điểm, xếp thứ tự, lọc, giải<br/>thích
    ENG-->>RS: items, rerank, formula, timings
    RS->>DB: thông tin thẻ của các khóa cần hiển thị
    RS->>DB: INSERT recommendation_runs và recommendation_items
    RS->>DB: activity_logs recommend
    RS-->>FE: Top-k, why, components, formula, run_id
  end
```

**Bốn chế độ (`mode`):**

| Chế độ | Điểm dùng để xếp |
|---|---|
| `hybrid` (mặc định) | Công thức λ ghép cả ba thành phần |
| `markov` | Chỉ z của Markov: người khác học gì tiếp sau các khóa bạn đã học |
| `lexical` | Chỉ z của BM25: trùng từ giữa hồ sơ / khóa đã học và khóa ứng viên |
| `semantic` | Chỉ z của BGE-M3: gần nghĩa giữa hồ sơ / khóa đã học và khóa ứng viên |

### 5.2 Bên trong engine

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG13[" "]
    direction TB
    H["Lịch sử completed<br/>sắp theo ngày, id"] --> W["Trọng số gần đây<br/>w = 1, 0,5, 0,25 ..."]
    P["Hồ sơ: 3 chunk<br/>+ vector BGE-M3"] --> C2
    W --> MK["Markov<br/>Σ w_j · P[j, i]"]
    W --> C1["36 ô lịch sử<br/>6 chunk khóa đã học × 6 chunk khóa i"]
    C2["18 ô hồ sơ<br/>3 chunk hồ sơ × 6 chunk khóa i"]
    C1 --> XL["XGBoost BM25<br/>54 ô → 1 điểm"]
    C2 --> XL
    C1 --> XS["XGBoost BGE-M3<br/>54 ô → 1 điểm"]
    C2 --> XS
    MK --> Z["Chuẩn hóa z theo người<br/>trên các khóa chưa học"]
    XL --> Z
    XS --> Z
    Z --> F["Điểm theo chế độ<br/>hybrid: công thức λ"]
    F --> O["Xếp điểm giảm dần<br/>bằng điểm: nhiều lượt học trước<br/>bỏ khóa đã học"]
    O --> G["Lọc từ trên xuống<br/>đến khi đủ k khóa"]
    G --> E["Giải thích từng khóa"]
  end
  style BG13 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

| Bước | Việc làm | Hàm |
|---|---|---|
| 1. Lịch sử | Lấy khóa `completed`, sắp theo (ngày, `id`). Khóa gần nhất có w = 1, khóa trước đó 0,5, rồi 0,25… (w = 0,5^k) | `_history` |
| 2. Markov | Markov(u, i) = Σⱼ wⱼ · P[j, i], P là xác suất học tiếp i ngay sau j, đếm từ `interactions`. Đồng thời tính n_u = Σⱼ wⱼ · (tổng lượt học tiếp từ j) | `markov.py` |
| 3. 54 ô × 2 họ | 36 ô lịch sử: so từng chunk của khóa đã học với từng chunk của khóa ứng viên, gộp theo w (tổng hoặc max). 18 ô hồ sơ: so từng chunk hồ sơ với từng chunk khóa. Ô BM25 = tích vector nhị phân với trọng số BM25; ô BGE-M3 = cosine. Mỗi ô được chuẩn hóa z | `_cells` |
| 4. XGBoost | Mỗi họ (BM25, BGE-M3) có một mô hình XGBoost biến 54 ô thành một điểm | `content.py` |
| 5. Chuẩn hóa z | Mỗi thành phần được chuẩn hóa trung bình 0, độ lệch 1 trên các khóa **chưa học** của người này (không kẹp). Khóa đã học nhận −10 | `ztk` |
| 6. Điểm theo chế độ | `hybrid`: λ·z_Markov + (1 − λ)·[0,5·z_BGE-M3 + 0,5·z_BM25]. Ba chế độ còn lại: z của một thành phần | `mode_score` |
| 7. Xếp thứ tự | Điểm giảm dần; bằng điểm thì khóa nhiều lượt học hơn đứng trước. Bỏ khóa đã học | `recommend` |
| 8. Lọc | Duyệt từ trên xuống, loại khóa không đủ điều kiện (5.4), lấy k khóa đầu tiên còn lại | `gate` |
| 9. Giải thích | Với mỗi khóa được chọn: đóng góp từng thành phần, bằng chứng (Markov, SHAP của ô, thuật ngữ chung, cosine), các câu *Why this course* | `_explain`, `_why` |

Cách lưu vector và ví dụ tính một ô: [DATABASE.md](DATABASE.md) §5.

### 5.3 Trọng số theo người học (λ)

λ_u = λmax · n_u / (n_u + μ), với λmax = 0,55, μ = 100 (nhánh `catalog-278`: trần do nhóm chọn, μ và β chọn trên val theo giao thức ô 25 của notebook; nhánh `main`: λmax = 0,4, μ = 50). n_u lớn nghĩa là các khóa người này đã học có nhiều người khác học tiếp, nên tín hiệu Markov đáng tin hơn.

| Người học | n_u | λ_u | Điểm dựa vào |
|---|---:|---:|---|
| Chưa học khóa nào | 0 | 0 | Chỉ hồ sơ và nội dung |
| Lịch sử gồm các khóa ít người học tiếp | nhỏ | gần 0 | Chủ yếu nội dung |
| Lịch sử có nhiều lượt chuyển (tập test: λ trung vị 0,46, p90 0,51) | lớn | tiến tới 0,55 | Markov chiếm tối đa 55%; BGE-M3 và BM25 mỗi bên (1 − λ)/2, ít nhất 0,225 |

### 5.4 Luật lọc

Luật **chỉ loại**, không đổi thứ tự: khóa #1 luôn là khóa điểm cao nhất trong các khóa đủ điều kiện. Chi tiết và số liệu: [RECOMMENDATION_RULES.md](RECOMMENDATION_RULES.md).

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG14[" "]
    direction TB
    A["Lấy khóa kế tiếp<br/>theo điểm giảm dần"] --> B{"Đang bị ẩn?"}
    B -->|"có: hidden"| X["Loại khóa này,<br/>ghi lý do"]
    B -->|"không"| C{"Nằm giữa chuỗi và<br/>chưa học khóa liền trước?"}
    C -->|"có: chain"| X
    C -->|"không"| D{"Thiếu kỹ năng<br/>yêu cầu?"}
    D -->|"có: skills"| X
    D -->|"không"| E{"Trùng tên với khóa<br/>đã nhận?"}
    E -->|"có: duplicate"| X
    E -->|"không"| K["Nhận vào danh sách"]
    K --> F{"Đủ k khóa?"}
    F -->|"đủ"| S["Trả danh sách"]
    F -->|"chưa"| A
    X --> A
  end
  style BG14 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

"Kỹ năng đã có" = Knowledge & Skills + kỹ năng đạt được của các khóa đã học. Khóa phải có **đủ 100%** kỹ năng yêu cầu (`PREREQ_MIN_COVERAGE = 1.0`).

### 5.5 Ví dụ: người học 1068

Lịch sử `completed` (bản 278 khóa): Data Science Math Skills → Excel Intermediate I → Excel Intermediate II. Hồ sơ: Data Science (30.7001), Data Scientists (15-2051.00).

| Bước | Kết quả |
|---|---|
| Trọng số lịch sử | Intermediate II 1, Intermediate I 0,5, Data Science Math Skills 0,25 |
| n_u, λ | n_u = 1 · 664 + 0,5 · 859 + 0,25 · 209 = 1.145,75 → λ = 0,55 · 1.145,75 / (1.145,75 + 100) = 0,5058; BGE-M3 và BM25 mỗi bên (1 − 0,5058)/2 = 0,2471 |
| Markov khóa 48 (Excel Advanced) | 1 · 338/664 + 0,5 · 91/859 = 0,5620, cao nhất trong mọi khóa (z gốc 16,18) |
| z chuẩn hóa | D = max\|z\| của người này = 16,18 → mọi z nhân 0,998 / 16,18 = 0,0617. Khóa 48: Markov 16,18 → 0,998; BGE-M3 4,29 → 0,265; BM25 5,29 → 0,326 |
| Điểm hybrid khóa 48 | 0,5058 · 0,998 + 0,2471 · 0,265 + 0,2471 · 0,326 = 0,505 + 0,065 + 0,081 = 0,6507 → **#1** (#2 *Excel Skills for Business: Essentials* 0,1809, #3 *Excel Fundamentals for Data Analysis* 0,1149) |
| Một khóa bị loại | "Introduction to Data Analytics" đứng thứ 4 theo điểm (0,0864) nhưng bị loại: thiếu 2/3 kỹ năng đầu vào (*Web Development*, *Computer Literacy*). Khóa đứng thứ 5 (*SQL for Data Science*) lên #4 |

Phản hồi API đầy đủ của ví dụ này: [API.md](API.md).

### 5.6 Các trường hợp đặc biệt

| Trường hợp | Cách xử lý |
|---|---|
| Không lịch sử, không hồ sơ | Không có tín hiệu cá nhân: mọi điểm = 0, xếp theo số lượt học giảm dần (`popularity_only = true`). Luật lọc vẫn áp dụng |
| Có hồ sơ, chưa có lịch sử | λ = 0, Markov = 0; điểm chỉ từ 18 ô hồ sơ. Vì chưa có kỹ năng nào, chỉ khóa không yêu cầu kỹ năng đầu vào và không nằm giữa chuỗi mới qua được luật lọc |
| Khóa chưa ai học tiếp | Markov = 0 cho khóa đó; vẫn có điểm nội dung |
| Khóa thiếu một chunk (ví dụ không có `learn`) | Ô tương ứng nhận giá trị trung bình (`pair_fill`), khóa không bị phạt vì thiếu dữ liệu |
| Engine không nạp được (thiếu phiên bản, vector cũ, artifact sai sha256) | `503 engine_unavailable` kèm lý do. Request đến khi engine **đang** nạp thì chờ nạp xong rồi chạy tiếp |
| `mode` sai | `422 validation_error` (chỉ nhận `hybrid`, `markov`, `lexical`, `semantic`). Tham số cũ `preset=lai_tat_ca` được hiểu là `hybrid`; `preset` khác: `400 bad_mode` |
| `k` ngoài 1–50 | `422 validation_error` |

### 5.7 Dữ liệu được lưu sau mỗi lần gợi ý

| Bảng | Nội dung |
|---|---|
| `recommendation_runs` | Chế độ, trọng số, số khóa lịch sử, số ứng viên, có vector hồ sơ không, độ trễ (ms), phiên bản mô hình |
| `recommendation_items` | Từng khóa: hạng, điểm, đóng góp từng thành phần (JSONB) |
| `activity_logs` | Sự kiện `recommend`, chi tiết: chế độ, k, 5 khóa đầu |

Tab Compare (mục 7) **không** ghi các bảng này.

## 6. Giải thích *Why this course*

Mỗi thẻ gợi ý có panel giải thích. Mọi câu được dựng từ con số mà engine vừa dùng để xếp hạng, **không gọi mô hình ngôn ngữ**. Vì vậy giải thích luôn khớp với thứ hạng.

| Câu | Nguồn số liệu |
|---|---|
| Xếp hạng | Điểm của chế độ, vị trí so với khóa liền trên / liền dưới, số khóa bị luật lọc giữ lại phía trên |
| Ngành học / Mục tiêu nghề / Sở thích | Cosine giữa chunk hồ sơ và chunk gần nhất của khóa, hạng của khóa trong các khóa chưa học, từ khóa chung BM25 |
| Khóa đã học | Khóa trong lịch sử gần nghĩa nhất; số lượt học tiếp thật trên hệ thống (Markov) |
| Kỹ năng tiên quyết | Kỹ năng yêu cầu mà người học đã có từ khóa đã học |
| Chuỗi khóa học | Vị trí trong chuỗi và khóa liền trước đã học |
| Phổ biến | Số lượt học (chỉ với tài khoản chưa có lịch sử lẫn hồ sơ) |

**Ví dụ** (người học 1068, khóa 48 "Excel Skills for Business: Advanced"), các câu thật của API:

| Câu | Nội dung |
|---|---|
| Xếp hạng | Điểm Hybrid = 0.6507; cao nhất trong các khóa bạn đủ điều kiện học → xếp #1. |
| Mục tiêu nghề | Mục tiêu nghề "Data Scientists" (mô tả nghề O\*NET): khá sát – …; từ khóa chung: analytics, visualization software, processing, data |
| Khóa đã học (nội dung) | Bạn đã học "Excel Skills for Business: Intermediate II": nội dung gần với khóa này (cosine 0.89); cùng kỹ năng: Microsoft Excel, Spreadsheet Software, Excel Formulas, Excel Macros |
| Khóa đã học (Markov) | Sau "Excel Skills for Business: Intermediate II", 338/664 lượt học tiếp (51%) trên hệ thống đã chọn khóa này |
| Chuỗi khóa học | Khóa thứ 4/4 của chuỗi "Excel Skills for Business". Khóa trước (thứ 3) là "Excel Skills for Business: Intermediate II" – bạn đã học, nên đủ điều kiện học khóa này |

Đặc tả đầy đủ từng câu: [WHY_THIS_COURSE.md](WHY_THIS_COURSE.md).

## 7. Tab Compare

**Mục đích:** đặt 4 chế độ cạnh nhau cho cùng một người học để thấy mỗi thành phần đóng góp gì.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG15[" "]
    direction TB
    A["GET /api/recommendations/compare?k=10"] --> B["build_context: hồ sơ + lịch sử"]
    B --> C["eng.compute: tính Markov, 54 ô,<br/>XGBoost, z MỘT lần"]
    C --> D1["hybrid"]
    C --> D2["markov"]
    C --> D3["lexical"]
    C --> D4["semantic"]
    D1 --> E["4 danh sách Top-k<br/>+ số khóa trùng với hybrid"]
    D2 --> E
    D3 --> E
    D4 --> E
    D1 --> T["Bảng λ formula · z-score blend"]
  end
  style BG15 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

1. Điểm thành phần được tính **một lần** (`eng.compute`), rồi cả 4 chế độ dùng chung kết quả đó, nên khác biệt giữa các cột chỉ do cách ghép điểm.
2. Trả 4 danh sách cạnh nhau và số khóa của mỗi danh sách trùng với `hybrid`.
3. Trả bảng *λ formula · z-score blend*: mọi khóa chưa học theo thứ tự điểm Hybrid, đến khóa cuối của Top-K. Mỗi dòng có z của Markov / BGE-M3 / BM25, điểm, hạng cuối hoặc lý do bị loại. Đây cùng là phép tính của danh sách Hybrid và panel Why.
4. `k` tối đa 20. Không ghi `recommendation_runs` hay `activity_logs`.

## 8. Quản trị

Chỉ tài khoản `role = admin` vào được `/admin` (FE) và `/api/admin/*` (backend; người khác nhận `403 forbidden`). Trang có 4 tab: *Users*, *Courses*, *Activity*, *Performance*.

| Chức năng | Endpoint | Tác động |
|---|---|---|
| Danh sách người dùng | `GET /api/admin/users?q=&kind=web\|dataset` | Tìm theo email / tên, lọc người dùng web hoặc của bộ dữ liệu, kèm số lượt học, phân trang |
| Thêm người dùng | `POST /api/admin/users` | Drawer *Add user*: họ tên, email, mật khẩu (có nút tạo ngẫu nhiên), vai trò User / Admin. Tạo `users` + `learner_profiles` trống; người dùng tự điền hồ sơ khi đăng nhập |
| Đổi quyền / khóa tài khoản | `PATCH /api/admin/users/{id}` `{role?, is_active?}` | Tài khoản bị khóa không đăng nhập được, token cũ bị từ chối ở request kế tiếp. Admin không tự hạ quyền hay tự khóa mình được (`400 self_demote`) |
| Danh sách khóa học | `GET /api/admin/courses?q=` | Kèm số lượt học, số lần được gợi ý, `vector_index` |
| Ẩn / hiện khóa học | `PATCH /api/admin/courses/{id}` `{is_active}` | Xem bên dưới |
| Thêm khóa học | `POST /api/admin/courses` | Drawer *Add course*, xem mục *Thêm một khóa học* bên dưới |
| Nhật ký gợi ý | `GET /api/admin/activity?kind=recommendations` | Các lần gợi ý: người dùng, chế độ, số khóa lịch sử, số ứng viên, thời gian xếp hạng (cột *ms*, không gồm tạo câu Why) |
| Hiệu suất | `GET /api/admin/performance`, `POST /api/admin/performance/benchmark` | Xem bên dưới |

**Thêm một khóa học:** form gồm 5 nhóm (Basics, Content, Skills, Classification, Visibility). Ô *Recommender input* cho biết 6 chunk mô hình dùng (title, skills, learn, prereq, description, syllabus) đã điền chưa. Khi lưu, backend:

1. Kiểm tra trùng tên (`409 course_exists`) và trùng thứ tự trong chuỗi (`409 series_order_taken`).
2. Tạo 6 chunk như lúc build mô hình. BM25 dùng **thống kê cố định của catalog** trong phiên bản mô hình đang chạy: cùng từ vựng (`rec_model_versions.vocab`), IDF khôi phục từ ma trận trọng số đã lưu, `avgdl` theo từng chunk (trung bình `course_chunks.bm25_doc_len`), cùng `k1`, `b`. Đánh chỉ mục lại các khóa có sẵn bằng cách này cho ra đúng trọng số đã lưu (sai lệch tối đa 0).
3. Mã hóa các chunk bằng BGE-M3 (cùng mô hình embedding của phiên bản).
4. Khóa bảng `courses`, gán `vector_index = max + 1`, ghi `courses`, `course_tags`, `course_chunks` (văn bản + `embedding` + `bm25`) trong một transaction.
5. Engine tự nạp lại ở request kế tiếp (nhận ra số khóa thay đổi). Khóa mới có ngay điểm Semantic và Lexical. Điểm Markov bằng 0 cho tới khi có người học hoàn thành khóa này. Mô hình không cần huấn luyện lại.

Lưu ý: thêm khóa làm catalog không còn đúng 278 khóa của notebook. Chưa có chức năng sửa hay xóa khóa học; muốn bỏ một khóa thì ẩn nó.

**Tab Performance** (tự làm mới mỗi 5 s, có nút tạm dừng). Mọi con số là số đo thật của tiến trình backend đang chạy:

| Khối | Nội dung | Nguồn |
|---|---|---|
| 3 chỉ số | p50 / p95 thời gian xếp hạng, đọc dữ liệu; số lần gợi ý 1 giờ / 24 giờ | `recommendation_runs.timings` của 120 lần gần nhất |
| Recent recommendation runs | Cột chồng cho từng lần gợi ý: Database, BM25 (54 ô + XGBoost), BGE-M3 (54 ô + XGBoost), Markov (gồm chuẩn hóa z, công thức λ, lọc). Không gồm phần tạo câu Why. Rê chuột xem chi tiết | như trên |
| Ranking time by courses learned | p50 / p95 thời gian xếp hạng theo nhóm số khóa đã học (0, 1–3, 4–9, 10–29, 30+) | như trên |
| System | Trạng thái engine, số khóa / chunk, thời gian nạp engine và BGE-M3, thời gian chạy, PostgreSQL / pgvector, ping DB, dung lượng DB, số người dùng, số luồng CPU / BLAS | trạng thái tiến trình, truy vấn DB (đệm 30 s) |
| API endpoints | Số request, p50, p95, max, số lỗi 5xx, lần gần nhất của từng endpoint; số request mỗi phút trong 15 phút | middleware, 3.000 request gần nhất trong RAM (mất khi khởi động lại) |
| Engine benchmark | Bấm *Run benchmark*: đo ngay engine với 6 kiểu người học, lặp 3 / 5 / 10 lần, trung vị từng bước | `perf_service.benchmark`, không ghi DB |

Thời gian xếp hạng (`rank_ms`) = thời gian engine trừ phần tạo câu Why. Mỗi lần gợi ý ghi thời gian từng bước vào cột `recommendation_runs.timings` (JSONB, thêm ngày 25/12/2026 bằng `scripts/migrate_run_timings.py`); các lượt cũ có `timings = NULL` nên cột *ms* ở tab Activity hiện —.

**Ẩn một khóa học:**

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart LR
  subgraph BG16[" "]
    direction LR
    A["Admin bấm ẩn khóa"] --> B["UPDATE courses<br/>is_active = false"]
    B --> C["Danh sách, chi tiết:<br/>khóa không còn hiện"]
    B --> D["Gợi ý: engine đọc hidden_indexes<br/>mỗi request, khóa bị loại (hidden)"]
    B --> E["Lịch sử học của mọi người<br/>giữ nguyên"]
  end
  style BG16 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

Ẩn khóa không cần nạp lại mô hình, có hiệu lực ngay ở request kế tiếp.

## 9. Nhật ký hoạt động

Mọi sự kiện nghiệp vụ được ghi vào `activity_logs` qua `common.log_event`:

| Sự kiện | Khi nào | Chi tiết kèm theo |
|---|---|---|
| `register` | Đăng ký | |
| `login`, `logout` | Đăng nhập (cả sau đăng ký và demo), đăng xuất | |
| `profile_update` | Lưu hồ sơ | Câu tóm tắt hồ sơ |
| `view_course` | Mở trang chi tiết khóa (khi đã đăng nhập) | `course_id` |
| `complete`, `mark_not_learned`, `unenroll` | Đổi lịch sử học | `course_id` |
| `save`, `unsave` | Lưu / bỏ lưu khóa | `course_id` |
| `recommend` | Mỗi lần gợi ý (không gồm Compare) | Chế độ, k, 5 khóa đầu |

Mỗi lần gợi ý còn được lưu chi tiết trong `recommendation_runs` và `recommendation_items` (mục 5.7). Xem lại qua API: `GET /api/me/activity` (nhật ký của mình, phân trang, lọc theo sự kiện), `GET /api/recommendations/runs` (10 lần gợi ý gần nhất), và tab *Activity* của admin.

## 10. Khởi động backend và cập nhật mô hình

### 10.1 Khởi động

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG17[" "]
    direction TB
    S["uvicorn app.main:app"] --> L["lifespan: mở luồng nền warmup<br/>server nhận request ngay"]
    L --> W1["hybrid_runtime.engine(db)"]
    W1 --> W2["load_bundle: phiên bản is_active<br/>chunk, vector BGE-M3, sparsevec BM25, 54 ô<br/>xgb_*.json (kiểm sha256)"]
    W2 --> W3["catalog 278 khóa, độ phổ biến,<br/>ma trận Markov đếm từ interactions"]
    L --> W4["PRELOAD_MODEL=true:<br/>nạp BGE-M3 cho tra danh mục và hồ sơ"]
  end
  style BG17 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

| Bước | Nội dung | Nếu lỗi |
|---|---|---|
| 1. Nạp phiên bản | Đọc dòng `rec_model_versions` đang `is_active` | Không có phiên bản: engine báo lỗi, request gợi ý nhận `503 engine_unavailable` |
| 2. Nạp vector | Vector BGE-M3 và BM25 của mọi chunk khóa vào RAM; `content_sha1` của vector phải khớp văn bản | Vector cũ: từ chối nạp, báo chạy lại `build_hybrid` |
| 3. Nạp XGBoost | `xgb_lexical.json`, `xgb_semantic.json`; kiểm sha256 với giá trị trong DB | Sai sha256: từ chối nạp |
| 4. Dữ liệu trực tuyến | Đếm độ phổ biến và ma trận Markov từ `interactions` | |
| 5. Bộ mã hóa | `PRELOAD_MODEL=true` thì nạp sẵn BGE-M3 | Lỗi được ghi log, `/api/health` báo; tính năng cần mã hóa trả `503 model_unavailable` |

### 10.2 Mỗi request gợi ý kiểm tra gì

```mermaid
%%{init: {"theme": "base", "themeVariables": {"background": "#FFFFFF", "primaryColor": "#DBEAFE", "primaryTextColor": "#0F172A", "primaryBorderColor": "#2563EB", "secondaryColor": "#E0E7FF", "tertiaryColor": "#F1F5F9", "lineColor": "#475569", "textColor": "#0F172A", "edgeLabelBackground": "#FFFFFF", "clusterBkg": "#FFFFFF", "clusterBorder": "#CBD5E1", "titleColor": "#0F172A", "actorBkg": "#DBEAFE", "actorBorder": "#2563EB", "actorTextColor": "#0F172A", "actorLineColor": "#94A3B8", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#0F172A", "labelBoxBkgColor": "#E0E7FF", "labelBoxBorderColor": "#6366F1", "labelTextColor": "#0F172A", "loopTextColor": "#0F172A", "activationBkgColor": "#E0E7FF", "fontSize": "14px"}}}%%
flowchart TD
  subgraph BG18[" "]
    direction TB
    R["Request gợi ý / Compare"] --> K["Khóa threading.Lock"]
    K --> C{"So với lúc nạp"}
    C -->|"phiên bản is_active khác"| N["Nạp lại toàn bộ engine (10.1)"]
    C -->|"dấu thời gian interactions khác"| O["set_online: đếm lại Markov<br/>và độ phổ biến"]
    C -->|"không đổi"| U["Dùng engine trong bộ nhớ"]
    N --> G["Tính gợi ý"]
    O --> G
    U --> G
  end
  style BG18 fill:#FFFFFF,stroke:#CBD5E1,stroke-width:1px,color:#0F172A
```

- **Dấu thời gian `interactions`** = (số dòng `completed`, `updated_at` lớn nhất, `id` lớn nhất). Thêm, sửa trạng thái hay xóa một lượt học đều làm dấu này đổi.
- Request đến trước khi nạp xong sẽ chờ khóa rồi dùng engine vừa nạp.
- Xuất bản phiên bản mô hình mới (`extend_hybrid_catalog`) không cần khởi động lại backend: request kế tiếp thấy `is_active` đổi và tự nạp lại.
- `GET /api/health` cho biết trạng thái DB, engine (đã nạp / lỗi, phiên bản) và hai bộ mã hóa.
