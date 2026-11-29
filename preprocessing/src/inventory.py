"""Step 0 — Inventory & initial assessment.

Walks data_collection/, links every file to its sources.json record, classifies
it (knowledge / structured / excluded), and measures PDF text-layer quality to
decide the extraction method (direct / ocr / hybrid).
"""
import json
import re
from pathlib import Path

from . import cache, config, tools

ARABIC = re.compile(r"[؀-ۿ]")
PRESENTATION_FORMS = re.compile(r"[ﭐ-﷿ﹰ-﻿]")
ARABIC_WORD = re.compile(r"[؀-ۿ]{2,}")
# Very common Arabic function / domain words; a healthy text layer contains many of them.
COMMON_WORDS = {"في", "من", "على", "إلى", "أن", "عن", "التي", "الذي", "أو", "مع", "هذه", "هذا",
                "الجامعة", "المادة", "الطالب", "الطلبة", "القسم", "التعليمات", "الكلية", "مجلس", "يتم"}


def load_sources(member_dir: Path) -> dict:
    """Return {path relative to member_dir: record} for every sources.json under the member."""
    index = {}
    for sj in member_dir.rglob("sources.json"):
        records = json.loads(sj.read_text(encoding="utf-8"))
        base = sj.parent
        for r in records:
            if r.get("file_path"):                       # waood/university_regulations
                rel = (base / r["file_path"]).relative_to(member_dir).as_posix()
                index[str(rel)] = (r, sj)
            elif r.get("supported_files"):               # waood/department_information (web pages)
                for f in r["supported_files"]:
                    rel = (base / f).relative_to(member_dir).as_posix()
                    index.setdefault(rel, [])
                    if isinstance(index[rel], list):
                        index[rel].append((r, sj))
            elif r.get("file_name"):                     # Mariam / haala / shahd
                hits = list(base.rglob(r["file_name"]))
                key = hits[0].relative_to(member_dir).as_posix() if hits else f"__missing__/{r['file_name']}"
                index[key] = (r, sj)
    return index


def pdf_text_quality(path: Path, max_pages: int = 3) -> dict:
    """Measure the PDF text layer on the first pages.

    common_ratio = share of Arabic words that are very common words. Real Arabic
    prose scores ~0.10-0.30; a corrupted layer (wrong glyph mapping) scores ~0.
    """
    info = tools.run("pdfinfo", [str(path)]).stdout
    pages = int(re.search(r"Pages:\s+(\d+)", info).group(1)) if "Pages:" in info else 0
    txt = tools.run("pdftotext", ["-enc", "UTF-8", "-l", str(max_pages), "-layout", str(path), "-"]).stdout
    words = ARABIC_WORD.findall(txt)
    common = sum(w in COMMON_WORDS for w in words)
    sample_pages = min(pages, max_pages) or 1
    return {
        "pages": pages,
        "chars_per_page": round(len(txt.strip()) / sample_pages),
        "arabic_chars": len(ARABIC.findall(txt)),
        "presentation_form_chars": len(PRESENTATION_FORMS.findall(txt)),
        "arabic_words": len(words),
        "common_word_ratio": round(common / len(words), 3) if words else 0.0,
        "latin_ratio": round(len(re.findall(r"[A-Za-z]", txt)) / max(1, len(re.findall(r"[A-Za-z؀-ۿ]", txt))), 3),
    }


# Lam-alef / "Allah" ligatures that browsers and Word decompose in the wrong order
# when printing Arabic to PDF (e.g. "الامير" -> "االمير", "عبدالله" -> "عبدهللا").
LIGATURE_ARTIFACTS = re.compile(r"(?:^|\s)ا(?:ال|أل|إل|آل)|هللا|(?:^|\s)يف(?:\s|$)|(?:^|\s)امل")


def ligature_artifacts(path: Path, max_pages: int = 3) -> int:
    txt = tools.run("pdftotext", ["-enc", "UTF-8", "-l", str(max_pages), str(path), "-"]).stdout
    return len(LIGATURE_ARTIFACTS.findall(txt))


def decide_pdf_method(q: dict, recorded_quality: str | None) -> tuple[str, str]:
    """Return (method, evidence).

    Priority: the collector's manual assessment in sources.json, then measured signals.
    """
    if recorded_quality == "severe_corruption":
        return "ocr", "sources.json: severe_corruption (glyph substitution)"
    if recorded_quality == "partial_corruption":
        return "ocr", "sources.json: partial_corruption (swapped ligatures)"
    if q["chars_per_page"] < 80:
        return "ocr", "no text layer (image-only pages)"
    if q["arabic_chars"] and q["presentation_form_chars"] / q["arabic_chars"] > 0.05:
        return "ocr", "letters dropped (presentation-form glyphs)"
    # Browser/Word "print to PDF" signature: correct letters, only lam-alef order broken.
    # Checked before the common-word ratio because tables/English-heavy pages score low on it.
    if q.get("ligature_artifacts", 0) > 0:
        return "direct+ligature_repair", f"{q['ligature_artifacts']} lam-alef artifacts in first pages"
    if q["latin_ratio"] > 0.5:
        return "direct", "mostly English text layer, readable"
    if q["arabic_words"] >= 30 and q["common_word_ratio"] < 0.05:
        return "ocr", "corrupted glyph mapping (low common-word ratio)"
    return "direct", "clean text layer"


def classify(member: str, rel: str) -> tuple[str, str]:
    name = Path(rel).name
    if any(p in rel for p in config.QUESTION_PATTERNS):
        return "excluded", "ملف أسئلة — خارج نطاق المهمة"
    if name in config.DOC_FILES:
        return "documentation", "ملف توثيق (ليس محتوى معرفة)"
    if "evidence/" in rel:
        return "excluded", "صورة إثبات للمصدر — لا تُفهرس"
    if f"{member}/{rel}" in config.EXCLUDED_STRUCTURED:
        return "excluded", "معرفة مُهيكلة مسبقًا (ملخصات) — مستبعدة حسب README صاحبتها (القرار 1)"
    return "knowledge", ""


def run(use_cache: bool = True) -> list[dict]:
    rows = []
    metrics_cache = cache.JsonCache("pdf_metrics_cache.json")
    for member in config.MEMBERS:
        mdir = config.DATA_DIR / member
        src = load_sources(mdir)
        seen_keys = set()
        for f in sorted(p for p in mdir.rglob("*") if p.is_file()
                        and p.name.lower() not in config.IGNORED_FILES and not p.name.startswith(config.IGNORED_PREFIXES)):
            rel = f.relative_to(mdir).as_posix()   # forward slashes on every OS
            kind, reason = classify(member, rel)
            entry = src.get(rel)
            recs = entry if isinstance(entry, list) else ([entry] if entry else [])
            seen_keys.add(rel)
            row = {
                "member": member, "path": f"{member}/{rel}", "type": f.suffix.lstrip(".").lower(),
                "size_bytes": f.stat().st_size, "class": kind, "reason": reason,
                "document_ids": [r[0]["document_id"] for r in recs],
                "verification_status": sorted({r[0].get("verification_status") for r in recs}) or None,
            }
            if kind == "knowledge" and not recs:
                row["issue"] = "ملف بلا سجل في sources.json"
            if any(r[0].get("verification_status") in config.EXCLUDED_STATUSES for r in recs):
                row["class"], row["reason"] = "excluded", "حالة Outdated/Rejected"
            if row["type"] == "pdf" and row["class"] == "knowledge":
                digest = cache.sha256(f)
                q = metrics_cache.get(digest) if use_cache else None
                if q is None:                      # needs Poppler only when the file is new / changed
                    q = pdf_text_quality(f)
                    q["ligature_artifacts"] = ligature_artifacts(f)
                    metrics_cache.put(digest, q)
                recorded = recs[0][0].get("text_extraction_quality") if recs else None
                method, evidence = decide_pdf_method(q, recorded)
                row.update(q, extraction_method=method, method_evidence=evidence)
            elif row["class"] in ("knowledge",):
                row["extraction_method"] = {"doc": "libreoffice", "docx": "python-docx", "md": "markdown"}.get(row["type"], "unknown")
            elif row["class"] == "structured":
                row["extraction_method"] = "structured_load"
            rows.append(row)
        for k, v in src.items():
            if k.startswith("__missing__"):
                rows.append({"member": member, "path": f"{member}/{k}", "class": "missing",
                             "document_ids": [v[0]["document_id"]], "issue": "سجل بلا ملف"})
    metrics_cache.save()
    return rows


CLASS_AR = {"knowledge": "قاعدة معرفة", "structured": "معرفة مُهيكلة مسبقًا", "excluded": "مستبعد",
            "documentation": "ملف توثيق", "missing": "سجل بلا ملف"}


def write_report(rows: list[dict]) -> str:
    from collections import Counter, defaultdict
    lines = ["# تقرير الجرد — الخطوة 0 | Inventory Report", "",
             "> مولَّد تلقائيًا بواسطة `src/inventory.py`. لا تعدّله يدويًا؛ أعد تشغيل الـ pipeline.", ""]
    lines += ["## 1. ملخص لكل عضوة", "",
              "| العضوة | كل الملفات | قاعدة معرفة | مُهيكلة | مستبعد | توثيق | صفحات PDF (معرفة) |", "|---|---|---|---|---|---|---|"]
    by_m = defaultdict(list)
    for r in rows:
        by_m[r["member"]].append(r)
    tot = Counter()
    for m, rs in by_m.items():
        c = Counter(r["class"] for r in rs)
        pages = sum(r.get("pages", 0) for r in rs if r["class"] == "knowledge")
        tot.update(c); tot["pages"] += pages; tot["all"] += len(rs)
        lines.append(f"| {m} | {len(rs)} | {c['knowledge']} | {c['structured']} | {c['excluded']} | {c['documentation']} | {pages} |")
    lines.append(f"| **المجموع** | **{tot['all']}** | **{tot['knowledge']}** | **{tot['structured']}** | **{tot['excluded']}** | **{tot['documentation']}** | **{tot['pages']}** |")
    lines += ["", "## 2. طريقة الاستخراج لكل وثيقة معرفة", "",
              "| العضوة | الملف | النوع | `document_id` | الحالة | الطريقة | الدليل |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["class"] == "knowledge":
            lines.append(f"| {r['member']} | `{Path(r['path']).name}` | {r['type']} | {', '.join(r['document_ids'])} | "
                         f"{', '.join(r['verification_status'] or [])} | `{r.get('extraction_method')}` | {r.get('method_evidence', '')} |")
    m = Counter(r.get("extraction_method") for r in rows if r["class"] == "knowledge")
    lines += ["", "**توزيع الطرق:** " + "، ".join(f"`{k}`: {v}" for k, v in sorted(m.items())), ""]
    lines += ["## 3. الملفات المستبعدة والمُهيكلة", "", "| الملف | التصنيف | السبب |", "|---|---|---|"]
    for r in rows:
        if r["class"] in ("excluded", "structured", "missing"):
            lines.append(f"| `{r['path']}` | {CLASS_AR[r['class']]} | {r.get('reason') or r.get('issue', '')} |")
    issues = [r for r in rows if r.get("issue")]
    lines += ["", "## 4. مشاكل الربط مع sources.json", ""]
    lines += [f"- `{r['path']}`: {r['issue']}" for r in issues] or ["- لا توجد: كل ملف معرفة له سجل، وكل سجل له ملف، و`file_name` يطابق الاسم الحقيقي."]
    lines += ["", "## 5. مقاييس طبقة النص في ملفات PDF", "",
              "| الملف | صفحات | حرف/صفحة | كلمات عربية | نسبة الكلمات الشائعة | نسبة اللاتيني | أخطاء لام-ألف | presentation forms |",
              "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["type"] == "pdf" and r["class"] == "knowledge":
            lines.append(f"| `{Path(r['path']).name}` | {r['pages']} | {r['chars_per_page']} | {r['arabic_words']} | {r['common_word_ratio']} | "
                         f"{r['latin_ratio']} | {r['ligature_artifacts']} | {r['presentation_form_chars']} |")
    return "\n".join(lines) + "\n"


def main(use_cache: bool = True):
    rows = run(use_cache)
    config.INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.INTERIM_DIR / "inventory.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (config.REPORTS_DIR / "inventory_report.md").write_text(write_report(rows), encoding="utf-8")
    return rows


if __name__ == "__main__":
    print(len(main()), "files")
