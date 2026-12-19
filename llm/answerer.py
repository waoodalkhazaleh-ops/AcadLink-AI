"""توليد الجواب: سؤال الطالب ← البحث (وعود) ← الـ LLM ← جواب مستشهد بالمصادر، أو تصعيد لمريم.

الاستخدام (شهد / مريم):
    from llm.answerer import answer
    result = answer("مين رئيسة قسم علم البيانات")

من الـ Terminal (من المجلد الرئيسي للمشروع):
    python -m llm.answerer "مين رئيسة قسم علم البيانات"

شو بترجّع answer() — dict:
    question           السؤال
    answer             نص الجواب للطالب، أو None إذا بدّه تصعيد أو صار خطأ
    sources            المصادر اللي الجواب استشهد فيها بس (للعرض تحت الجواب)
    needs_human        True → السؤال بيروح للـ Agent (طلب لرئيسة القسم)
    escalation_reason  None | "no_retrieval_match" | "model_needs_human" | "unsupported_answer"
    retrieved_sources  كل المصادر اللي رجّعها البحث (لمريم تحطها بالطلب)
    error              None | "empty_question" | "llm_error"
    error_message      رسالة للطالب لما يصير خطأ (أو None)
    model              اسم النموذج اللي جاوب
"""
from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from retrieval.retriever import Retriever          # noqa: E402  (شغل وعود — ما بنعدّل عليه)
from llm.llm_client import LLMError, get_llm       # noqa: E402
from llm.prompt import NEEDS_HUMAN, build_prompt   # noqa: E402

LLM_ERROR_MESSAGE = "صار خطأ مؤقت بالنظام، جرّب تسأل كمان شوي."
EMPTY_MESSAGE = "اكتب سؤالك لو سمحت."

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_CITATION = re.compile(r"\[\s*([0-9٠-٩]+(?:\s*[,،]\s*[0-9٠-٩]+)*)\s*\]")   # [1] أو [1، 3] أو [١]

log = logging.getLogger(__name__)

_retriever: Retriever | None = None
_llm = None


def _get_retriever() -> Retriever:
    global _retriever
    if _retriever is None:
        _retriever = Retriever()          # مرة وحدة بس (مثل ما الدليل بيقول)
    return _retriever


def _get_llm():
    global _llm
    if _llm is None:
        _llm = get_llm()
    return _llm


def extract_citations(text: str) -> list[int]:
    """أرقام المصادر بالجواب بالترتيب وبدون تكرار."""
    nums: list[int] = []
    for group in _CITATION.findall(text):
        for part in re.split(r"[,،]", group):
            n = int(part.strip().translate(_ARABIC_DIGITS))
            if n not in nums:
                nums.append(n)
    return nums


def _result(question: str, **kw) -> dict:
    out = {"question": question, "answer": None, "sources": [], "needs_human": False,
           "escalation_reason": None,
           "retrieved_sources": [], "error": None, "error_message": None, "model": None}
    out.update(kw)
    return out


def answer(question: str, category: str | list[str] | None = None, k: int = 5, llm=None) -> dict:
    """category (اختياري): فئة السؤال من تصنيف مريم، بتنمرّر للبحث كما هي.
    llm (اختياري): للتجربة بنموذج تاني؛ إذا فاضي بنستخدم اللي بملف .env."""
    question = (question or "").strip()
    if not question:
        return _result(question, error="empty_question", error_message=EMPTY_MESSAGE)

    # 1) البحث (وعود)
    pack = _get_retriever().retrieve_for_llm(question, k=k, category=category)
    retrieved = pack["sources"]
    if not pack["has_answer"]:
        # ما في مصادر كافية → ما بنستدعي الـ LLM أصلاً
        return _result(question, needs_human=True, escalation_reason="no_retrieval_match",
                       retrieved_sources=retrieved)

    # 2) الـ LLM
    try:
        model = llm or _get_llm()
        text = model.generate(build_prompt(pack["context"], question)).strip()
    except LLMError as e:
        log.warning("LLM error: %s", e)          # للمطوّرات؛ الطالب بيشوف رسالة بسيطة
        return _result(question, error="llm_error", error_message=LLM_ERROR_MESSAGE,
                       retrieved_sources=retrieved, model=getattr(llm or _llm, "model", None))
    model_name = getattr(model, "model", None)

    # 3) النموذج قال بدّه إنسان
    if NEEDS_HUMAN in text.upper():
        return _result(question, needs_human=True, escalation_reason="model_needs_human",
                       retrieved_sources=retrieved, model=model_name)

    # 4) لازم كل جواب يكون مستشهد بمصادر موجودة فعلاً، غير هيك بنعتبره تخمين
    cited = extract_citations(text)
    valid = {s["n"] for s in retrieved}
    if not cited or any(n not in valid for n in cited):
        return _result(question, needs_human=True, escalation_reason="unsupported_answer",
                       retrieved_sources=retrieved, model=model_name)

    sources = [s for s in retrieved if s["n"] in cited]
    return _result(question, answer=text, sources=sources, retrieved_sources=retrieved, model=model_name)


def _print_result(r: dict) -> None:
    if r["error"]:
        print(f"❌ {r['error_message']}  ({r['error']})")
    elif r["needs_human"]:
        print(f"↪ بدّه تصعيد لرئيسة القسم  (السبب: {r['escalation_reason']})")
    else:
        print(r["answer"])
        print("\nالمصادر:")
        for s in r["sources"]:
            where = s.get("url") or s.get("authority") or "غير محدد"
            print(f"  [{s['n']}] {s['title']} — {where} (آخر تحديث: {s.get('last_updated') or 'غير محدد'})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="[%(name)s] %(message)s")
    args = [a for a in sys.argv[1:] if a != "--json"]
    q = " ".join(args) or "مين رئيسة قسم علم البيانات"
    res = answer(q)
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        _print_result(res)
