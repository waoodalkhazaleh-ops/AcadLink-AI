"""الاتصال بـ Gemini عبر REST. مكان واحد لكل الطلبات، فيسهل تبديل النموذج.

الخصوصية: كل نص يمر على redact() قبل الإرسال. لا نرسل اسم الطالب ولا رقمه الجامعي،
لأن Google قد تستفيد من محتوى الخطة المجانية.
"""
from __future__ import annotations

import json
import logging
import re
import time

import requests

from shared import settings

log = logging.getLogger(__name__)
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

_LONG_NUMBER = re.compile(r"(?<!\d)\+?\d{8,}(?!\d)")           # رقم جامعي أو هاتف. أرقام المواد 6 أو 7 خانات فتبقى
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


NO_TEXT = "لا يوجد نص"
OCR_PROMPT = ("انسخ كل النص الموجود في هذا الملف حرفياً كما هو، بالعربية والإنجليزية، مع الأرقام والتواريخ بالضبط. "
              "الجدول اكتبه سطراً لكل صف والخانات مفصولة بـ | . لا تضف شرحاً ولا مقدمة ولا تلخيصاً. "
              f"إذا لا يوجد أي نص في الملف اكتب فقط: {NO_TEXT}")


class ModelError(Exception):
    """تعطل Gemini أو انتهى حدّه أو رجّع رداً غير مفهوم."""


def redact(text: str, private: tuple[str, ...] = ()) -> str:
    """يحذف من كلام الطالب اسمه وأي رقم طويل أو إيميل."""
    text = _EMAIL.sub("[إيميل]", text.translate(_DIGITS))
    text = _LONG_NUMBER.sub("[رقم]", text)
    for name in sorted((n.strip() for n in private if n), key=len, reverse=True):
        if len(name) >= 3:
            text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[الطالب]", text)
    return text


class Gemini:
    def __init__(self, api_key: str = "", model: str = "", timeout: float = 20, attempts: int = 2):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL
        self.timeout, self.attempts = timeout, attempts

    def json(self, system: str, user: str, schema: dict) -> dict:
        """يطلب رداً بصيغة JSON حسب schema. يرفع ModelError إذا فشل بعد المحاولة الثانية."""
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048,
                                 "responseMimeType": "application/json", "responseSchema": schema},
        }
        problem = ""
        for attempt in range(1, self.attempts + 1):
            try:
                r = requests.post(ENDPOINT.format(model=self.model), json=body, timeout=self.timeout,
                                  headers={"x-goog-api-key": self.api_key})
                if r.status_code == 200:
                    return self._parse(r.json())
                problem = f"HTTP {r.status_code}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break                                    # مفتاح أو اسم نموذج خطأ: الإعادة لا تفيد
            except requests.RequestException as e:
                problem = type(e).__name__                   # بلا تفاصيل الطلب حتى لا يصل المفتاح للسجل
            except (KeyError, IndexError, ValueError):
                problem = "رد غير مفهوم"
            if attempt < self.attempts:
                time.sleep(1.5 * attempt)
        log.error("Gemini (%s): %s", self.model, problem)
        raise ModelError(problem)

    def transcribe(self, mime: str, data: bytes) -> str:
        """OCR: يقرأ النص من صورة أو PDF ممسوح (لملفات رئيسة القسم). يرفع ModelError إذا فشل."""
        import base64
        body = {
            "contents": [{"role": "user", "parts": [
                {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}},
                {"text": OCR_PROMPT}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 8192},
        }
        try:
            r = requests.post(ENDPOINT.format(model=self.model), json=body, timeout=max(self.timeout, 90),
                              headers={"x-goog-api-key": self.api_key})
            if r.status_code != 200:
                raise ModelError(f"HTTP {r.status_code}")
            parts = r.json()["candidates"][0]["content"]["parts"]
        except requests.RequestException as e:
            raise ModelError(type(e).__name__) from None
        except (KeyError, IndexError, ValueError):
            raise ModelError("رد غير مفهوم") from None
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        return "" if text in ("", NO_TEXT) else text

    @staticmethod
    def _parse(payload: dict) -> dict:
        parts = payload["candidates"][0]["content"]["parts"]
        out = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
        if not isinstance(out, dict):
            raise ValueError("المتوقع كائن JSON")
        return out


def connect() -> Gemini | None:
    """Gemini إذا وُجد المفتاح في .env، وإلا None: يعمل النظام بالقواعد المحلية وينقل نص المصدر كما هو."""
    return Gemini() if settings.GEMINI_API_KEY else None
