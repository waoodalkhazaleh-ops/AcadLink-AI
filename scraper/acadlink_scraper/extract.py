"""استخراج النص من الملفات (للـ RAG): PDF، DOCX، MD، TXT، CSV، JSON.
- .doc (Word القديم) لا يُقرأ بدون برامج إضافية → نرجع ملاحظة "حوّليه لـ docx/PDF".
- PDF ممسوح ضوئياً (صور) → ملاحظة "يحتاج OCR".
"""
from __future__ import annotations

import io
import unicodedata
import re
import zipfile
from pathlib import Path

from .text import clean_text

import logging
logging.getLogger("pypdf").setLevel(logging.ERROR)   # تحذيرات pypdf عن ملفات PDF فيها عيوب بسيطة — مش مهمة


def _pdf(data: bytes) -> tuple[str | None, str | None]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, "pypdf غير مثبّت"
    try:
        r = PdfReader(io.BytesIO(data))
        t = "\n".join((p.extract_text() or "") for p in r.pages)
    except Exception as e:  # noqa: BLE001
        return None, f"تعذّر قراءة PDF: {e}"
    t = _tidy(t)
    if not t or len(t) < 50:
        return None, "PDF على الأغلب صور ممسوحة — يحتاج OCR"
    return t, None


def _docx(data: bytes) -> tuple[str | None, str | None]:
    """DOCX = ملف zip فيه word/document.xml — نقرأ الفقرات بدون مكتبات إضافية."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except Exception as e:  # noqa: BLE001
        return None, f"تعذّر قراءة DOCX: {e}"
    paras = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        runs = re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S)
        line = "".join(runs)
        line = (line.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", '"').replace("&apos;", "'"))
        if line.strip():
            paras.append(line)
    t = _tidy("\n".join(paras))
    return (t, None) if t else (None, "DOCX بدون نص")


def _tidy(t: str) -> str | None:
    # NFKC يحوّل "أشكال العرض" العربية اللي بتطلع من PDF (ﺒﺎﻋﺔ) لحروف عادية (باعة) — ضروري للبحث
    t = unicodedata.normalize("NFKC", t or "")
    # بعض ملفات PDF فيها حروف فارسية بدل العربية: ی→ي ، ھ→ه ، ک→ك
    t = t.translate(str.maketrans({"\u06cc": "ي", "\u06be": "ه", "\u06a9": "ك", "\u0640": ""}))
    lines = [clean_text(x) for x in t.splitlines()]
    out = "\n".join(x for x in lines if x)
    return out or None


class TextCache:
    """نصوص جاهزة لملفات صعبة (.doc قديمة، PDF ممسوح) — data/text_cache/
    index.json: {sha256: {source_path, method, quality, ...}} و <sha256>.txt
    يُبنى مرة وحدة (بـ LibreOffice و Tesseract) ويُحفظ في المشروع، فيشتغل على أي جهاز."""

    def __init__(self, folder: Path | None):
        self.folder = folder
        self.index = {}
        if folder and (folder / "index.json").exists():
            import json
            self.index = json.loads((folder / "index.json").read_text(encoding="utf-8"))

    def get(self, path: Path) -> tuple[str | None, dict | None]:
        if not self.index or not path.exists():
            return None, None
        import hashlib
        return self.by_sha(hashlib.sha256(path.read_bytes()).hexdigest())

    def by_sha(self, sha: str | None) -> tuple[str | None, dict | None]:
        meta = self.index.get(sha or "")
        if not meta:
            return None, None
        t = (self.folder / f"{sha}.txt")
        return (t.read_text(encoding="utf-8") if t.exists() else None), meta

    def put(self, sha: str | None, text: str, method: str | None, quality: str | None, source_path: str) -> None:
        """يحفظ نص ملف منزّل: الملف نفسه لا يُرفع ولا يبقى على السيرفر بعد إعادة التشغيل، ونصه يلزم للبناء التالي."""
        if not self.folder or not sha or self.by_sha(sha)[0]:
            return
        import datetime as dt
        import json
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / f"{sha}.txt").write_text(text, encoding="utf-8")
        self.index[sha] = {"source_path": source_path, "method": method, "quality": quality, "chars": len(text),
                           "created": dt.date.today().isoformat(), "note": None}
        (self.folder / "index.json").write_text(json.dumps(self.index, ensure_ascii=False, indent=1), encoding="utf-8")


def convert_doc_with_libreoffice(path: Path) -> tuple[str | None, str | None]:
    """إذا LibreOffice مثبّت على الجهاز: حوّل .doc → .docx واقرأه."""
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None, None
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run([exe, "--headless", "--convert-to", "docx", "--outdir", tmp, str(path)],
                           capture_output=True, timeout=120, check=False)
        except Exception:  # noqa: BLE001
            return None, None
        out = Path(tmp) / (path.stem + ".docx")
        return _docx(out.read_bytes()) if out.exists() else (None, None)


def extract_with_fallbacks(path: Path, cache: "TextCache | None" = None) -> tuple[str | None, dict]:
    """يرجع (النص، info) — info فيها: status, method, quality, note.
    status: ok | from_cache | needs_conversion | needs_ocr | missing_file | unsupported | error"""
    if not path.exists():
        return None, {"status": "missing_file", "method": None, "quality": None, "note": f"الملف غير موجود: {path.name}"}
    # النص الجاهز بالـ cache أولاً: هو قرار مقصود (تحويل .doc، أو OCR لـ PDF نصه المضمّن مشوّه)
    if cache:
        t, meta = cache.get(path)
        if t:
            return t, {"status": "from_cache", "method": meta.get("method"), "quality": meta.get("quality"),
                       "note": meta.get("note")}
    text, why = extract_file(path)
    if text:
        return text, {"status": "ok", "method": f"direct_{path.suffix.lower().lstrip('.')}", "quality": "good", "note": None}
    if path.suffix.lower() == ".doc":
        t, _ = convert_doc_with_libreoffice(path)
        if t:
            return t, {"status": "ok", "method": "libreoffice_doc_to_docx", "quality": "good", "note": None}
        return None, {"status": "needs_conversion", "method": None, "quality": None, "note": why}
    if why and "OCR" in why:
        return None, {"status": "needs_ocr", "method": None, "quality": None, "note": why}
    return None, {"status": "unsupported" if why and "غير مدعومة" in why else "error", "method": None,
                  "quality": None, "note": why}


def extract_file(path: Path) -> tuple[str | None, str | None]:
    """(النص، ملاحظة). الملاحظة تشرح ليش ما في نص."""
    if not path.exists():
        return None, f"الملف غير موجود: {path.name}"
    ext = path.suffix.lower()
    data = path.read_bytes()
    if ext == ".pdf":
        return _pdf(data)
    if ext == ".docx":
        return _docx(data)
    if ext in (".md", ".txt", ".csv"):
        return _tidy(data.decode("utf-8-sig", "ignore")), None
    if ext == ".json":
        return _tidy(data.decode("utf-8-sig", "ignore")), None
    if ext == ".doc":
        return None, "صيغة Word قديمة (.doc) — حوّليها لـ DOCX أو PDF حتى يُقرأ نصها"
    if ext in (".jpg", ".jpeg", ".png"):
        return None, "صورة — تحتاج OCR"
    return None, f"صيغة غير مدعومة للنص: {ext}"
