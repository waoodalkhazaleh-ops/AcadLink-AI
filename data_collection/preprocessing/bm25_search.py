"""تجربة سريعة: بحث BM25 على المقاطع، بدون أي مكتبة خارجية.

التشغيل:
    python data_collection/preprocessing/bm25_search.py "متى بلش التسجيل للتدريب الميداني"
"""
from __future__ import annotations

import json
import math
import sys

sys.stdout.reconfigure(encoding="utf-8")   # عشان العربي يطلع صح على Windows
from collections import Counter
from pathlib import Path

from arabic_text import preprocess


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = sum(self.len) / max(len(docs), 1)
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, dl in zip(self.tf, self.len):
            s = 0.0
            for t in query:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avg))
            out.append(s)
        return out


def search(bm25: BM25, chunks: list[dict], question: str, k: int = 5) -> tuple[list[str], list]:
    q = preprocess(question)                         # نفس الـ preprocessing تبع الوثائق
    return q, sorted(zip(bm25.scores(q), chunks), key=lambda x: -x[0])[:k]


def to_markdown(question: str, q: list[str], ranked: list) -> str:
    lines = [f"## {question}", "", f"الكلمات بعد المعالجة: `{' '.join(q)}`", ""]
    for i, (s, c) in enumerate(ranked, 1):
        lines += [f"**{i}) [{s:.2f}] {c['title']}**  ",
                  f"الفئة: {c['category_ar']} — الحالة: {c['effective_status']}  ",
                  "> " + c["text"][:300].replace("\n", " ") + " …  ",
                  f"المصدر: {c.get('source_url') or c.get('source_authority')} — آخر تحديث: {c.get('last_updated')}", ""]
    return "\n".join(lines)


def main() -> None:
    here = Path(__file__).resolve().parent
    path = here.parent / "preprocessed" / "chunks.jsonl"
    chunks = [json.loads(line) for line in path.open(encoding="utf-8")]
    bm25 = BM25([c["tokens"] for c in chunks])
    # بدون سؤال → بيجرب كل الأسئلة اللي بملف test_questions.txt
    if len(sys.argv) > 1:
        questions = [" ".join(sys.argv[1:])]
    else:
        questions = [x.strip() for x in (here / "test_questions.txt").read_text(encoding="utf-8").splitlines()
                     if x.strip() and not x.startswith("#")]
    parts = ["# نتائج بحث BM25", ""]
    for question in questions:
        q, ranked = search(bm25, chunks, question)
        parts.append(to_markdown(question, q, ranked))
        print(f"✔ {len(parts) - 2}/{len(questions)}")
    out = path.parent / "search_results.md"
    out.write_text("\n\n---\n\n".join(parts), encoding="utf-8")
    print(f"\nالنتائج محفوظة بـ: {out}\nافتحيها بـ VS Code (وبتقدري تضغطي Ctrl+Shift+V عشان تشوفيها مرتّبة)")


if __name__ == "__main__":
    main()
