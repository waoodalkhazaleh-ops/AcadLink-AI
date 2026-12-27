"""البحث: سؤال الطالب ← أفضل 5 مقاطع من الفصل الصحيح.

    from retrieval.search import Searcher
    Searcher().search("متى موعد السحب والإضافة؟")

    python -m retrieval.search "متى موعد السحب والإضافة؟"
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

from retrieval.arabic import expand, normalize, tokens
from retrieval.bm25 import BM25
from retrieval.chunker import CHUNKS
from shared.contracts import Chunk

TOP_K = 5
EXPANSION_WEIGHT = 0.6        # كلمة أضافها القاموس أضعف من كلمة كتبها الطالب
TITLE_REPEAT = 2              # العنوان أهم من النص
MAX_PER_DOCUMENT = 3          # حتى لا تحتل وثيقة طويلة كل النتائج

# كلمات يستعملها الطلبة وليست مكتوبة في السجل نفسه. تدخل الفهرس ولا تظهر للطالب.
CATEGORY_HINTS = {
    "course_schedule": "محاضرة موعد وقت دوام قاعة شعبة مدرس دكتور جدول",
    "faculty": "دكتور دكتورة استاذ تواصل",
    "department_leadership": "مسؤول تواصل",
    "fees_financial": "رسوم سعر تكلفة دفع",
    "academic_calendar": "موعد تاريخ بداية نهاية",
    "study_plan": "مادة مساق خطة",
}
BOOST_CATEGORY = 1.35         # الفئة التي توقعها وكيل الفهم. ترجيح وليس فلترة، فلو أخطأ لا نفقد الجواب
BOOST_DEPARTMENT = 1.2        # مدرّسو القسم وشعبه قبل باقي أقسام الكلية
BOOST_WHEN = 1.4              # "متى..." جوابها غالباً حدث في التقويم
BOOST_CHAIR = 1.3             # معلومة أضافتها رئيسة القسم أحدث من الوثائق المجمّعة
CHAIR_PREFIX = "chair"
_WHEN = re.compile(r"(?<!\w)(?:متي|امتي|ايمتي|موعد|تاريخ|اخر يوم)(?!\w)")
TERM_WORDS = {"S1": ("الفصل الاول", "الفصل هاد", "هاد الفصل", "هذا الفصل", "الفصل الحالي"),
              "S2": ("الفصل الثاني", "الفصل الجاي", "الفصل القادم"), "S3": ("الصيفي",)}


class Searcher:
    def __init__(self, path: Path = CHUNKS, today: dt.date | None = None):
        with Path(path).open(encoding="utf-8") as f:
            self.base = [Chunk(**json.loads(line)) for line in f if line.strip()]
        self.today = today
        self.refresh([])

    def refresh(self, extra: list[Chunk]) -> None:
        """يعيد بناء الفهرس: وثائق البيانات + ما أضافته رئيسة القسم. سريع (أقل من ثانية)."""
        chunks = self.base + list(extra)
        index = BM25([self._document(c) for c in chunks])
        self.chunks, self.index, self.by_id = chunks, index, {c.chunk_id: c for c in chunks}

    @staticmethod
    def _document(c: Chunk) -> list[str]:
        return tokens(f"{c.title} " * TITLE_REPEAT + c.text) + tokens(CATEGORY_HINTS.get(c.category, ""))

    @classmethod
    def vocabulary(cls, c: Chunk) -> set[str]:
        """كلمات المقطع كما يراها البحث."""
        return set(cls._document(c))

    def search(self, question: str, k: int = TOP_K, category: str | None = None) -> list[Chunk]:
        query = {self.index.resolve(w): 1.0 for w in tokens(question)}
        for w in map(self.index.resolve, tokens(expand(question))):
            query.setdefault(w, EXPANSION_WEIGHT)
        scores = self.index.scores(query)
        term = self._asked_term(question)
        when = bool(_WHEN.search(normalize(question)))
        ranked = sorted(((s * self._weight(self.chunks[i], category, term, when), i) for i, s in scores.items()),
                        key=lambda x: (-x[0], x[1]))
        return self._distinct(ranked, k)

    # ------------------------------------------------------------ الترجيح
    def _weight(self, c: Chunk, category: str | None, term: str | None, when: bool) -> float:
        w = BOOST_CHAIR if c.chunk_id.startswith(CHAIR_PREFIX) else 1.0
        if category and c.category == category:
            w *= BOOST_CATEGORY
        if c.category in ("faculty", "course_schedule", "study_plan", "fees_financial", "department_leadership"):
            if "علم البيانات" in c.title or "\nالقسم: علم البيانات" in c.text:
                w *= BOOST_DEPARTMENT
        if c.category == "academic_calendar":
            w *= self._calendar_weight(c, term) * (BOOST_WHEN if when else 1.0)
        return w

    def _calendar_weight(self, c: Chunk, term: str | None) -> float:
        """الحدث القادم أهم من الذي انتهى، إلا إذا سمّى الطالب الفصل."""
        if term:
            return 1.3 if c.term.endswith(term) else 0.6
        today = (self.today or dt.date.today()).isoformat()
        if (c.ends_on or c.starts_on or today) < today:
            return 0.75
        current = min((x.term for x in self.chunks if x.ends_on and x.ends_on >= today), default=c.term)
        return 1.15 if c.term == current else 1.0

    @staticmethod
    def _asked_term(question: str) -> str | None:
        q = normalize(question)
        return next((t for t, words in TERM_WORDS.items() if any(normalize(w) in q for w in words)), None)

    def _distinct(self, ranked: list[tuple[float, int]], k: int) -> list[Chunk]:
        out, seen, per_doc = [], set(), {}
        for score, i in ranked:
            c = self.chunks[i]
            body = re.sub(r"\W+", "", c.text)[:240]
            doc = c.chunk_id.rsplit("-", 1)[0]
            if body in seen or per_doc.get(doc, 0) >= MAX_PER_DOCUMENT:
                continue
            seen.add(body)
            per_doc[doc] = per_doc.get(doc, 0) + 1
            out.append(Chunk(**{**c.to_dict(), "score": round(score, 3)}))
            if len(out) == k:
                break
        return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for hit in Searcher().search(" ".join(sys.argv[1:]) or "متى موعد السحب والإضافة؟"):
        print(f"[{hit.score}] {hit.title}\n    {hit.text[:160].replace(chr(10), ' / ')}\n")
