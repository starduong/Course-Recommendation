"""Cấu hình phương pháp **Lai CombSUM · CF + từ vựng + ngữ nghĩa** (DaiDien_MoHinh.ipynb, tập `coursera`).

Mọi hằng số chép từ ô 2 của notebook. Các giá trị CHỌN TRÊN VAL (k1/b của BM25 chunk, cách gộp tổng/max từng cặp,
hệ số hồi quy logistic, cấu hình BPR/NCF) KHÔNG đặt tay ở đây – scripts/build_hybrid.py học lại trên tập val của dữ
liệu ứng dụng (data_Final) theo đúng quy trình notebook và ghi vào database / artifacts.

Thành phần lai trên tập coursera (output ô 16): từ vựng = "BM25 · 36 ô + hồ sơ", ngữ nghĩa = "e5-base-v2 · 36 ô + hồ sơ".
KHÁC notebook (theo yêu cầu 07/12/2026): BỎ Markov bậc 1 (Chuyển tiếp) khỏi CF → CF = ItemKNN + BPR-MF + NCF;
lai = 5 thành phần. Số liệu notebook có Markov chỉ còn làm tham chiếu cho các thành phần không đổi.
"""
from __future__ import annotations

SEED = 0
VAL_USERS = 5000          # mọi người nhóm nhỏ + 5.000 người nhóm chính chọn theo mã băm userId
LR_NEG = 30               # số khóa âm / người val khi học hồi quy logistic
LR_C = 1.0
LR_MAX_ITER = 3000
Z_CLIP = 10.0             # zt: kẹp z trong [-10, 10]; khóa đã học = -10

# ---- chunk khóa học (ô 4: CH) – mỗi key một chunk, chỉ giữ GIÁ TRỊ (không ghép tên key vào văn bản)
COURSE_CHUNKS: tuple[tuple[str, str, str], ...] = (
    # key nội bộ, nhãn notebook, nhãn tiếng Việt cho giải thích
    ("title", "Tên", "tên khóa"),
    ("skills", "Skills", "kỹ năng đạt được"),
    ("learn", "Learn", "mục tiêu học tập"),
    ("prereq", "Prereq", "yêu cầu đầu vào"),
    ("description", "Description", "mô tả"),
    ("syllabus", "Syllabus", "nội dung chương trình"),
)
COURSE_KEYS = tuple(k for k, _, _ in COURSE_CHUNKS)
LIST_CHUNKS = {"skills", "prereq"}   # danh sách 'a; b' → 'a, b' (hàm lst)

# ---- chunk hồ sơ (ô 4: PCH) – chỉ trường có trong dữ liệu
# KHÁC notebook (yêu cầu 08/12/2026): văn bản chunk "career" đưa vào BM25 / e5 là MÔ TẢ NGHỀ O*NET của mã nghề đã chọn
# (không phải tên nghề) – tên chỉ để hiển thị. Notebook có 2 chunk (tên nghề + mô tả nghề "career_desc"); nay chỉ còn
# 1 chunk nghề nên bỏ "career_desc" (trùng nội dung). Chỉ nhóm nghề lớn (SOC major, không có mô tả O*NET) → tên nhóm.
# Văn bản dựng ở MỘT chỗ (core.profile_chunks) cho cả huấn luyện (build_hybrid) và phục vụ (hybrid_service).
PROFILE_CHUNKS: tuple[tuple[str, str, str], ...] = (
    ("field", "Ngành", "ngành học"),
    ("career", "Mục tiêu nghề (mô tả O*NET)", "mục tiêu nghề nghiệp (mô tả nghề O*NET)"),
    ("interests", "Sở thích", "sở thích"),
)
PROFILE_KEYS = tuple(k for k, _, _ in PROFILE_CHUNKS)
# khóa chunk hồ sơ của các phiên bản mô hình cũ (để nạp / giải thích được khi quay lại phiên bản trước)
LEGACY_PROFILE_CHUNKS = {"career_desc": ("Mô tả nghề (O*NET)", "mô tả nghề O*NET")}

LABEL = {k: lab for k, lab, _ in COURSE_CHUNKS + PROFILE_CHUNKS} | {k: v[0] for k, v in LEGACY_PROFILE_CHUNKS.items()}
LABEL_VI = {k: vi for k, _, vi in COURSE_CHUNKS + PROFILE_CHUNKS} | {k: v[1] for k, v in LEGACY_PROFILE_CHUNKS.items()}

# ---- từ vựng: BM25 trên chunk (ô 2: TOK_CH, GRID)
TOK_CH = dict(stop_words="english", min_df=2, max_df=0.5, ngram_range=(1, 2))
BM25_GRID = [(k1, b) for k1 in (0.9, 1.2, 1.6) for b in (0.4, 0.75, 1.0)]

# ---- ngữ nghĩa: e5-base-v2 (thành phần ngữ nghĩa được chọn trên val ở tập coursera)
SEM_MODEL = "intfloat/e5-base-v2"
SEM_PREFIX = "query: "    # PREFIX của notebook cho e5 (áp cho MỌI văn bản: khóa và hồ sơ)
SEM_MAX_LEN = 512
SEM_DIM = 768

# ---- CF (ô 2)
NCF_GRID = [dict(f=32, wd=0.0), dict(f=64, wd=0.0), dict(f=32, wd=1e-5), dict(f=64, wd=1e-5)]
NCF_NEG, NCF_LR, NCF_BS, NCF_EPOCHS, NCF_PATIENCE = 4, 1e-3, 2048, 30, 3
FOLDIN_STEPS, FOLDIN_LR = 200, 0.05     # ước lượng vector người học mới (không có trong mô hình) – xem cf.fold_in

# ---- thành phần của lai (ô 4: CF4 + [LEX, SEM]) – CombSUM: cộng điểm z, trọng số bằng nhau
CF_COMPONENTS = ("itemknn", "bpr", "ncf")
COMPONENTS = (*CF_COMPONENTS, "lexical", "semantic")
GROUP = {"itemknn": "cf", "bpr": "cf", "ncf": "cf", "lexical": "lexical", "semantic": "semantic"}
COMPONENT_LABELS = {
    "itemknn": "ItemKNN", "bpr": "BPR-MF", "ncf": "NCF (NeuMF)",
    "lexical": "BM25 · 36 chunk pairs + profile", "semantic": "e5-base-v2 · 36 chunk pairs + profile",
}
NOTEBOOK_NAMES = {
    "itemknn": "ItemKNN", "bpr": "BPR-MF", "ncf": "NCF (NeuMF)",
    "lexical": "BM25 · 36 ô + hồ sơ", "semantic": "e5-base-v2 · 36 ô + hồ sơ",
}

# ---- 4 chế độ phục vụ: lai + 3 mô hình đi kèm
MODES = {
    "hybrid": {"label": "Hybrid CombSUM · CF + Lexical + Semantic", "notebook_name": "Lai CombSUM · CF + từ vựng + ngữ nghĩa (không Markov)",
               "components": COMPONENTS},
    "cf": {"label": "Collaborative Filtering (CombSUM of ItemKNN, BPR-MF, NCF)", "notebook_name": "Lai CombSUM · CF (không Markov)",
           "components": CF_COMPONENTS},
    "lexical": {"label": "Lexical · BM25 36 chunk pairs + profile", "notebook_name": "BM25 · 36 ô + hồ sơ",
                "components": ("lexical",)},
    "semantic": {"label": "Semantic · e5-base-v2 36 chunk pairs + profile", "notebook_name": "e5-base-v2 · 36 ô + hồ sơ",
                 "components": ("semantic",)},
}
DEFAULT_MODE = "hybrid"

# Kết quả THAM CHIẾU của notebook (tập coursera, test, 15.062 người, 150 khóa) – đọc từ output ô 6.
# Chỉ giữ phương pháp CÙNG cấu hình với ứng dụng: lai / CF của notebook có Markov nên không còn so trực tiếp được.
NOTEBOOK_COURSERA = {
    "lexical": {"val_ndcg10": 0.6044, "test_ndcg10": 0.5837, "test_hr10": 0.8255, "test_mrr": 0.5110},
    "semantic": {"val_ndcg10": 0.6129, "test_ndcg10": 0.5918, "test_hr10": 0.8210, "test_mrr": 0.5234},
    "itemknn": {"val_ndcg10": 0.6245, "test_ndcg10": 0.6150, "test_hr10": 0.8253, "test_mrr": 0.5515},
    "bpr": {"val_ndcg10": 0.5763, "test_ndcg10": 0.5539, "test_hr10": 0.7826, "test_mrr": 0.4872},
    "ncf": {"val_ndcg10": 0.5312, "test_ndcg10": 0.5266, "test_hr10": 0.7619, "test_mrr": 0.4591},
}
NOTEBOOK_SOURCE = "DaiDien_MoHinh.ipynb – tập coursera (ô 6: bảng kết quả, ô 16: thành phần lai)"

MODEL_VERSION_PREFIX = "hybrid-combsum"

# ---- tái xếp hạng sau mô hình (engine.recommend) – luật sư phạm, KHÔNG phải tham số học (yêu cầu 08/12/2026)
# 1) Chuỗi: khóa thứ n (> 1) của một chuỗi chỉ được gợi ý khi đã học khóa liền trước trong chuỗi; khóa bị chặn được thay
#    bằng "bước kế tiếp" của chuỗi (khóa có thứ tự nhỏ nhất chưa học).
# 2) Kỹ năng tiên quyết: khóa có yeu_cau_dau_vao chỉ được gợi ý khi kỹ năng hiện có (Knowledge & Skills = kỹ năng đạt
#    được của các khóa đã học) phủ ≥ PREREQ_MIN_COVERAGE số kỹ năng yêu cầu (1.0 = đủ tất cả). Khóa bị chặn được thay
#    bằng khóa "bắc cầu" (dạy kỹ năng còn thiếu). Khóa thay thế (cả bước kế tiếp của chuỗi) phải nằm trong
#    SUBSTITUTE_WINDOW vị trí đầu của thứ tự điểm – giữ độ liên quan với người học.
# 3) Cấp độ: lấy LEVEL_POOL × k khóa hợp lệ điểm cao nhất; khóa có cấp độ CAO HƠN trình độ hiện tại (cấp độ cao nhất
#    trong các khóa đã học; người mới = 0) xếp sau, cấp độ càng cao càng sau; khóa không vượt trình độ cùng một bậc
#    (giữ thứ tự điểm) → cắt k. Người mới: Beginner → Mixed → Intermediate → Advanced.
#    LEVEL_POOL = 1 → chỉ sắp lại thứ tự hiển thị của đúng Top-k theo điểm.
PREREQ_MIN_COVERAGE = 1.0
SUBSTITUTE_WINDOW = 200
LEVEL_POOL = 2
LEVEL_RANK = {"BEGINNER": 1, "MIXED": 2, "INTERMEDIATE": 3, "ADVANCED": 4}
LEVEL_UNKNOWN_RANK = 2          # khóa không ghi cấp độ: xếp như MIXED (không ưu tiên, không phạt)
LEVEL_LABEL = {"BEGINNER": "Beginner", "MIXED": "Mixed", "INTERMEDIATE": "Intermediate", "ADVANCED": "Advanced"}
