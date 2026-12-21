"""Simple stand-ins for Parts 1, 2 and 3.

They exist so the agent can run and be tested before the real
components are ready. Each one is replaced by the teammate's component
with the same method (see interfaces.py); nothing else changes.

    KeywordAnalyzer      -> replaced by Part 1 (Query Understanding)
    KeywordRetriever     -> replaced by Part 2 (BM25)
    ExtractiveGenerator  -> replaced by Part 3 (RAG + LLM)
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from .config import AgentConfig
from .schemas import GeneratedAnswer, Intent, QueryAnalysis, RetrievedChunk
from .text import contains_any, content_terms, normalize

# Category keywords use the same category names as chunks.jsonl.
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "field_training": ["تدريب", "التدريب", "تدريب ميداني", "جهة التدريب", "مشرف التدريب"],
    "graduation_projects": ["مشروع", "مشروع تخرج", "المشروع", "مشاريع", "مناقشة", "مقترح"],
    "study_plans": ["خطة", "الخطة", "خطة دراسية", "ساعات معتمدة", "متطلب", "متطلبات"],
    "course_sections": ["شعبة", "شعب", "محاضرة", "قاعة", "موعد المحاضرة"],
    "academic_regulations": ["تعليمات", "نظام", "انذار", "إنذار", "فصل", "معدل", "تخرج"],
    "examinations": ["امتحان", "امتحانات", "اختبار", "علامة", "علامات", "غياب"],
    "financial_aid": ["منحة", "منح", "قرض", "قروض", "مساعدة مالية"],
    "financial_affairs": ["رسوم", "دفع", "سعر الساعة", "اقساط"],
    "department_information": ["رئيسة القسم", "رئيس القسم", "اعضاء هيئة", "دكتور", "مكتب", "تواصل"],
    "student_activities": ["نشاط", "انشطة", "نادي", "فعالية"],
    "academic_calendar": ["تقويم", "بداية الفصل", "نهاية الفصل", "عطلة", "موعد التسجيل"],
    "student_services": ["خدمات", "بطاقة", "سكن", "مكتبة"],
}

# Things the department assistant does not handle.
OUT_OF_SCOPE_KEYWORDS = ["طقس", "مباراة", "فيلم", "اغنية", "طبخ", "وصفة", "نكتة"]

_COURSE_CODE = re.compile(r"\b9\d{5}\b")


class KeywordAnalyzer:
    """Rule-based intent and category detection (placeholder for Part 1)."""

    def __init__(self, config: AgentConfig | None = None):
        self.config = config or AgentConfig()

    def analyze(self, text: str) -> QueryAnalysis:
        terms = content_terms(text)
        c = self.config

        if contains_any(text, c.status_phrases):
            return QueryAnalysis(text, Intent.INQUIRY_STATUS)
        greeting = contains_any(text, c.greeting_phrases)
        thanks = contains_any(text, c.thanks_phrases)
        if (greeting or thanks) and len(terms) <= 3:
            return QueryAnalysis(text, Intent.THANKS if thanks else Intent.GREETING)
        if contains_any(text, OUT_OF_SCOPE_KEYWORDS):
            return QueryAnalysis(text, Intent.OUT_OF_SCOPE, confidence=0.7)

        category, best = None, 0
        for cat, words in CATEGORY_KEYWORDS.items():
            hits = sum(1 for w in words if contains_any(text, [w]))
            if hits > best:
                category, best = cat, hits

        entities = {}
        codes = _COURSE_CODE.findall(normalize(text))
        if codes:
            entities["course_codes"] = " ".join(codes)

        return QueryAnalysis(text, Intent.ACADEMIC_QUESTION, category=category,
                             entities=entities,
                             confidence=0.9 if category else 0.5)


class KeywordRetriever:
    """IDF-weighted term overlap over chunks.jsonl (placeholder for Part 2)."""

    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.terms = [Counter(content_terms(ch.get("text", "") + " " +
                                            ch.get("document_title", "")))
                      for ch in chunks]
        df = Counter(t for counts in self.terms for t in counts)
        n = len(chunks)
        self.idf = {t: math.log(1 + n / f) for t, f in df.items()}

    @classmethod
    def from_jsonl(cls, path: str | Path) -> "KeywordRetriever":
        with open(path, encoding="utf-8") as f:
            return cls([json.loads(line) for line in f if line.strip()])

    def search(self, query: str, top_k: int = 5,
               filters: dict | None = None) -> list[RetrievedChunk]:
        q = set(content_terms(query))
        scored = []
        for chunk, counts in zip(self.chunks, self.terms):
            if filters and filters.get("category") and chunk.get("category") != filters["category"]:
                continue
            score = sum(self.idf.get(t, 0) * (1 + math.log(counts[t]))
                        for t in q if counts.get(t))
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda x: -x[0])
        return [RetrievedChunk.from_chunk(ch, round(s, 3)) for s, ch in scored[:top_k]]


class ExtractiveGenerator:
    """Answers with the best-matching sentences (placeholder for Part 3).

    The real generator will use an LLM; this one only copies sentences,
    so it can never invent information.
    """

    def __init__(self, max_sentences: int = 3, min_overlap: int = 1):
        self.max_sentences = max_sentences
        self.min_overlap = min_overlap

    def generate(self, question: str, chunks: list[RetrievedChunk]) -> GeneratedAnswer:
        q = set(content_terms(question))
        candidates = []
        for rank, chunk in enumerate(chunks[:3]):
            body = re.sub(r"^\[[^\]]*\]\s*", "", chunk.text)     # drop "[title — section]"
            for sentence in re.split(r"(?<=[.!؟?])\s+|\n+", body):
                sentence = sentence.strip(" -•*")
                if len(sentence) < 15:
                    continue
                overlap = len(q & set(content_terms(sentence)))
                if overlap >= self.min_overlap:
                    candidates.append((overlap, -rank, sentence, chunk.chunk_id))
        if not candidates:
            return GeneratedAnswer("", abstained=True)
        candidates.sort(reverse=True)
        picked, seen = [], set()
        for cand in candidates:
            if cand[2] not in seen:
                seen.add(cand[2])
                picked.append(cand)
            if len(picked) == self.max_sentences:
                break
        text = "\n".join(f"- {s}" for _, _, s, _ in picked)
        citations = list(dict.fromkeys(cid for *_, cid in picked))
        return GeneratedAnswer(text, citations=citations)
