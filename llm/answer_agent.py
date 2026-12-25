"""وكيل الجواب: هل المقاطع كافية؟ إذا نعم، يكتب الجواب مع أرقام المصادر.

    مع Gemini : يصوغ الجواب من المقاطع.
    بلا مفتاح : ينقل نص أفضل مقطع كما هو، إذا كانت كلمات السؤال المهمة موجودة فيه.
"""
from __future__ import annotations

import datetime as dt
import re

from llm.gemini import ModelError
from llm.prompts import ANSWER_SCHEMA, ANSWER_SYSTEM, answer_input
from retrieval.arabic import concepts, normalize, tokens
from retrieval.search import Searcher
from shared.contracts import Answer, Chunk

MARKER = re.compile(r"\[(\d{1,2})\]")
_CLAUSE_START = re.compile(r"^\s*(?:[أبجدهوزحطيكل]\s*[.\-)]|\d{1,2}\s*[.\-)]|-\s|(?:أولاً|ثانيا|ثالثا|رابعا))")
_WHO = re.compile(r"(?<!\w)(?:مين|من) (?:هو |هي )?(رييس|عميد|منسق|سكرتير|مدير)")
MIN_COVERAGE = 0.7           # النقل المحلي: أقل من هذه النسبة من مفاهيم السؤال = غير كافٍ
SIBLINGS = {"study_plan", "course_schedule"}


class AnswerAgent:
    def __init__(self, model=None, index=None):
        self.model = model
        self.index = index                      # فهرس BM25: وزن ندرة الكلمة

    def run(self, question: str, chunks: list[Chunk], today: dt.date | None = None) -> Answer:
        if not chunks:
            return Answer("insufficient")
        if self.model is None:
            return self._quote(question, chunks)
        system = ANSWER_SYSTEM.format(today=(today or dt.date.today()).strftime("%d/%m/%Y"))
        try:
            out = self.model.json(system, answer_input(question, chunks), ANSWER_SCHEMA)
        except ModelError as e:
            return Answer("error", error=str(e))
        text = (out.get("answer") or "").strip()
        if out.get("status") != "answered" or not text:
            return Answer("insufficient")
        return Answer("answered", tidy_markers(text), cited(text, chunks))

    # ------------------------------------------------------------ بلا نموذج
    def _quote(self, question: str, chunks: list[Chunk]) -> Answer:
        wanted = [[{self.index.resolve(w) for w in words} for words in alts] for alts in concepts(question)]
        covered = [self._coverage(wanted, c) for c in chunks]
        role = _WHO.search(normalize(question))
        if role:                                         # "مين رئيس..." لا يجيب عنه إلا سجل فيه المنصب وصاحبه
            covered = [x if c.category == "department_leadership" and role[1] in normalize(c.text) else 0.0
                       for x, c in zip(covered, chunks)]
        best = max(range(min(3, len(chunks))), key=lambda i: (round(covered[i], 2), -i))
        if covered[best] < MIN_COVERAGE:
            return Answer("insufficient")
        picked = [best]
        if chunks[best].category in SIBLINGS:            # المادة في خطتين، أو لها أكثر من شعبة
            picked += [i for i in range(len(chunks)) if i != best and chunks[i].category == chunks[best].category
                       and covered[i] >= covered[best] - 0.02 and chunks[i].score >= 0.7 * chunks[best].score][:2]
        text = "\n\n".join(f"{self._excerpt(chunks[i], wanted)} [{i + 1}]" for i in sorted(picked))
        return Answer("answered", text, cited(text, chunks))

    def _weight(self, alternatives: list[set[str]]) -> float:
        return max((self.index.idf(w) for w in alternatives[0]), default=1.0)

    def _coverage(self, wanted: list[list[set[str]]], chunk: Chunk) -> float:
        """نسبة ما وُجد في المقطع من مفاهيم السؤال، والمفهوم النادر أثقل من الشائع."""
        found = Searcher.vocabulary(chunk)
        total = sum(self._weight(alts) for alts in wanted) or 1.0
        return sum(self._weight(alts) for alts in wanted
                   if any(len(a & found) >= 0.6 * len(a) for a in alts)) / total

    def _excerpt(self, chunk: Chunk, wanted, limit: int = 90) -> str:
        """المقطع القصير كما هو. المادة الطويلة: البنود الأقرب للسؤال كاملةً، بلا قص داخل البند."""
        text = chunk.text
        lines = [x for x in text.split("\n") if x.strip()]
        head, clauses = lines[0], []
        for line in lines[1:]:
            if not clauses or _CLAUSE_START.match(line):
                clauses.append(line)
            else:
                clauses[-1] += " " + line
        if len(text.split()) <= limit or len(clauses) < 3:
            return "\n".join(lines[:12])
        titled = Chunk(**{**chunk.to_dict(), "text": ""})
        if self._coverage(wanted, titled) >= MIN_COVERAGE:       # السؤال عن القسم كله (قائمة شروط مثلاً): نعرضه من أوله
            shown, count = [], 0
            for clause in clauses:
                if count > limit * 1.5:
                    break
                shown.append(clause)
                count += len(clause.split())
            return "\n".join([head, *shown])
        words = set().union(*(a for alts in wanted for a in alts))
        gain = [sum(self.index.idf(w) for w in words & set(tokens(x))) for x in clauses]
        near = [i for i in range(len(clauses)) if gain[i] >= 0.75 * max(gain)][:2]
        return "\n".join([head, *(clauses[i] for i in near)])


def tidy_markers(text: str) -> str:
    """[1، 2] و[1][1] ← [1][2] و[1]."""
    text = re.sub(r"\[(\d{1,2}(?:\s*[،,]\s*\d{1,2})+)\]",
                  lambda m: "".join(f"[{n}]" for n in re.findall(r"\d+", m[1])), text)
    return re.sub(r"(\[\d{1,2}\])(?:\s*\1)+", r"\1", text)


def cited(text: str, chunks: list[Chunk]) -> list[str]:
    numbers = dict.fromkeys(int(n) for n in MARKER.findall(tidy_markers(text)))
    return [chunks[n - 1].chunk_id for n in numbers if 1 <= n <= len(chunks)]
