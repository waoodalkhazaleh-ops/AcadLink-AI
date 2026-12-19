"""Step 2 — Text extraction.

One extractor per source type. Every extractor returns a list of "blocks" in
reading order. A block is {"type": "text" | "table", "page": n | None, "text": str}
where table text is a Markdown table. Raw output is saved to interim/raw_text/.

PDF text layers in this corpus come in two healthy flavours and two broken ones:
  * direct            — clean logical-order text.
  * direct+ligature_repair — "print to PDF" from a browser/Word: letters are correct but
    stored in *visual* order and lam-alef / Allah ligatures are single glyphs.
    Fixed here at glyph level: ligature glyphs -> placeholders, presentation forms ->
    base letters (NFKC), visual -> logical order (Unicode BiDi), placeholders -> letters.
  * ocr               — glyph substitution or swapped ligatures (unrecoverable): rendered
    at 300 DPI and read with Tesseract (ara+eng); mean word confidence kept per page.
"""
import csv
import io
import json
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

import docx
import pdfplumber
import yaml
from bidi import get_display
from docx.table import Table
from docx.text.paragraph import Paragraph

from . import cache as filecache
from . import config, tools

ARABIC_ANY = re.compile(r"[؀-ۿﭐ-﷿ﹰ-﻿]")
PRESENTATION = re.compile(r"[ﭐ-﷿ﹰ-﻿]")
# Private-use placeholders protect ligatures from being reversed by the BiDi step.
LIGATURE_GLYPHS = {"ﻻ": "", "ﻼ": "", "ﻵ": "", "ﻶ": "",
                   "ﻷ": "", "ﻸ": "", "ﻹ": "", "ﻺ": "",
                   "ﷲ": ""}
LIGATURE_TEXT = {"لا": "", "لآ": "", "لأ": "", "لإ": "", "الله": ""}
PLACEHOLDER_BACK = {v: k for k, v in LIGATURE_TEXT.items()}
MIRROR = str.maketrans("()[]{}", ")(][}{")


# ----------------------------------------------------------------------------- PDF (direct)
def visual_to_logical(line: str) -> str:
    """Convert one visually-ordered PDF line to logical Arabic order."""
    if not ARABIC_ANY.search(line):
        return line
    had_presentation = bool(PRESENTATION.search(line))
    for k, v in LIGATURE_GLYPHS.items():
        line = line.replace(k, v)
    line = unicodedata.normalize("NFKC", line)
    line = get_display(line)
    for k, v in PLACEHOLDER_BACK.items():
        line = line.replace(k, v)
    if had_presentation:          # glyph-based PDFs store brackets already mirrored
        line = line.translate(MIRROR)
    return line


def _protect_ligature_chars(page) -> None:
    """Some PDFs map a ligature glyph to a 2-letter string in one char object."""
    for c in page.chars:
        t = unicodedata.normalize("NFKC", c["text"])
        if t in LIGATURE_TEXT:
            c["text"] = LIGATURE_TEXT[t]


def _table_to_md(rows: list[list[str]]) -> str:
    rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    # RTL tables are stored right-to-left: reverse columns so the first column is the rightmost one.
    if sum(bool(ARABIC_ANY.search(c)) for c in rows[0]) >= 1:
        rows = [list(reversed(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def extract_pdf_direct(path: Path) -> list[dict]:
    blocks = []
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            _protect_ligature_chars(page)
            tables = [t for t in page.find_tables() if len(t.extract()) >= 2 and max(len(r) for r in t.extract()) >= 2]
            items = []
            for t in tables:
                rows = [[visual_to_logical(c or "") for c in row] for row in t.extract()]
                md = _table_to_md(rows)
                if md:
                    items.append((t.bbox[1], {"type": "table", "page": pno, "text": md}))
            bboxes = [t.bbox for t in tables]

            def outside(obj):
                cx, cy = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
                return not any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in bboxes)

            rest = page.filter(outside)
            for line in rest.extract_text_lines(keep_blank_chars=False):
                items.append((line["top"], {"type": "text", "page": pno, "text": visual_to_logical(line["text"])}))
            items.sort(key=lambda x: x[0])
            # merge consecutive text lines into one block per page region
            for _, b in items:
                if blocks and b["type"] == "text" and blocks[-1]["type"] == "text" and blocks[-1]["page"] == pno:
                    blocks[-1]["text"] += "\n" + b["text"]
                else:
                    blocks.append(dict(b))
    return blocks


# ----------------------------------------------------------------------------- PDF (OCR)
# Two Tesseract passes per page (decision documented in README §2):
#   * "ara"      -> the text. Best for Arabic words (no Latin junk such as "Salt!" for "المادة").
#   * "ara+eng"  -> a second reading used ONLY for numbers: its digit recognition is far more
#                   reliable (e.g. 132 read as 112 by "ara" at 60% vs 132 at 96% by "ara+eng").
# For every token containing digits, the two readings at the same position are compared and the
# one with the higher confidence is kept; any disagreement is recorded so the chunk is reviewed.
DIGIT = re.compile(r"[0-9٠-٩]")


def _read_tsv(tsv: Path) -> list[dict]:
    words = []
    with open(tsv, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            t = (row.get("text") or "").strip()
            try:
                conf = float(row["conf"])
            except (TypeError, ValueError):
                continue
            if conf < 0 or not t:
                continue
            words.append({"key": (int(row["block_num"]), int(row["par_num"]), int(row["line_num"])),
                          "box": (int(row["left"]), int(row["top"]), int(row["width"]), int(row["height"])),
                          "text": t, "conf": conf})
    return words


def _iou(a, b) -> float:
    ax2, ay2, bx2, by2 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw, ih = max(0, min(ax2, bx2) - max(a[0], b[0])), max(0, min(ay2, by2) - max(a[1], b[1]))
    inter = iw * ih
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union else 0.0


def _merge_page(ara_tsv: Path, eng_tsv: Path) -> dict:
    words = _read_tsv(ara_tsv)
    numeric_ref = [w for w in _read_tsv(eng_tsv) if DIGIT.search(w["text"])]
    disagreements, low_numbers = [], []
    for w in words:
        if not DIGIT.search(w["text"]):
            continue
        best = max(numeric_ref, key=lambda r: _iou(w["box"], r["box"]), default=None)
        if best is not None and _iou(w["box"], best["box"]) >= 0.5:
            if best["text"] != w["text"]:
                disagreements.append(f"{w['text']}→{best['text']}" if best["conf"] > w["conf"] else f"{best['text']}→{w['text']}")
                if best["conf"] > w["conf"]:
                    w["text"], w["conf"] = best["text"], best["conf"]
        if w["conf"] < 80:
            low_numbers.append(w["text"])
    # rebuild the page text from words: one line per (block, paragraph, line), blank line between blocks
    lines, last_key = [], None
    for w in words:
        key = w["key"]
        if last_key is None or key != last_key:
            if last_key is not None and key[:2] != last_key[:2]:
                lines.append("")
            lines.append(w["text"])
        else:
            lines[-1] += " " + w["text"]
        last_key = key
    confs = [w["conf"] for w in words]
    return {"text": "\n".join(lines), "confidence": round(sum(confs) / len(confs), 1) if confs else 0.0,
            "low_conf_numbers": sorted(set(low_numbers)), "number_disagreements": disagreements}


def extract_pdf_ocr(path: Path, uid: str, use_cache: bool = True) -> tuple[list[dict], dict]:
    cache = config.OCR_CACHE_DIR / uid.replace(":", "__")
    digest = filecache.sha256(path)
    stamp = cache / "source.sha256"
    fresh = use_cache and cache.exists() and any(cache.glob("page_*.ara.tsv")) and \
        stamp.exists() and stamp.read_text().strip() == digest
    if not fresh:
        if cache.exists():
            shutil.rmtree(cache)
        cache.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as tmp:
            tools.run("pdftoppm", ["-r", str(config.OCR_DPI), "-gray", "-png", str(path), str(Path(tmp) / "p")], check=True)
            for i, png in enumerate(sorted(Path(tmp).glob("p-*.png")), start=1):
                for lang, tag in ((config.OCR_TEXT_LANG, "ara"), (config.OCR_NUMBER_LANG, "araeng")):
                    tools.run("tesseract", [str(png), str(cache / f"page_{i:03d}.{tag}"), "-l", lang,
                                            "--psm", "4", "tsv"], check=True)
        stamp.write_text(digest)
    pages = []
    for ara in sorted(cache.glob("page_*.ara.tsv")):
        i = int(ara.name.split("_")[1].split(".")[0])
        pages.append({"page": i, **_merge_page(ara, cache / f"page_{i:03d}.araeng.tsv")})
    (cache / "pages.json").write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    blocks = [{"type": "text", "page": p["page"], "text": p["text"]} for p in pages]
    return blocks, {"page_confidence": {p["page"]: p["confidence"] for p in pages},
                    "low_conf_numbers": {p["page"]: p["low_conf_numbers"] for p in pages},
                    "number_disagreements": {p["page"]: p["number_disagreements"] for p in pages}}


# ----------------------------------------------------------------------------- Word
def _iter_docx_blocks(document):
    body = document.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            yield Paragraph(child, document)
        elif tag == "tbl":
            yield Table(child, document)


def _docx_table_md(table: Table) -> str:
    rows = []
    for r in table.rows:
        cells, last = [], None
        for c in r.cells:                     # merged cells repeat: keep one copy
            if c._tc is last:
                continue
            last = c._tc
            cells.append(c.text.strip())
        rows.append(cells)
    rows = [r for r in rows if any(c for c in r)]          # drop empty form rows
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    if width == 1:                             # single-column "tables" are layout boxes -> plain text
        return "\n".join(r[0] for r in rows if r and r[0])
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width] + ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(x.replace("\n", " ") if x.startswith("|") else x for x in out)


def extract_docx(path: Path) -> list[dict]:
    d = docx.Document(str(path))
    blocks = []
    for item in _iter_docx_blocks(d):
        if isinstance(item, Paragraph):
            t = item.text.strip()
            if not t:
                continue
            style = (item.style.name or "").lower() if item.style is not None else ""
            if style.startswith("heading") or style == "title":
                t = "## " + t
            if blocks and blocks[-1]["type"] == "text":
                blocks[-1]["text"] += "\n" + t
            else:
                blocks.append({"type": "text", "page": None, "text": t})
        else:
            md = _docx_table_md(item)
            if md:
                blocks.append({"type": "table" if md.startswith("|") else "text", "page": None, "text": md})
    return blocks


def extract_doc(path: Path) -> list[dict]:
    """Legacy .doc -> .docx with LibreOffice (keeps tables), then the DOCX extractor."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / ("input" + path.suffix)
        shutil.copy(path, src)
        tools.run("soffice", ["--headless", "--convert-to", "docx", "--outdir", tmp, str(src)], check=True, timeout=180)
        return extract_docx(Path(tmp) / "input.docx")


# ----------------------------------------------------------------------------- Markdown
def extract_markdown(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.index("\n---", 3)
        text = text[end + 4:]
    return [{"type": "text", "page": None, "text": text.strip()}]


# ----------------------------------------------------------------------------- driver
def extract(doc: dict, use_cache: bool = True) -> tuple[list[dict], dict]:
    path = config.DATA_DIR / doc["source_file"]
    method = doc["extraction_method"]
    ocr_info = {"page_confidence": {}, "low_conf_numbers": {}}
    if method != "ocr":                       # OCR has its own per-page cache
        cached = _EXTRACT_CACHE.get(doc["doc_uid"]) if use_cache else None
        digest = filecache.sha256(path)
        if cached and cached["sha256"] == digest and cached["method"] == method:
            return cached["blocks"], ocr_info
    if method == "ocr":
        blocks, ocr_info = extract_pdf_ocr(path, doc["doc_uid"], use_cache)
    elif method in ("direct", "direct+ligature_repair"):
        blocks = extract_pdf_direct(path)
    elif method == "python-docx":
        blocks = extract_docx(path)
    elif method == "libreoffice":
        blocks = extract_doc(path)
    elif method == "markdown":
        blocks = extract_markdown(path)
    else:
        raise ValueError(f"unknown extraction method {method} for {doc['doc_uid']}")
    if method != "ocr":
        _EXTRACT_CACHE.put(doc["doc_uid"], {"sha256": filecache.sha256(path), "method": method, "blocks": blocks})
    return blocks, ocr_info


def blocks_to_text(blocks: list[dict]) -> str:
    out, page = [], None
    for b in blocks:
        if b["page"] is not None and b["page"] != page:
            page = b["page"]
            out.append(f"<<<PAGE {page}>>>")
        out.append(b["text"])
    return "\n\n".join(out)


_EXTRACT_CACHE = None


def main(catalog: list[dict], use_cache: bool = True) -> dict:
    global _EXTRACT_CACHE
    _EXTRACT_CACHE = filecache.JsonCache("extract_cache.json")
    config.RAW_TEXT_DIR.mkdir(parents=True, exist_ok=True)
    results = {}
    for doc in catalog:
        blocks, ocr_info = extract(doc, use_cache)
        uid = doc["doc_uid"]
        (config.RAW_TEXT_DIR / (uid.replace(":", "__") + ".txt")).write_text(blocks_to_text(blocks), encoding="utf-8")
        results[uid] = {"blocks": blocks, **ocr_info}
    _EXTRACT_CACHE.save()
    return results
