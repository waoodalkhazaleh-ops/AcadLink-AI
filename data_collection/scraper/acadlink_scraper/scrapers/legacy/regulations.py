"""الأنظمة والتعليمات الجامعية — منظومة الجامعة التشريعية (دائرة الشؤون القانونية).

صفحة /AR/Departments/legalaffairs/Pages/legislative.aspx مقسومة لأقسام، وكل قسم صفحة فيها
"مكتبة ملفات" SharePoint (مثلاً Students.aspx = تعليمات الطلبة). قائمة الملفات تُرسم بـ JavaScript
من متغير داخل الصفحة:   var WPQ2ListData = { "Row": [ {FileLeafRef, FileRef, UniqueId, ID...}, ... ] }
نقرأ هذا المتغير مباشرة (بدون متصفح)، ننزّل كل ملف PDF، ونستخرج نصه إن أمكن (pypdf).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import PurePosixPath
from urllib.parse import quote, urljoin

from ...text import clean_text, normalize_ar, slugify_en
from ..common import Context

log = logging.getLogger(__name__)
DATASET = "regulations"
_LISTDATA = re.compile(r"var\s+WPQ\d+ListData\s*=\s*")


def parse_list_data(html: str) -> list[dict]:
    """كل الصفوف من كل WPQ*ListData في الصفحة."""
    rows = []
    for m in _LISTDATA.finditer(html):
        try:
            obj, _ = json.JSONDecoder().raw_decode(html, m.end())
        except json.JSONDecodeError as e:
            log.warning("ListData غير قابل للقراءة: %s", e)
            continue
        for r in obj.get("Row") or []:
            if str(r.get("FSObjType", "0")) == "1":   # مجلد وليس ملف
                continue
            name = r.get("FileLeafRef")
            if not name:
                continue
            rows.append({"item_id": str(r.get("ID")) if r.get("ID") is not None else None,
                         "unique_id": (r.get("UniqueId") or "").strip("{}") or None,
                         "file_name_original": name, "file_ref": r.get("FileRef"),
                         "file_type": r.get("File_x0020_Type") or PurePosixPath(name).suffix.lstrip(".")})
    return rows


def title_from_filename(name: str) -> str:
    return clean_text(re.sub(r"\.(pdf|docx?|xlsx?)$", "", name, flags=re.I)) or name


def extract_pdf_text(content: bytes) -> tuple[str | None, str | None]:
    """(النص، ملاحظة). إذا PDF ممسوح ضوئياً (صور) يرجع ملاحظة بدل نص."""
    try:
        from io import BytesIO

        from pypdf import PdfReader
    except ImportError:
        return None, "pypdf غير مثبّت — لم يُستخرج النص"
    try:
        reader = PdfReader(BytesIO(content))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
        text = clean_text(text)
        if not text or len(text) < 50:
            return None, "الملف على الأغلب صور ممسوحة (يحتاج OCR) — لا يوجد نص قابل للاستخراج"
        return text, None
    except Exception as e:  # noqa: BLE001
        return None, f"تعذّر قراءة PDF: {e}"


def wanted(title: str, section: dict) -> bool:
    inc = section.get("include_keywords")
    exc = section.get("exclude_keywords") or []
    t = normalize_ar(title)
    if any(normalize_ar(k) in t for k in exc):
        return False
    return True if not inc else any(normalize_ar(k) in t for k in inc)


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    base = ctx.cfg["sites"]["main"].rstrip("/") + "/"
    texts_dir = ctx.store.dir / "documents" / "text"
    texts_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for section in ctx.cfg["legacy"]["regulation_sections"]:
        url = section["url"]
        try:
            rows = parse_list_data(ctx.get_html(DATASET, url, f"legal_{section['name']}"))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not rows:
            ctx.fail(DATASET, url, "لم أجد قائمة الملفات (WPQ…ListData) في الصفحة — ربما تغيّر التصميم")
            continue
        for r in rows:
            title = title_from_filename(r["file_name_original"])
            if not wanted(title, section):
                continue
            file_url = urljoin(base, quote(r["file_ref"] or "", safe="/()"))
            data = {**r, "section": section["label"], "title": title, "file_url": file_url,
                    "sha256": None, "text_file": None, "text_chars": None}
            notes = None
            file_name = None
            if src.get("download_files", True):
                try:
                    resp = ctx.session.get(file_url, expect_html=False)
                    ext = PurePosixPath(r["file_name_original"]).suffix.lower() or ".pdf"
                    file_name = f"regulation_{section['name']}_{r['item_id'] or slugify_en(title, 30)}{ext}"
                    ctx.store.save_document(resp.content, file_name)
                    data["sha256"] = hashlib.sha256(resp.content).hexdigest()
                    if ext == ".pdf" and src.get("extract_text", True):
                        text, note = extract_pdf_text(resp.content)
                        if text:
                            tf = texts_dir / (file_name.rsplit(".", 1)[0] + ".txt")
                            tf.write_text(text, encoding="utf-8")
                            data["text_file"] = f"documents/text/{tf.name}"
                            data["text_chars"] = len(text)
                        notes = note
                except Exception as e:  # noqa: BLE001
                    ctx.fail(DATASET, file_url, f"تعذّر تنزيل الملف: {e}")
                    notes = "لم يُنزّل الملف"
            # المفتاح: رقم العنصر في المكتبة (ثابت) — إذا تغيّر محتوى الملف يتغيّر sha256 → "معدّل"
            records.append(ctx.record(DATASET, record_key=f"{section['name']}-{r['item_id'] or normalize_ar(title)}",
                                      title=title, source_url=file_url, file_name=file_name, data=data, notes=notes))
    return records
