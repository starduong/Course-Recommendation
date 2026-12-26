"""Dựng data/taxonomy/curated_texts.json – văn bản ngành (CIP) / nghề (O*NET) đã bổ sung, áp lên bản gốc khi nạp danh mục
(scripts/migrate_taxonomy: load_sources + lệnh `curate`). File gốc NCES / O*NET KHÔNG bị sửa; mỗi mục giữ văn bản gốc.

    python -m scripts.build_curated_taxonomy          # ghi data/taxonomy/curated_texts.json (không đụng DB)

Hai nhóm (26/12/2026, docs/TAXONOMY.md › Văn bản bổ sung):
1. Mã CIP "Other" (xx.xx99) có định nghĩa chung chung "Any instructional program in … not listed above." – 236 mã chọn
   được. Định nghĩa mới ghép TỪ CHÍNH FILE NCES (cách "C"): chủ đề của mã + tên các chương trình cụ thể cùng nhóm +
   định nghĩa đầy đủ của chúng (mã xx.9999: các series của family + định nghĩa family 2 chữ số) + ví dụ NCES.
   Đánh giá trên engine (người mới, chỉ có Ngành, 278 khóa): khóa Top-10 đúng lĩnh vực 32,7% → 42,8%, khóa "bạn giả"
   (chỉ khớp chữ khuôn mẫu instructional / program…) 578 → 13.
2. Chip Suggested (course_service.SUGGESTED_FIELDS / SUGGESTED_CAREERS): chọn bằng cách chấm Top-10 thật – số khóa
   có TÊN chứa từ của ngành / nghề. Chỉ dùng câu nguyên văn hoặc rút gọn từ NCES CIP 2020 / O*NET 31.0 (Task Statements,
   Software Skills › Hot Technology). 15-2051.00 Data Scientists: mô tả gốc 10/10 khóa "data" nhưng câu "natural language
   processing, and machine learning" kéo Introduction to Artificial Intelligence vào Top-10 khi ghép với 30.7099 – thay
   bằng 2 task cốt lõi O*NET để Ngành, Ngành + Nghề không có khóa lạc đề / khóa AI thuần, còn thêm sở thích Machine
   Learning thì khóa AI quay lại (30.7099 cũng được thêm 5 chủ đề giảng dạy NCES vì cùng yêu cầu). Mã đã tốt với văn bản gốc thì giữ nguyên; 13-1199.06 – bản
   thêm 2 task (storefront / e-mail marketing) không tăng khóa đúng chủ đề (4/10, khóa thứ 5 chỉ trùng chữ 'email' trong
   Write Professional Emails) mà đẩy Business English lên #2 thay Social Media Marketing, cả khi ghép với 52.1402.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "taxonomy"
OUT = DATA / "curated_texts.json"

GENERIC = re.compile(r"^any instructional program", re.I)

# ---------------------------------------------------------------- chip Suggested (đã chấm, xem docstring)
CIP_CHIPS = {
    "11.0299": {
        "text": "A program in computer programming and program coding in programming languages such as Python, "
                "JavaScript, Java, C++, C#, Go, Ruby, PHP, Swift.",
        "basis": "Built from O*NET 15-1251.00 Computer Programmers: a core task (programming and program coding) and the "
                 "occupation's O*NET Hot Technologies (programming languages).",
        "score": "Thay câu NCES 'Any instructional program in computer programming not listed above.'. Ngành riêng: "
                 "#1 Tools for Data Science, 9 khóa còn lại là lập trình, không còn Technical Support Fundamentals "
                 "(regex tên 7/10 vì không bắt 'Front-End Development', 'TensorFlow'; bản gốc 8/10). Cặp với Web "
                 "Developers: 10/10 khóa lập trình / web (regex 9/10; bản gốc 8/10). Bản đủ 12 ngôn ngữ đưa Technical "
                 "Support lên #2. Các bản diễn giải định nghĩa NCES 11.0201 chỉ 4–5/10 (chữ design / methods kéo "
                 "Graphic Design, UX Design lên)",
    },
    "30.7099": {      # chip "Data Science, Other" – mang định nghĩa đã chấm (trước 26/12 gắn ở 30.7199 Data Analytics, Other)
        "text": "A program in data science that prepares individuals to generate insights from data and identify and predict "
                "trends. Includes instruction in computer databases, trend spotting, regression analysis, data storage, "
                "and data representation.",
        "basis": "Built from CIP 2020 definitions of related programs: 30.7101 Data Analytics, General, with instruction "
                 "topics of 30.7001 Data Science, General and 27.0501 Statistics, General.",
        "score": "Yêu cầu demo (26/12): ngành riêng không có khóa lạc đề và không có khóa AI thuần (tên có AI mà không có "
                 "'data'); khóa AI về dữ liệu được phép. Câu 30.7101 đơn lẻ: 2 khóa AI thuần (#4 AI Agents 101, #5 AI "
                 "For Everyone). Quét 2.665 văn bản ghép cụm NCES (hill climbing): chỉ bản này có 10/10 khóa tên chứa "
                 "'data'; các bản lân cận đều có ≥ 1 khóa lạc đề. Chip chuyển từ 30.7199 sang 30.7099 (người dùng: "
                 "Top-10 toàn khóa Data Science); 30.7199 về định nghĩa cách C như mã Other khác",
    },
    "52.1402": {
        "append": "Related instruction in digital marketing, e-commerce, online consumer psychology, search engine "
                  "optimization, social media marketing, and web analytics.",
        "basis": "CIP 2020 definition, plus the instruction list of the related program 52.1404 Digital Marketing.",
        "score": "ngành riêng: tên marketing 2 → 3/10, Business 6 → 8/10, #1–#2 = Digital Marketing and E-commerce, Google "
                 "SEO; cặp với Online Merchants: tên 4/10, Business 8/10. Trần ≈ 5 tên: người mới chỉ có ~5 khóa "
                 "marketing / e-commerce đủ điều kiện (các khóa còn lại là bước 2–7 của chuỗi Google Digital Marketing). "
                 "Bản rút gọn 'Marketing research for marketing managers…' cho 4/10 tên nhưng kéo Ecology, Well-Being "
                 "lên #3–#4 nên không dùng",
    },
}
ONET_CHIPS = {
    "15-2051.00": {   # "text" = thay hẳn mô tả gốc (không nối thêm)
        "text": ["Analyze, manipulate, or process large sets of data using statistical software.",
                 "Test, validate, and reformulate models to ensure accurate prediction of outcomes of interest."],
        "basis": "The two most important core O*NET tasks of the occupation (replacing the O*NET description).",
        "score": "Hill climbing trên 17 task O*NET + 4 câu mô tả gốc, chấm cả cặp ngành 30.7099 + nghề lẫn nghề riêng: "
                 "cả hai 10/10 khóa tên chứa 'data', 0 khóa AI thuần; + sở thích Machine Learning: 2 khóa AI thuần (AI "
                 "Agents 101, AI For Everyone). Mô tả gốc: câu NLP / machine learning kéo Introduction to AI lên #3 khi "
                 "ghép với 30.7099. 92 học viên dataset có nghề này: nDCG@10 0,6300 → 0,6247 (KTC95% [−0,0157; "
                 "+0,0018], chứa 0), HR@10 0,783 → 0,761",
    },
    "15-1254.00": {
        "add": ["Write supporting code for Web applications or Web sites.",
                "Hot technologies: Hypertext markup language HTML, Cascading style sheets CSS, JavaScript, TypeScript, "
                "React, Google Angular, Node.js, jQuery, PHP, Django, Microsoft ASP.NET."],
        "basis": "O*NET description, plus a core O*NET task and the occupation's O*NET Hot Technologies.",
        "score": "5/10 → 9/10 (nghề riêng). 250 học viên dataset có nghề này: nDCG@10 0,7258 → 0,7273 (KTC95% chứa 0)",
    },
}


def _clean(s: str) -> str:
    return " ".join((s or "").split())


def _csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def other_definitions(cip: list[dict]) -> dict[str, dict]:
    """Cách C cho mọi mã "Other" chọn được (trừ chip đã có văn bản riêng)."""
    fam_def, ser_title = {}, {}
    for r in _csv(DATA / "CIPCode2020_nces.csv"):
        c = r["CIPCode"].strip('="')
        if len(c) == 2:
            fam_def[c] = _clean(r["CIPDefinition"])
        elif len(c) == 5:
            ser_title[c] = r["CIPTitle"].strip().rstrip(".")
    by = {r["code"]: r for r in cip}
    series = defaultdict(list)
    for r in cip:
        if r["selectable"] == "True":
            series[r["series_code"]].append(r)

    def is_other(r):
        return r["selectable"] == "True" and bool(GENERIC.match(r["definition"].strip()))

    def topic(r):
        m = re.match(r"any instructional program (?:in|that) (.*?)(?: not listed above)?\.?$", _clean(r["definition"]), re.I)
        return m.group(1).strip() if m else r["series_title"].lower()

    def examples(r):
        ex = [e.strip(" -") for e in re.split(r"\s-\s", re.sub(r"^Examples:\s*", "", r["examples"] or "")) if e.strip(" -")]
        return f" Examples: {'; '.join(ex)}." if ex else ""

    out = {}
    for r in cip:
        if not is_other(r):
            continue
        sib = [s for s in series[r["series_code"]] if s["code"] != r["code"] and not is_other(s)]
        fam = r["code"][:2]
        if sib:
            names = "; ".join(s["title"] for s in sib)
            text = (f"A program in {topic(r)} that is not covered by the specific programs of this group: {names}."
                    f"{examples(r)} Related programs: " + " ".join(f"{s['title']}: {_clean(s['definition'])}" for s in sib))
            basis = "Built from the CIP 2020 definitions of the other programs in series " + r["series_code"] + "."
        else:
            ss = sorted({s["series_code"] for s in cip if s["family_code"] == fam and s["selectable"] == "True"
                         and not s["series_code"].endswith("99") and s["series_code"] != r["series_code"]})
            names = "; ".join(ser_title.get(s) or series[s][0]["series_title"] for s in ss if series[s])
            text = f"A program in {topic(r)}."
            if names:
                text = (f"A program in {topic(r)} that is not covered by the specific program areas of this field: "
                        f"{names}.")
            text += f"{examples(r)} {fam_def.get(fam, '')}".rstrip()
            basis = f"Built from the CIP 2020 definition of family {fam} and the titles of its program series."
        out[r["code"]] = {"text": _clean(text), "original": _clean(r["definition"]), "basis": basis,
                          "method": "other_group"}
    return out


def main() -> None:
    cip = _csv(DATA / "cip_2020.csv")
    by = {r["code"]: r for r in cip}
    occ = {r["onet_code"]: r for r in _csv(DATA / "onet_soc_2019_occupations.csv")}
    cip_out = other_definitions(cip)
    for code, v in CIP_CHIPS.items():
        orig = _clean(by[code]["definition"])
        cip_out[code] = {"text": v.get("text") or f"{orig} {v['append']}", "original": orig, "basis": v["basis"],
                         "method": "suggested_chip", "evaluation": v["score"]}
    onet_out = {}
    for code, v in ONET_CHIPS.items():
        orig = _clean(occ[code]["mo_ta"])
        onet_out[code] = {"text": " ".join(v["text"] if "text" in v else [orig, *v["add"]]), "original": orig,
                          "basis": v["basis"],
                          "method": "suggested_chip", "evaluation": v["score"]}
    doc = {"note": "Văn bản bổ sung cho chunk hồ sơ (ngành = định nghĩa CIP, nghề = mô tả O*NET). Tạo bởi "
                   "scripts/build_curated_taxonomy.py; áp bởi scripts/migrate_taxonomy (load_sources, lệnh curate). "
                   "original = văn bản gốc NCES / O*NET.",
           "cip": dict(sorted(cip_out.items())), "onet": dict(sorted(onet_out.items()))}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Ghi {OUT}: {len(cip_out)} mã CIP ({sum(v['method'] == 'other_group' for v in cip_out.values())} mã Other), "
          f"{len(onet_out)} nghề O*NET")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
