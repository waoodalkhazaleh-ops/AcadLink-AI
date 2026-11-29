"""Steps 5 & 6 — Structure-aware chunking and per-chunk metadata.

Rules (sizes in words, see config):
  1. A structural unit (article / section / table) is kept whole when <= CHUNK_HARD_MAX.
  2. Larger units are split: tables by rows (header repeated in every part), text by
     paragraphs/lines, aiming at <= CHUNK_TARGET_MAX, with CHUNK_OVERLAP words of overlap;
     parts after the first are labelled "(تابع)".
  3. Units below CHUNK_MIN are merged with the next unit of the same document
     (or the previous one if last), as long as the result stays <= CHUNK_TARGET_MAX.
  4. Every chunk starts with a context line "[<document title> — <section>]" so it is
     understandable on its own when retrieved.
"""
import re

from . import clean, config


def words(text: str) -> int:
    return len(text.split())


def _split_table(text: str, max_words: int) -> list[str]:
    lines = text.splitlines()
    caption = [l for l in lines if not l.startswith("|")]
    rows = [l for l in lines if l.startswith("|")]
    header = rows[:2] if len(rows) >= 2 and set(rows[1].replace("|", "")) <= {"-"} else rows[:0]
    body = rows[len(header):]
    parts, cur = [], []
    base = words("\n".join(caption + header))
    for r in body:
        if cur and base + words("\n".join(cur + [r])) > max_words:
            parts.append(cur)
            cur = []
        cur.append(r)
    if cur:
        parts.append(cur)
    return ["\n".join(caption + header + p) for p in parts]


def _split_text(text: str, max_words: int, overlap: int) -> list[str]:
    pieces = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(pieces) == 1 or any(words(p) > max_words for p in pieces):
        pieces = [l for l in text.splitlines() if l.strip()]          # fall back to lines
    if any(words(p) > max_words for p in pieces):                    # very long lines: sentences
        out = []
        for p in pieces:
            out += re.split(r"(?<=[.؛!؟])\s+", p) if words(p) > max_words else [p]
        pieces = out
    parts, cur = [], []
    for p in pieces:
        if cur and words("\n".join(cur + [p])) > max_words:
            parts.append("\n".join(cur))
            tail = " ".join("\n".join(cur).split()[-overlap:]) if overlap else ""
            cur = [tail] if tail else []
        cur.append(p)
    if cur:
        parts.append("\n".join(cur))
    return parts


def split_unit(u: dict) -> list[dict]:
    if words(u["text"]) <= config.CHUNK_HARD_MAX:
        return [dict(u, part=0)]
    if u.get("has_table") and sum(l.startswith("|") for l in u["text"].splitlines()) > 3:
        texts = _split_table(u["text"], config.CHUNK_TARGET_MAX)
    else:
        texts = _split_text(u["text"], config.CHUNK_TARGET_MAX, config.CHUNK_OVERLAP)
    return [dict(u, text=t, part=i) for i, t in enumerate(texts)]


def merge_small(units: list[dict]) -> list[dict]:
    out = []
    i = 0
    while i < len(units):
        u = dict(units[i])
        while words(u["text"]) < config.CHUNK_MIN and i + 1 < len(units) and \
                words(u["text"]) + words(units[i + 1]["text"]) <= config.CHUNK_TARGET_MAX and units[i + 1].get("part", 0) == 0:
            nxt = units[i + 1]
            u = _combine(u, nxt)
            i += 1
        out.append(u)
        i += 1
    if len(out) >= 2 and words(out[-1]["text"]) < config.CHUNK_MIN and \
            words(out[-2]["text"]) + words(out[-1]["text"]) <= config.CHUNK_TARGET_MAX:
        last = out.pop()
        out[-1] = _combine(out[-1], last)
    return out


def _combine(a: dict, b: dict) -> dict:
    nums = [x for x in (a.get("article_number"), b.get("article_number")) if x]
    # articles: "المادة (3) + المادة (4)"; other units keep the first label only
    labels = [x for x in (a.get("label"), b.get("label")) if x] if a["kind"] == b["kind"] == "article" else [a.get("label") or b.get("label")]
    head_b = f"{b['heading']}\n" if b.get("heading") and b["kind"] == "section" else ""
    return {**a, "text": a["text"] + "\n\n" + head_b + b["text"], "pages": sorted(set(a["pages"]) | set(b["pages"])),
            "label": " + ".join(dict.fromkeys(labels)) if labels else None,
            "review_note": "؛ ".join(x for x in (a.get("review_note"), b.get("review_note")) if x) or None,
            "article_number": "-".join(dict.fromkeys(nums)) if nums else None,
            "has_table": a.get("has_table") or b.get("has_table")}


def _short(s: str, n: int = 70) -> str:
    s = re.sub(r"\s+", " ", s).strip(" |:-")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def label_of(u: dict, title: str) -> str:
    """Short, human-readable section label used in the context line and section_path."""
    if u["kind"] == "article":
        return f"{u['part_title']} — {u['heading']}" if u.get("part_title") else u["heading"]
    if u["kind"] == "preamble":
        return "العنوان والديباجة"
    if u["heading"]:
        return _short(u["heading"].splitlines()[0])
    if u.get("has_table"):
        rows = [l for l in u["text"].splitlines() if l.startswith("|")]
        if rows:
            cells = [c.strip() for c in rows[0].strip("|").split("|") if c.strip()]
            if len(cells) == 1:                         # merged heading row of the table
                return _short(cells[0])
            return "جدول: " + _short(" | ".join(cells[:3]), 60)
        return "جدول"
    first = next((l for l in u["text"].splitlines() if l.strip()), "نص")
    return _short(first)


def build_chunks(doc: dict, mode: str, units: list[dict], page_conf: dict, low_conf_numbers: dict,
                 number_disagreements: dict | None = None) -> list[dict]:
    number_disagreements = number_disagreements or {}
    title = doc["document_title"]
    for u in units:
        u["label"] = label_of(u, title)
    parts = []
    for u in units:
        parts += split_unit(u)
    parts = merge_small(parts)
    chunks = []
    for idx, p in enumerate(parts):
        label = p["label"] + (" (تابع)" if p.get("part", 0) > 0 else "")
        body = p["text"].strip()
        text = f"[{title} — {label}]\n{body}"
        pages = p["pages"] or []
        confs = [page_conf[str(pg)] if str(pg) in page_conf else page_conf.get(pg) for pg in pages]
        confs = [c for c in confs if c is not None]
        ocr_conf = min(confs) if confs else None
        review_reasons = [p["review_note"]] if p.get("review_note") else []
        if doc["extraction_method"] == "ocr":
            if ocr_conf is not None and ocr_conf < config.OCR_REVIEW_THRESHOLD:
                review_reasons.append(f"ثقة OCR منخفضة ({ocr_conf})")
            body_tokens = set(body.split())
            doubtful = sorted({n for pg in pages for n in low_conf_numbers.get(str(pg), []) if n in body_tokens})
            if doubtful:
                review_reasons.append("أرقام بثقة OCR منخفضة: " + "، ".join(doubtful[:8]))
            disagree = sorted({d for pg in pages for d in number_disagreements.get(str(pg), [])
                               if d.split("→")[-1] in body_tokens})
            if disagree:
                review_reasons.append("قراءتا OCR اختلفتا في أرقام (اعتُمدت الأعلى ثقة): " + "، ".join(disagree[:8]))
            if p.get("has_table") or doc["category"] == "academic_calendar":
                review_reasons.append("جدول مستخرج بـ OCR (البنية قد لا تكون دقيقة)")
        chunks.append({
            "chunk_id": f"{doc['doc_uid']}#{idx:03d}",
            "doc_uid": doc["doc_uid"],
            "document_id": doc["document_id"],
            "source_member": doc["source_member"],
            "document_title": title,
            "category": doc["category"],
            "subcategory": doc.get("subcategory"),
            "section_path": [title, label],
            "article_number": p.get("article_number"),
            "chunk_index": idx,
            "text": text,
            "text_normalized": clean.normalize(text),
            "word_count": words(body),
            "page_start": pages[0] if pages else None,
            "page_end": pages[-1] if pages else None,
            "source_file": doc["source_file"],
            "source_url": doc.get("source_url"),
            "academic_year": doc.get("academic_year"),
            "last_updated": doc.get("last_updated"),
            "verification_status": doc.get("verification_status"),
            "audience": doc.get("audience"),
            "issuing_department": doc.get("issuing_department"),
            "extraction_method": doc["extraction_method"],
            "segmentation_mode": mode,
            "ocr_confidence": ocr_conf,
            "needs_review": bool(review_reasons),
            "review_reasons": review_reasons,
        })
    return chunks
