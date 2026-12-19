"""الاتصال بالنموذج (LLM).

الإعدادات من ملف llm/.env (انسخي .env.example وسمّيه .env) أو من متغيرات البيئة:
    LLM_PROVIDER    gemini (الافتراضي) | fake (نموذج وهمي للتجربة بدون مفتاح)
    GEMINI_API_KEY  المفتاح من Google AI Studio — لا يترفع على GitHub أبداً
    LLM_MODEL       اسم الموديل، مثلاً gemini-3.5-flash-lite

تغيير النموذج = تغيير LLM_MODEL بملف .env بس، بدون أي تعديل بالكود.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MODEL = "gemini-3.5-flash-lite"   # حدّه المجاني 500 طلب باليوم
RETRY_CODES = {429, 500, 502, 503, 504}   # ضغط أو مشكلة مؤقتة عند Google → بنعيد المحاولة
MAX_RETRIES = 2                            # يعني 3 محاولات بالمجموع
TIMEOUT_SECONDS = 45                       # إذا Gemini ما ردّ خلال هالوقت → خطأ، بدل ما يعلق


class LLMError(RuntimeError):
    """أي مشكلة بالاتصال بالنموذج (مفتاح غلط، انقطاع نت، تجاوز الحد المجاني...)."""


def load_env() -> None:
    """بيقرأ llm/.env ثم .env بالمجلد الرئيسي (إذا موجودين). المتغيرات الموجودة أصلاً ما بتتغير."""
    for p in (HERE / ".env", HERE.parent / ".env"):
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


class GeminiLLM:
    def __init__(self, api_key: str, model: str):
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:
            raise LLMError("مكتبة google-genai مش منزّلة. شغّلي: pip install -r llm/requirements.txt") from e
        self._types = types
        # timeout: حد أقصى للانتظار. attempts=1: نلغي إعادة المحاولة الداخلية بالمكتبة،
        # عشان إعادة المحاولة تكون من عندنا بس وبوقت محدود.
        http = types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000,
                                 retry_options=types.HttpRetryOptions(attempts=1))
        self.client = genai.Client(api_key=api_key, http_options=http)
        self.model = model

    def generate(self, prompt: str) -> str:
        from google.genai import errors
        config = self._types.GenerateContentConfig(temperature=0)   # 0 = أقل تأليف ممكن
        for attempt in range(MAX_RETRIES + 1):
            try:
                resp = self.client.models.generate_content(model=self.model, contents=prompt, config=config)
                text = (resp.text or "").strip()
                if not text:
                    raise LLMError("النموذج رجّع جواب فاضي (ممكن انحجب من فلتر الأمان)")
                return text
            except errors.APIError as e:
                daily_limit = "PerDay" in str(e)                         # خلص الحد اليومي → ما في فايدة نعيد
                if daily_limit:
                    raise LLMError("خلص الحد اليومي المجاني لهالموديل (بيرجع يتصفّر تقريباً 11 الصبح بتوقيت الأردن)") from e
                if getattr(e, "code", None) in RETRY_CODES and attempt < MAX_RETRIES:
                    time.sleep(5 * (attempt + 1))                    # 5 ثم 10 ثواني
                    continue
                raise LLMError(f"خطأ من Gemini ({getattr(e, 'code', '?')}): {e}") from e
            except LLMError:
                raise
            except Exception as e:                                   # انقطاع نت، تجاوز الوقت، وغيره
                if "timeout" in type(e).__name__.lower() or "timed out" in str(e).lower():
                    raise LLMError(f"Gemini ما ردّ خلال {TIMEOUT_SECONDS} ثانية") from e
                raise LLMError(f"ما قدرنا نتصل بـ Gemini: {e}") from e
        raise LLMError("فشلت كل المحاولات")


class FakeLLM:
    """نموذج وهمي: بيرجّع جواب ثابت مستشهد بـ [1]. لشهد ومريم يجرّبوا الواجهة بدون مفتاح."""
    model = "fake"

    def generate(self, prompt: str) -> str:
        return "هاد جواب تجريبي من النموذج الوهمي (مش جواب حقيقي) [1]."


def get_llm():
    load_env()
    provider = os.environ.get("LLM_PROVIDER", "gemini").strip().lower()
    if provider == "fake":
        return FakeLLM()
    if provider != "gemini":
        raise LLMError(f"LLM_PROVIDER غير معروف: {provider}")
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise LLMError("ما في GEMINI_API_KEY. حطيه بملف llm/.env (شوفي llm/README.md)")
    return GeminiLLM(key, os.environ.get("LLM_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL)
