"""Step 4 — Structure segmentation.

Turns a cleaned document into ordered *units* that follow the document's own
structure, before any size-based chunking:

  * article mode  — regulations/instructions: one unit per "المادة (n)" (or ordinal
    clause "أولاً، ثانياً..."), amendment footnotes moved to the end of their article.
  * heading mode  — Markdown pages: one unit per "##" section.
  * block mode    — study plans, timetables, calendar, syllabi, forms: every table is a
    unit (with its caption); text between tables is a unit.

Each unit: {"kind", "heading", "article_number", "text", "pages": [..], "footnotes": [..]}
"""
import re

PAGE_MARK = re.compile(r"^<<<PAGE (\d+)>>>$")
ARTICLE = re.compile(r"^\s*(?:ا?ل)?ماد[ةه]\s*[\(\)（）]?\s*([0-9٠-٩]{1,3})\s*[\(\)（）]?\s*[:：\-–.]?\s*(.*)$")
ORDINALS = ["أولا", "ثانيا", "ثالثا", "رابعا", "خامسا", "سادسا", "سابعا", "ثامنا", "تاسعا", "عاشرا",
            "حادي عشر", "ثاني عشر", "ثالث عشر", "رابع عشر", "خامس عشر"]
ORDINAL = re.compile(r"^\s*(" + "|".join(ORDINALS) + r")[ًٌ]?\s*[:：\-–.]\s*(.*)$")
# Amendment footnotes: "(1) تم تعديل..." / "* عدلت بموجب..." / "(!) تم التعديل..."
FOOTNOTE = re.compile(r"^\s*[\(\)\[]?\s*[0-9١-٩!*|]{1,2}\s*[\)\(\]]?\s*[-–]?\s*"
                      r"(?:تم|تمت|تتم|عدل|عُدل|عدلت|أضيف|اضيف|أضيفت|ألغي|الغي|ألغيت|بموجب|معدل)(?=\s)")
TO_WESTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

MODE_BY_CATEGORY = {
    "university_regulations": "article", "department_information": "heading",
    "study_plans": "block", "course_sections": "block", "academic_calendar": "block", "course_syllabi": "block",
}


def choose_mode(doc: dict, text: str) -> str:
    mode = MODE_BY_CATEGORY.get(doc["category"])
    if mode:
        return mode
    if doc["file_type"] == "md":
        return "heading"
    n_articles = sum(1 for l in text.splitlines() if ARTICLE.match(l) or ORDINAL.match(l))
    return "article" if n_articles >= 2 else "block"


def _new(kind, heading=None, article=None):
    return {"kind": kind, "heading": heading, "article_number": article, "lines": [], "pages": set(), "footnotes": []}


def _finish(units):
    out = []
    for u in units:
        text = "\n".join(u["lines"]).strip()
        if u["footnotes"]:
            text += "\n\nهوامش التعديل:\n" + "\n".join(u["footnotes"])
        if not text.strip():
            continue
        out.append({"kind": u["kind"], "heading": u["heading"], "article_number": u["article_number"],
                    "text": text, "pages": sorted(u["pages"]), "has_table": any(l.startswith("|") for l in u["lines"]),
                    "part_title": u.get("part_title")})
    return out


# Header word "المادة" as written, or as Tesseract sometimes misreads it in Latin ("Salt!", "sll").
HEADER_WORD = r"(?:(?:ا?ل)?ماد[ةه]|[A-Za-z!|]{2,8})"
NUM_TOKEN = re.compile(r"[0-9٠-٩]{1,3}")


def detect_article(line: str, expected: int | None) -> tuple[int | None, bool]:
    """Return (article number, repaired?) if `line` is an article header, else (None, False).

    A header is "المادة (n)" followed by ":" / "-" or end of line. Cross-references such as
    "المادة (16) من هذه التعليمات" are rejected. When OCR garbles the header word or the
    number, the line is accepted only if it contains the *expected* next number, so the
    article sequence of the document itself is used as evidence.
    """
    s = line.strip()
    m = re.match(r"^:?:?\s*" + HEADER_WORD + r"\s*[\(\)（）]?\s*([0-9٠-٩]{1,3})\s*[\(\)（）]?\s*(?:[:：\-–.]|$)", s)
    if m:
        n = int(m.group(1).translate(TO_WESTERN))
        arabic_word = bool(re.match(r"^:?:?\s*(?:ا?ل)?ماد[ةه]", s))
        if arabic_word and (expected is None or n <= expected + 3):
            return n, False
        if expected is not None and n in (expected, expected + 1) and len(s) <= 200:
            return n, True                     # OCR misread the word "المادة"
    # garbled numbers, e.g. "المادة(210)16):" or "المادة(2)19:" or "::(8) Salt!"
    if len(s) <= 200 and re.match(r"^:?:?\s*(?:" + HEADER_WORD + r"|[\(\)])", s) and expected is not None:
        head = s[:40]
        nums = [int(x.translate(TO_WESTERN)) for x in NUM_TOKEN.findall(head)]
        if expected in nums and (":" in head or len(s.split()) <= 4) and not re.search(r"\bمن\s+(?:هذه|هذا|نظام|قانون)", s[:60]):
            return expected, True
    return None, False


def segment_articles(text: str) -> list[dict]:
    lines = text.splitlines()
    numeric = sum(1 for l in lines if detect_article(l, None)[0]) >= 2
    units = [_new("preamble", "الديباجة")]
    page, expected, part_title, repaired, in_footnote = None, 1, None, 0, False
    for line in lines:
        m = PAGE_MARK.match(line.strip())
        if m:
            page = int(m.group(1))
            in_footnote = False
            continue
        if not line.strip():
            in_footnote = False
        elif in_footnote and units[-1]["footnotes"] and not FOOTNOTE.match(line):
            units[-1]["footnotes"][-1] += " " + line.strip()      # wrapped footnote line
            continue
        num, fixed = detect_article(line, expected) if numeric else (None, False)
        o = ORDINAL.match(line) if num is None else None
        if num is not None:
            units.append(_new("article", f"المادة ({num})", str(num)))
            if part_title:                      # part heading ("ثانياً: القروض") belongs to the next article
                units[-1]["lines"].append(part_title)
                units[-1]["part_title"] = part_title
                part_title = None
            if fixed:
                repaired += 1
                rest = re.sub(r"^.*?[0-9٠-٩]{1,3}\s*[\(\)（）]?\s*[:：\-–.]?", "", line.strip(), count=1)
                rest = rest.strip().lstrip(")(（）:： ")
                line = f"المادة ({num}):" + (" " + rest.strip() if rest.strip() else "")
            expected = num + 1
        elif o and not numeric:
            title = re.sub(r"\s+", " ", line.strip())
            title = title if len(title) <= 70 else title[:70].rsplit(" ", 1)[0] + "…"
            units.append(_new("article", title, o.group(1)))
        elif o and numeric and len(line.split()) <= 6:
            part_title = line.strip()
            continue
        cur = units[-1]
        if page:
            cur["pages"].add(page)
        if FOOTNOTE.match(line) and cur["kind"] == "article":
            cur["footnotes"].append(line.strip())
            in_footnote = True
        else:
            cur["lines"].append(line)
    if part_title:
        units[-1]["lines"].append(part_title)
    out = _finish(units)
    # An article followed by a jump in numbering probably swallowed a header OCR could not read.
    arts = [u for u in out if u["kind"] == "article" and str(u["article_number"]).isdigit()]
    for a, b in zip(arts, arts[1:]):
        if int(b["article_number"]) > int(a["article_number"]) + 1:
            missing = list(range(int(a["article_number"]) + 1, int(b["article_number"])))
            a["review_note"] = "قد يحتوي على نص المادة/المواد " + "، ".join(map(str, missing)) + " (عنوان لم يُتعرّف عليه في OCR)"
    if out:
        out[0]["repaired_headers"] = repaired
    return out


def segment_headings(text: str) -> list[dict]:
    units = [_new("section", "مقدمة")]
    for line in text.splitlines():
        if line.startswith("# "):
            continue                                   # document title -> context line, not content
        if line.startswith("## "):
            units.append(_new("section", line[3:].strip()))
            continue
        units[-1]["lines"].append(line)
    return _finish(units)


def segment_blocks(text: str) -> list[dict]:
    """Paragraph blocks separated by blank lines; a table keeps a short preceding caption."""
    units, page = [], None
    blocks = re.split(r"\n\s*\n", text)
    pending_caption = None
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        m = PAGE_MARK.match(b)
        if m:
            page = int(m.group(1))
            continue
        if b.startswith("## "):
            first, _, rest = b.partition("\n")
            units.append(_new("section", first[3:].strip()))
            b = rest.strip()
            if not b:
                continue
        is_table = b.startswith("|")
        if is_table:
            u = _new("table", pending_caption)
            if pending_caption:
                u["lines"].append(pending_caption)
                pending_caption = None
                if units and units[-1]["kind"] == "caption":
                    units.pop()
            u["lines"].append(b)
        else:
            words = len(b.split())
            if words <= 30:
                pending_caption = b if not pending_caption else pending_caption + "\n" + b
                u = _new("caption", b.splitlines()[0][:80])
                u["lines"].append(b)
            else:
                pending_caption = None
                u = _new("text", None)
                u["lines"].append(b)
        if page:
            u["pages"].add(page)
        units.append(u)
    for u in units:
        if u["kind"] == "caption":
            u["kind"] = "text"
    return _finish(units)


def segment(doc: dict, text: str) -> tuple[str, list[dict]]:
    mode = choose_mode(doc, text)
    fn = {"article": segment_articles, "heading": segment_headings, "block": segment_blocks}[mode]
    return mode, fn(text)
