"""نقطة الربط الوحيدة بين الواجهة / الـ API وبين الذكاء الاصطناعي.

    from integration.engine import ask
    result = ask(user_id, "مين رئيسة قسم علم البيانات؟")
    result["answer"]      # النص اللي بينعرض للطالب (مع المصادر)
    result["escalated"]   # True إذا السؤال انحوّل لرئيسة القسم
    result["request_id"]  # رقم الطلب بقاعدة البيانات (إذا انحوّل)

السلسلة: الطالب ← Agent (مريم) ← البحث BM25 (وعود) ← مولّد الجواب ← قاعدة البيانات (شهد).
مولّد الجواب حالياً ExtractiveGenerator (بينسخ جمل من المصادر بس، فما بيخترع).
لما يجهز الـ LLM (هالة)، بيتبدّل سطر واحد: make_generator() تحت.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "agent", ROOT / "database"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import db_manager as db  # noqa: E402
from agentic import AcademicAgent, InquiryStore  # noqa: E402
from agentic.baselines import ExtractiveGenerator, KeywordAnalyzer  # noqa: E402
from agentic.schemas import Action  # noqa: E402

from retrieval.agent_adapter import AgentRetriever  # noqa: E402

AGENT_DB = ROOT / "agent" / "inquiries.db"          # سجل قرارات الـ Agent (مستثنى من git)

STATUS_AR = {"new": "جديد", "in_review": "قيد المراجعة", "answered": "تم الرد"}


@lru_cache(maxsize=1)
def _retriever() -> AgentRetriever:
    """الفهرس بيتحمّل مرة وحدة بس (أقل من ثانية)."""
    return AgentRetriever()


def make_generator():
    """هون بتربط هالة الـ LLM: ترجّع كائن فيه generate(question, chunks) -> GeneratedAnswer."""
    return ExtractiveGenerator()


def _agent() -> AcademicAgent:
    # اتصال SQLite جديد مع كل سؤال، لأن Streamlit و FastAPI بيشغّلوا كل طلب بـ thread مختلف
    return AcademicAgent(KeywordAnalyzer(), _retriever(), make_generator(), InquiryStore(str(AGENT_DB)))


def _sources_block(citations) -> str:
    lines = []
    for i, c in enumerate(citations, 1):
        src = f" — {c.source_url}" if getattr(c, "source_url", None) else ""
        date = f" (آخر تحديث: {c.last_updated})" if getattr(c, "last_updated", None) else ""
        lines.append(f"{i}. {c.document_title}{src}{date}")
    return "\n\nالمصادر:\n" + "\n".join(lines) if lines else ""


def _status_report(user_id) -> str:
    rows = db.get_student_requests(user_id)
    if not rows:
        return "ما عندك أي طلبات مرسلة لرئيسة القسم لحد الآن."
    out = ["طلباتك عند رئيسة القسم:"]
    for r in rows[:5]:
        out.append(f"- طلب رقم {r['request_id']}: «{r['question'][:60]}» — {STATUS_AR.get(r['status'], r['status'])}")
    return "\n".join(out)


def ask(user_id: int, question: str) -> dict:
    resp = _agent().handle(str(user_id), question)
    result = {"action": resp.action.value, "escalated": False, "request_id": None,
              "flags": list(resp.flags), "sources": [c.__dict__ for c in resp.citations]}

    if resp.action is Action.ESCALATE:
        request_id = db.create_request(user_id, question)
        if "knowledge_gap" in resp.flags:
            db.save_knowledge_gap(question)
            reason = "لأن المعلومة مش موجودة بالوثائق المعتمدة"
        else:
            reason = "لأن سؤالك بيحتاج قرار من رئيسة القسم"
        result.update(escalated=True, request_id=request_id,
                      answer=(f"حوّلت سؤالك لرئيسة القسم {reason}. رقم طلبك {request_id}، "
                              "وبتقدر تتابع حالته من صفحة طلباتك."))
    elif resp.action is Action.STATUS_REPORT:
        result["answer"] = _status_report(user_id)
    else:
        result["answer"] = resp.message + _sources_block(resp.citations)
    return result
