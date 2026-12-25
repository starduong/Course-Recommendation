"""Cấu hình phương pháp lai **công thức λ · Markov + BGE-M3 + BM25** (BaoCao54_Final_can_bang.ipynb, mục 3b).

    điểm(u, i) = λ_u · Markov(u, i) + (1 − λ_u) · [β · ngữ nghĩa(u, i) + (1 − β) · BM25(u, i)],   λ_u = λmax · n_u / (n_u + μ)

Hằng số chép từ ô 2 của notebook. Giá trị CHỌN TRÊN VAL (k1/b của BM25 chunk, cách gộp tổng/max từng ô, mô hình XGBoost
ghép 54 ô, μ, β, λmax, cấu hình NCF) KHÔNG đặt tay ở đây – scripts/build_hybrid.py học lại trên dữ liệu của notebook
(data_Final_can_bang) theo đúng quy trình và ghi vào database / artifacts.

Các chế độ phục vụ: hybrid (công thức λ), markov, lexical (BM25 · 54 ô XGBoost), semantic (BGE-M3 · 54 ô XGBoost).
Chế độ CF (NCF) đã gỡ ngày 18/12/2026; hằng số NCF bên dưới chỉ còn để đọc artifact tham chiếu.
"""
from __future__ import annotations

SEED = 0
VAL_USERS = 5000          # uv: 5.000 người val để học (XGBoost); uw: 5.000 người val KHÁC để chọn (μ, β, mô hình)
Z_CLIP = 10.0             # zt: kẹp z trong [-10, 10]; khóa đã học = -10
# Chuẩn hóa z của 3 thành phần (Markov, BGE-M3, BM25) về khoảng mở (-1, 1) khi phục vụ (25/12/2026): chia cả ba cho CÙNG
# một số của từng người, D = max |z| trên mọi khóa chưa học của cả ba thành phần, rồi nhân Z_DISPLAY_MAX. Cùng một hệ số
# dương cho cả ba nên λ, β, thứ hạng và Top-K giữ nguyên; giá trị lớn nhất là ±0,998 (không bao giờ đúng ±1).
Z_DISPLAY_MAX = 0.998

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
# KHÁC notebook (yêu cầu 08/12/2026): văn bản chunk "career" đưa vào BM25 / BGE-M3 là MÔ TẢ NGHỀ O*NET của mã nghề đã chọn
# (không phải tên nghề) – tên chỉ để hiển thị. Notebook có 2 chunk (tên nghề + mô tả nghề "career_desc"); nay chỉ còn
# 1 chunk nghề nên bỏ "career_desc" (trùng nội dung). Chỉ nhóm nghề lớn (SOC major, không có mô tả O*NET) → tên nhóm.
# Văn bản dựng ở MỘT chỗ (core.profile_chunks) cho cả huấn luyện (build_hybrid) và phục vụ (hybrid_service).
PROFILE_CHUNKS: tuple[tuple[str, str, str], ...] = (       # thứ tự như notebook BaoCao54: Ngành, Sở thích, Nghề
    ("field", "Ngành", "ngành học"),
    ("interests", "Sở thích", "sở thích"),
    ("career", "Mục tiêu nghề (mô tả O*NET)", "mục tiêu nghề nghiệp (mô tả nghề O*NET)"),
)
PROFILE_KEYS = tuple(k for k, _, _ in PROFILE_CHUNKS)
# khóa chunk hồ sơ của các phiên bản mô hình cũ (để nạp / giải thích được khi quay lại phiên bản trước)
LEGACY_PROFILE_CHUNKS = {"career_desc": ("Mô tả nghề (O*NET)", "mô tả nghề O*NET")}

# ---- nhiều ngành / nhiều mục tiêu nghề (yêu cầu 23/12/2026)
# Người học chọn tối đa MAX_PROFILE_CHOICES ngành và chừng ấy nghề. Lựa chọn thứ nhất giữ khóa chunk gốc ("field",
# "career"); lựa chọn thứ k ≥ 2 là chunk "field_k" / "career_k" (cùng loại văn bản: định nghĩa CIP / mô tả nghề O*NET).
# Mô hình (XGBoost 54 ô) học với MỘT ngành và MỘT nghề mỗi người, nên mỗi ô hồ sơ của nhóm nhiều lựa chọn lấy MAX theo
# từng khóa trên các lựa chọn (khóa hợp với bất kỳ ngành / nghề nào đã chọn đều được điểm của lựa chọn hợp nhất), rồi mới
# điền trung tính và chuẩn hóa z như cũ. Chỉ một lựa chọn → đúng phép tính cũ (kết quả không đổi).
MULTI_PROFILE_KEYS = ("field", "career")
MAX_PROFILE_CHOICES = 5


def variant_key(base: str, position: int) -> str:
    """Khóa chunk của lựa chọn thứ `position` (1 = khóa gốc)."""
    return base if position == 1 else f"{base}_{position}"


def variant_base(key: str) -> tuple[str, int]:
    """'career_3' → ('career', 3); 'field' → ('field', 1); khóa khác (interests, career_desc…) → (key, 1)."""
    head, _, tail = key.rpartition("_")
    if head in MULTI_PROFILE_KEYS and tail.isdigit() and 2 <= int(tail) <= MAX_PROFILE_CHOICES:
        return head, int(tail)
    return key, 1


PROFILE_VARIANT_KEYS = tuple(variant_key(h, n) for h in MULTI_PROFILE_KEYS for n in range(2, MAX_PROFILE_CHOICES + 1))
_VARIANT_LABEL = {variant_key(h, n): (f"{lab} {n}", f"{vi} thứ {n}") for h, lab, vi in PROFILE_CHUNKS
                  if h in MULTI_PROFILE_KEYS for n in range(2, MAX_PROFILE_CHOICES + 1)}

LABEL = ({k: lab for k, lab, _ in COURSE_CHUNKS + PROFILE_CHUNKS} | {k: v[0] for k, v in LEGACY_PROFILE_CHUNKS.items()}
         | {k: v[0] for k, v in _VARIANT_LABEL.items()})
LABEL_VI = ({k: vi for k, _, vi in COURSE_CHUNKS + PROFILE_CHUNKS} | {k: v[1] for k, v in LEGACY_PROFILE_CHUNKS.items()}
            | {k: v[1] for k, v in _VARIANT_LABEL.items()})

# ---- từ vựng: BM25 trên chunk (ô 2: TOK_CH, GRID)
TOK_CH = dict(stop_words="english", min_df=2, max_df=0.5, ngram_range=(1, 2))
BM25_GRID = [(k1, b) for k1 in (0.9, 1.2, 1.6) for b in (0.4, 0.75, 1.0)]

# ---- ngữ nghĩa: BAAI/bge-m3 dense (BaoCao54_Final_can_bang.ipynb: mô hình ngữ nghĩa tốt nhất sau XGBoost, chọn trên val)
SEM_MODEL = "BAAI/bge-m3"
SEM_PREFIX = ""           # notebook chỉ thêm tiền tố cho e5; bge-m3 không có tiền tố
SEM_MAX_LEN = 2048        # m3_encode(L=2048)
SEM_DIM = 1024

# ---- CF học máy (ô 2, ô 21): NCF (NeuMF) – chế độ CF riêng. Mô hình phục vụ: bản huấn luyện trên Kaggle cho 4.114 khóa
NCF_NEG = 4                     # khóa âm / lượt khi fold-in NeuMF (BCE)
FOLDIN_STEPS, FOLDIN_LR = 200, 0.05     # ước lượng vector người học mới (không có trong mô hình) – xem cf.fold_in

# ---- thành phần
CONTENT = ("lexical", "semantic")
HYBRID_COMPONENTS = ("markov", "semantic", "lexical")          # công thức λ
COMPONENTS = HYBRID_COMPONENTS          # chế độ CF (NCF) đã gỡ khỏi ứng dụng (18/12/2026)
CF_COMPONENTS: tuple[str, ...] = ()
GROUP = {"markov": "sequence", "ncf": "cf", "lexical": "lexical", "semantic": "semantic"}
COMPONENT_LABELS = {
    "markov": "Markov (order-1)", "ncf": "NCF (NeuMF)",
    "lexical": "BM25 · 54 cells · XGBoost", "semantic": "BGE-M3 · 54 cells · XGBoost",
}
NOTEBOOK_NAMES = {
    "markov": "Markov", "ncf": "NCF (NeuMF)", "lexical": "BM25 · 54 ô · XGBoost", "semantic": "BGE-M3 · 54 ô · XGBoost",
}

# ---- nhãn ô CF theo hàm mất mát của mô hình NCF đang phục vụ (config["cf"]["ncf"]["loss"])
CF_LOSS_LABELS = {
    "ncf": {"bce": "NCF (NeuMF)", "ssm": "NCF (NeuMF, sampled softmax)"},
}


def apply_cf_labels(cf_cfg: dict | None) -> None:
    """Gọi khi nạp phiên bản mô hình: cập nhật nhãn hiển thị của ô ncf và nhãn chế độ CF."""
    loss = ((cf_cfg or {}).get("ncf") or {}).get("loss", "bce")
    COMPONENT_LABELS["ncf"] = CF_LOSS_LABELS["ncf"].get(loss, CF_LOSS_LABELS["ncf"]["bce"])


# ---- 4 chế độ phục vụ (chế độ CF · NCF đã gỡ 18/12/2026)
MODES = {
    "hybrid": {"label": "Hybrid λ · Markov + BGE-M3 + BM25", "notebook_name": "Công thức λ (mục 3b)",
               "components": HYBRID_COMPONENTS},
    "markov": {"label": "Markov · order-1 transitions", "notebook_name": "Markov", "components": ("markov",)},
    "lexical": {"label": "Lexical · BM25 54 cells (XGBoost)", "notebook_name": "BM25 · 54 ô · XGBoost",
                "components": ("lexical",)},
    "semantic": {"label": "Semantic · BGE-M3 54 cells (XGBoost)", "notebook_name": "BGE-M3 · 54 ô · XGBoost",
                 "components": ("semantic",)},
}
DEFAULT_MODE = "hybrid"

# Kết quả THAM CHIẾU in ra trong output của notebook (Colab, GPU) – test nDCG@10, cùng dữ liệu 20.544 người / 278 khóa.
NOTEBOOK_REFERENCE = {
    "lexical": {"test_ndcg10": 0.4980}, "semantic": {"test_ndcg10": 0.5052},
    "formula": {"mu": 50, "beta": 0.5},
}
NOTEBOOK_SOURCE = "BaoCao54_Final_can_bang.ipynb – ô 17 (XGBoost 54 ô), ô 21 (lọc cộng tác), ô 25 (công thức λ, mục 3b)"

MODEL_VERSION_PREFIX = "hybrid-lambda"

# ---- bằng chứng "Why this course": từ khuôn mẫu của nền tảng / văn phong mô tả khóa học. CHỈ lọc khi HIỂN THỊ thuật ngữ
# chung (điểm BM25 không đổi) – thuật ngữ nào chứa một trong các từ này bị bỏ qua, lấy thuật ngữ kế tiếp có nghĩa hơn.
EVIDENCE_STOPWORDS = frozenset("""
    learn learning learned learner learners ll ve course courses lesson lessons lecture lectures module modules week weeks
    video videos quiz quizzes reading readings assignment assignments discussion discussions forum office hours chapter
    chapters practice practical use using used uses like understand understanding introduction intro introduce
    introduces overview basic basics fundamental fundamentals concept concepts topic topics student students instructor
    professor dr welcome final end start new way ways help helps make makes able skill skills knowledge include
    includes including cover covers covered wide work working get gets take taking know need based provide provides
    congratulations certificate certificates professional hands earn job jobs ready real world experience gain apply
    applying task tasks case cases meaning various different important key specific first second also next google ibm
    want wants contains contain section sections better explore create write chuck part parts short view class
    large develop developing findings techniques methods trend various oriented
""".split())
EVIDENCE_MAX_SOURCES = 2        # Markov: số khóa nguồn tối đa nêu cho một gợi ý
EVIDENCE_MIN_SHARE = 0.25       # nguồn/ô thứ 2 chỉ nêu khi chiếm ≥ 25% tín hiệu của thành phần (Markov: điểm; BM25/BGE-M3: SHAP dương)

# ---- lọc sau mô hình (engine.recommend) – luật sư phạm, KHÔNG phải tham số học (yêu cầu 08/12, 13/12/2026)
# Luật chỉ LOẠI khóa không đủ điều kiện; thứ tự hiển thị = điểm của chế độ đang chọn, giảm dần (không có khóa thay thế,
# MMR hay sắp theo cấp độ – đã bỏ 13/12/2026).
# 1) Chuỗi: khóa thứ n (> 1) của một chuỗi chỉ được gợi ý khi đã học khóa liền trước trong chuỗi.
# 2) Kỹ năng đầu vào: khóa có yeu_cau_dau_vao chỉ được gợi ý khi kỹ năng hiện có (kỹ năng đạt được của các khóa đã
#    học) phủ ≥ PREREQ_MIN_COVERAGE số kỹ năng yêu cầu (1.0 = đủ tất cả). Áp dụng cả với khóa trong chuỗi.
PREREQ_MIN_COVERAGE = 1.0
