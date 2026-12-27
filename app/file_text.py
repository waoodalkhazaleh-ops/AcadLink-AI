"""قراءة النص من ملف بترفعه رئيسة القسم مع المعلومة (PDF أو Word أو نص)، حتى يدخل البحث.

الملف نفسه بينحفظ بقاعدة البيانات، والنص المستخرج بيتقسم لمقاطع زي باقي الوثائق.
"""
from __future__ import annotations

import io
import re
import zipfile
from html import unescape

MAX_FILE = 5 * 1024 * 1024
TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         "txt": "text/plain", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
IMAGES = {"png", "jpg", "jpeg", "webp"}
OCR_TYPES = IMAGES | {"pdf"}          # إذا ما طلع نص منها، بنقرأها بالـ OCR (Gemini)
PART = 900                     # طول المقطع تقريباً (حرف)


class FileError(ValueError):
    """رسالة لرئيسة القسم."""


def kind_of(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in TYPES:
        raise FileError("نوع الملف مش مدعوم. ارفعي PDF أو Word (docx) أو نص (txt) أو صورة (png أو jpg).")
    return ext


def extract(filename: str, data: bytes) -> str:
    """النص الموجود بالملف. فاضي إذا الملف صور بس (مثلاً PDF ممسوح ضوئياً)."""
    ext = kind_of(filename)
    if len(data) > MAX_FILE:
        raise FileError("الملف أكبر من 5 ميغا.")
    if ext in IMAGES:
        return ""                                   # الصور نصها بيتقرأ بالـ OCR
    try:
        if ext == "pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        elif ext == "docx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)
            text = "\n".join("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S)) for p in paragraphs)
            text = unescape(text)
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1256", "ignore")
    except FileError:
        raise
    except Exception as e:
        raise FileError("ما قدرنا نفتح الملف. تأكدي إنه مش تالف أو محمي بكلمة سر.") from e
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def needs_ocr(filename: str, text: str) -> bool:
    """صورة، أو PDF ما طلع منه نص كافي (ممسوح ضوئياً)."""
    return kind_of(filename) in OCR_TYPES and len(text.strip()) < 40


def clean(text: str) -> str:
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def parts(text: str, size: int = PART) -> list[str]:
    """يقسم النص لمقاطع على حدود الأسطر، حتى يلاقي البحث الجزء المطلوب بدل الملف كله."""
    out, current = [], ""
    for line in text.splitlines():
        while len(line) > size:                       # سطر طويل كثير
            out.append(line[:size])
            line = line[size:]
        if current and len(current) + len(line) + 1 > size:
            out.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        out.append(current)
    return out
