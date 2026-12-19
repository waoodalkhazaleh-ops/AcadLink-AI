"""تنظيف النص العربي وتوحيده.

نفرّق بين شيئين:
- clean_text(): النص "النظيف" اللي بنعرضه ونحفظه (مسافات موحّدة، بدون تطويل، بدون HTML).
  ما بنغيّر الحروف هون عشان ما نشوّه الأسماء الرسمية.
- normalize_ar(): نسخة "موحّدة" للمقارنة وحساب الـ hash فقط
  (توحيد الهمزات أ/إ/آ→ا، ى→ي، ة→ه، حذف التشكيل).
  مثال: "سهيلة" و"سهيله" بيصيروا نفس الشي عند المقارنة.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

from bs4 import BeautifulSoup

_TASHKEEL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_ZERO_WIDTH = re.compile(r"[​-‏‪-‮⁦-⁩﻿]")
_SPACES = re.compile(r"\s+")


def clean_text(value: str | None) -> str | None:
    """نص نظيف للعرض. يرجّع None إذا النص فاضي (ما بنخترع قيمة)."""
    if value is None:
        return None
    if "<" in value and ">" in value:
        value = BeautifulSoup(value, "lxml").get_text(" ")
    value = unicodedata.normalize("NFC", value)
    value = value.replace("\xa0", " ").replace(_TATWEEL, "")
    value = _ZERO_WIDTH.sub("", value)
    value = _SPACES.sub(" ", value).strip()
    return value or None


def normalize_ar(value: str | None) -> str:
    """نسخة موحّدة للمقارنة فقط (لا تُعرض)."""
    value = clean_text(value) or ""
    value = _TASHKEEL.sub("", value)
    value = re.sub("[إأآٱ]", "ا", value)
    value = value.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    value = re.sub(r"^(د|أ\.?د|ا\.?د|م)\.\s*", "", value)  # حذف اللقب "د." من بداية الاسم
    return value.lower().strip()


def strip_title(name: str | None) -> str | None:
    """حذف "د." و"أ.د." من بداية الاسم مع إبقاء باقي الاسم كما هو."""
    if not name:
        return name
    return re.sub(r"^\s*(أ\.\s*د|ا\.\s*د|د|م)\.\s*", "", name).strip() or None


def content_hash(data) -> str:
    """SHA-256 لمحتوى سجل (dict) أو نص، بعد التوحيد، حتى ما يتغير الـ hash بسبب مسافة."""
    if isinstance(data, (dict, list)):
        def norm(x):
            if isinstance(x, dict):
                return {k: norm(v) for k, v in sorted(x.items())}
            if isinstance(x, list):
                return [norm(v) for v in x]
            if isinstance(x, str):
                return normalize_ar(x)
            return x
        payload = json.dumps(norm(data), ensure_ascii=False, sort_keys=True)
    else:
        payload = normalize_ar(str(data))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def page_text_hash(html: str) -> str:
    """hash لنص الصفحة الظاهر (بدون سكربتات) — يكشف تغيّر المحتوى وليس تغيّر الكود."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return content_hash(soup.get_text(" "))


def slugify_en(value: str, max_len: int = 60) -> str:
    """اسم ملف إنجليزي آمن (حروف وأرقام و _ فقط)."""
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return value[:max_len].strip("_") or "file"
