"""Step 3 — Arabic cleaning (for `text`) and normalization (for `text_normalized`).

Cleaning keeps the text faithful to the source for display and citation:
it only removes noise (repeated headers/footers, page numbers, browser print
stamps, BiDi control marks, tatweel) and fixes encoding artefacts.

Normalization produces a search-friendly copy and is NEVER shown to users.
"""
import re
import unicodedata
from collections import Counter

# ---------------------------------------------------------------- character-level rules
BIDI_CONTROLS = re.compile(r"[​-‏‪-‮⁦-⁩﻿­]")
TATWEEL = "ـ"
# Persian/Urdu code points that some PDFs emit for Arabic letters (visual glyph -> NFKC).
PERSIAN_TO_ARABIC = str.maketrans({"ی": "ي", "ھ": "ه", "ک": "ك", "ہ": "ه"})
DIACRITICS = re.compile(r"[ً-ْٰٓ-ٟ]")
ALEF_FORMS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
ARABIC_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# ---------------------------------------------------------------- line-level noise
PAGE_MARK = re.compile(r"^<<<PAGE (\d+)>>>$")
PAGE_NUMBER = re.compile(r"^\s*[-–—]?\s*(?:صفحة\s*)?\d{1,3}\s*(?:من\s*\d{1,3})?\s*[-–—]?\s*$")
PAGE_OF = re.compile(r"^\s*\d{1,3}\s*/\s*\d{1,3}\s*$")
BROWSER_STAMP = re.compile(r"^\s*\d{1,2}/\d{1,2}/\d{2},\s*\d{1,2}:\d{2}\s*(?:AM|PM)?\b.*$"
                           r"|^\s*https?://\S+.*$")          # browser footer: page URL (+ "1/2")
# university website footer printed on every page of web2.aabu.edu.jo
SITE_FOOTER = re.compile(r"Al al-Bayt University, P\.O\.BOX 130040.*?(?:e-mail:\s*\S*)?\s*$")
UI_WORDS = {"طباعة", "تخزين بحث", "بحــــث تخزين", "تخزين", "بحث", "0--0", "عرض", "اختر السنه", "اختر السنة",
            "اختر الدرجة العلمية"}
# links printed from web pages: "English (https://...)", "Home (/AR/Pages/default.aspx) / ..."
WEB_LINK_LINE = re.compile(r"^\S.{0,40}\((?:https?://|/[A-Za-z]{2}/)[^)]*\)")


def fix_characters(text: str) -> str:
    text = BIDI_CONTROLS.sub("", text)
    # presentation-form glyphs that survived (e.g. OCR or Word) -> base letters
    text = "".join(unicodedata.normalize("NFKC", ch) if "ﭐ" <= ch <= "ﻼ" else ch for ch in text)
    text = text.translate(PERSIAN_TO_ARABIC)
    text = text.replace(TATWEEL, "")
    text = text.replace(" ", " ").replace("\t", " ")
    # blank form fields: "__________" / "........" / "-------" -> a short placeholder
    text = re.sub(r"_{4,}", "____", text)
    text = re.sub(r"\.{5,}", "....", text)
    text = re.sub(r"(?<![|])-{5,}(?![|])", "----", text)
    return text


# Lines that carry structure must never be treated as running headers.
PROTECTED = re.compile(r"^\s*(?:ا?ل)?ماد[ةه]\s*[\(\)]?\s*[0-9٠-٩]|^\s*#|^\s*\|")


def _norm_key(line: str) -> str:
    """Comparison key for header detection. Digits are KEPT so that "المادة (5)" and
    "المادة (6)" stay different; page numbers are handled by remove_noise_lines()."""
    return re.sub(r"[\s\W_]+", "", line)


def remove_repeated_lines(text: str, min_pages: int = 3, ratio: float = 0.5) -> tuple[str, list[str]]:
    """Drop lines that repeat on >= ratio of pages (running headers / footers)."""
    pages = re.split(r"(?m)^<<<PAGE \d+>>>$", text)
    n_pages = sum(1 for p in pages if p.strip())
    if n_pages < min_pages:
        return text, []
    counts = Counter()
    for p in pages:
        keys = {_norm_key(l) for l in p.splitlines() if 2 <= len(_norm_key(l)) <= 60}
        counts.update(keys)
    repeated = {k for k, c in counts.items() if c >= max(min_pages, ratio * n_pages)}
    removed, out = [], []
    for line in text.splitlines():
        if not PAGE_MARK.match(line) and not PROTECTED.match(line) and _norm_key(line) in repeated:
            removed.append(line.strip())
            continue
        out.append(line)
    return "\n".join(out), sorted(set(removed))


def remove_noise_lines(text: str) -> tuple[str, int]:
    out, n = [], 0
    for line in text.splitlines():
        if SITE_FOOTER.search(line):
            line, k = SITE_FOOTER.subn("", line)
            n += k
            if not line.strip(" |"):
                continue
        s = line.strip()
        if PAGE_MARK.match(s):
            out.append(s)
            continue
        if (PAGE_NUMBER.match(s) and s) or PAGE_OF.match(s) or BROWSER_STAMP.match(s) or s in UI_WORDS \
                or WEB_LINK_LINE.match(s) \
                or s == "Al Albayt University":
            n += 1
            continue
        out.append(line)
    return "\n".join(out), n


def tidy_whitespace(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if line.startswith("|"):
            lines.append(re.sub(r" {2,}", " ", line.rstrip()))
        else:
            lines.append(re.sub(r"[ ]{2,}", " ", line).strip())
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# OCR prints parentheses mirrored around numbers: ")2024/2023/21(" -> "(2024/2023/21)"
MIRRORED_NUMBER = re.compile(r"\)\s*([0-9٠-٩][0-9٠-٩/.\-\s]{0,28}?)\s*\(")
MIRRORED_LETTER = re.compile(r"\)\s*([\u0621-\u064A])\s*\(")


def fix_ocr_artifacts(text: str) -> tuple[str, int]:
    """Only for OCR output. Returns (text, number of fixes)."""
    n = 0
    out = []
    for line in text.splitlines():
        # a single leading "|" is the footnote marker "!" misread, not a Markdown table
        if line.lstrip().startswith("|") and line.count("|") == 1:
            line = "!" + line.lstrip()[1:]
            n += 1
        line, k1 = MIRRORED_NUMBER.subn(r"(\1)", line)
        line, k2 = MIRRORED_LETTER.subn(r"(\1)", line)
        n += k1 + k2
        out.append(line)
    return "\n".join(out), n


def clean(text: str, ocr: bool = False) -> tuple[str, dict]:
    """Return cleaned text and a log of what was removed (for the README statistics)."""
    log = {"chars_before": len(text)}
    text = fix_characters(text)
    if ocr:
        text, log["ocr_fixes"] = fix_ocr_artifacts(text)
    text, repeated = remove_repeated_lines(text)
    text, noise = remove_noise_lines(text)
    text = tidy_whitespace(text)
    log.update(repeated_lines_removed=repeated, noise_lines_removed=noise, chars_after=len(text))
    return text, log


def normalize(text: str) -> str:
    """Search copy: no diacritics, unified alef/yaa/taa marbuta, Western digits, lower-case Latin."""
    text = DIACRITICS.sub("", text)
    text = text.translate(ALEF_FORMS)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.translate(ARABIC_INDIC_DIGITS)
    text = text.replace(TATWEEL, "")
    text = text.lower()
    return re.sub(r"[ \t]+", " ", text).strip()
