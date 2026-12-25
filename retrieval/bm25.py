"""خوارزمية BM25: ترتيب المقاطع حسب تطابق كلماتها مع السؤال.

لكل كلمة في السؤال: وزن الكلمة (كلما كانت أندر زاد وزنها) × تكرارها في المقطع، مع معادلة طول المقطع.
مكتوبة هنا بلا مكتبة خارجية حتى يسهل شرحها.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

K1 = 1.4          # أثر تكرار الكلمة
B = 0.7           # أثر طول المقطع


class BM25:
    def __init__(self, documents: list[list[str]]):
        self.size = len(documents)
        self.lengths = [len(d) for d in documents]
        self.average = sum(self.lengths) / max(self.size, 1) or 1.0
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)     # كلمة ← [(مقطع، تكرار)]
        for i, words in enumerate(documents):
            for word, count in Counter(words).items():
                self.postings[word].append((i, count))

    def resolve(self, word: str) -> str:
        """كلمة لا يعرفها الفهرس وأولها حرف جر أو عطف: "بعلم" ← "علم". لا نفعل ذلك مع كلمة معروفة مثل "برمج"."""
        if word not in self.postings and len(word) >= 4 and word[0] in "بلفوكع" and word[1:] in self.postings:
            return word[1:]
        return word

    def idf(self, word: str) -> float:
        n = len(self.postings.get(word, ()))
        return math.log(1 + (self.size - n + 0.5) / (n + 0.5))

    def scores(self, weighted_query: dict[str, float]) -> dict[int, float]:
        """{رقم المقطع: الدرجة}. فقط المقاطع التي فيها كلمة واحدة على الأقل من السؤال."""
        out: dict[int, float] = defaultdict(float)
        for word, weight in weighted_query.items():
            idf = self.idf(word)
            for i, tf in self.postings.get(word, ()):
                norm = tf + K1 * (1 - B + B * self.lengths[i] / self.average)
                out[i] += weight * idf * tf * (K1 + 1) / norm
        return out
