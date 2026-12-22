"""ربط البحث (BM25) بالـ Agent.

الـ Agent (مجلد agent/) بيتوقع Retriever فيه دالة:
    search(query, top_k=5, filters=None) -> list[RetrievedChunk]
هاد الملف بيلف الـ Retriever الحقيقي (retrieval/retriever.py) بنفس الشكل،
عشان الـ Agent يبحث بالداتا الكاملة بدل الباحث التجريبي (KeywordRetriever).

الاستخدام:
    from retrieval.agent_adapter import AgentRetriever
    agent = AcademicAgent(KeywordAnalyzer(), AgentRetriever(), ExtractiveGenerator(), store)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "agent"))

from agentic.schemas import RetrievedChunk  # noqa: E402

from retrieval.retriever import Retriever  # noqa: E402

# أسماء الفئات عند الـ Agent ← أسماء الفئات بالداتا (corpus/taxonomy.py)
CATEGORY_MAP: dict[str, list[str]] = {
    "field_training": ["field_training"],
    "graduation_projects": ["graduation_project", "study_plan"],
    "study_plans": ["study_plan"],
    "course_sections": ["course_schedule"],
    "academic_regulations": ["regulations", "registration_admission"],
    "examinations": ["regulations", "academic_calendar", "announcements"],
    "financial_aid": ["fees_financial", "student_services"],
    "financial_affairs": ["fees_financial"],
    "department_information": ["department_info", "department_leadership", "faculty"],
    "student_activities": ["student_services", "announcements"],
    "academic_calendar": ["academic_calendar", "announcements"],
    "student_services": ["student_services"],
}


class AgentRetriever:
    """نفس واجهة KeywordRetriever، بس بيستخدم BM25 على الداتا الحقيقية."""

    def __init__(self, retriever: Retriever | None = None):
        self.retriever = retriever or Retriever()

    def search(self, query: str, top_k: int = 5, filters: dict | None = None) -> list[RetrievedChunk]:
        category = None
        if filters and filters.get("category"):
            # فئة ما بنعرفها → بدون فلترة (أحسن من ولا نتيجة)
            category = CATEGORY_MAP.get(filters["category"])
        results = self.retriever.search(query, k=top_k, category=category)
        return [RetrievedChunk.from_chunk({
            "chunk_id": r["chunk_id"],
            "text": r["text"],
            "document_title": r["title"] or "",
            "category": r["category"],
            "verification_status": r["verification_status"],
            "source_url": r["source_url"] or r["source_authority"],
            "last_updated": r["last_updated"],
            "academic_year": r.get("term"),
        }, r["score"]) for r in results]
