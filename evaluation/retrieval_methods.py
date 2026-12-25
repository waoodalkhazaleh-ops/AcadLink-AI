"""مقارنة طرق البحث الأربع على الأسئلة نفسها (مرجع الفريق، صفحة 10).

    python -m evaluation.retrieval_methods                  # يستعمل نموذج Embeddings إن كان مثبتاً
    python -m evaluation.retrieval_methods --model intfloat/multilingual-e5-small

التجربة الثالثة والرابعة تحتاجان: pip install sentence-transformers (تعمل على Kaggle أو لابتوب).
بدون المكتبة نستعمل LSA: متجهات تُبنى من الوثائق نفسها (TF-IDF ثم SVD)، وهي أضعف من نموذج مدرَّب.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import numpy as np

from retrieval.arabic import expand, normalize, tokens
from retrieval.bm25 import BM25
from retrieval.search import Searcher

HERE = Path(__file__).resolve().parent
TODAY = dt.date(2026, 12, 25)            # تاريخ ثابت حتى تعطي التجربة النتيجة نفسها كل مرة
DEFAULT_MODEL = "intfloat/multilingual-e5-small"
RRF_K = 60


def is_gold(chunk, q: dict) -> bool:
    """المقطع صحيح إذا احتوى كل العبارات المطلوبة للجواب."""
    text = normalize(f"{chunk.title}\n{chunk.text}")
    return all(normalize(g) in text for g in q["gold"]) and normalize(q.get("title", "")) in normalize(chunk.title)


def plain_tokens(text: str) -> list[str]:
    """تطابق الكلمات كما كُتبت: بلا تطبيع ولا تجذيع ولا حذف كلمات."""
    return re.findall(r"\w+", text.lower())


class Vectors:
    def __init__(self, texts: list[str], model: str):
        try:
            from sentence_transformers import SentenceTransformer
            self.name, self._m = model, SentenceTransformer(model)
            self.matrix = self._neural([f"passage: {t}" for t in texts])
            self.encode = lambda q: self._neural([f"query: {q}"])[0]
        except ImportError:
            from sklearn.decomposition import TruncatedSVD
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.name = "LSA (بدل نموذج مدرَّب)"
            tfidf = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)
            svd = TruncatedSVD(200, random_state=0)
            self.matrix = self._unit(svd.fit_transform(tfidf.fit_transform([normalize(t) for t in texts])))
            self.encode = lambda q: self._unit(svd.transform(tfidf.transform([normalize(q)])))[0]

    def _neural(self, texts):
        return self._m.encode(texts, normalize_embeddings=True, batch_size=32)

    @staticmethod
    def _unit(m):
        return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


def build_methods(searcher: Searcher, model: str):
    chunks = searcher.chunks
    texts = [f"{c.title}\n{c.text}" for c in chunks]
    raw = BM25([plain_tokens(t) for t in texts])
    arabic = BM25([tokens(t) for t in texts])
    vec = Vectors(texts, model)

    def order(scores: dict[int, float]) -> list[int]:
        return sorted(scores, key=lambda i: (-scores[i], i))

    def by_raw(q):
        return order(raw.scores(dict.fromkeys(plain_tokens(q), 1.0)))

    def by_arabic(q):
        return order(arabic.scores(dict.fromkeys(tokens(expand(q)), 1.0)))

    def by_vectors(q):
        return list(np.argsort(-(vec.matrix @ vec.encode(q))))

    def by_hybrid(q):                       # Reciprocal Rank Fusion: دمج الترتيبين لا الدرجات
        fused: dict[int, float] = {}
        for ranking in (by_arabic(q)[:100], by_vectors(q)[:100]):
            for rank, i in enumerate(ranking, 1):
                fused[int(i)] = fused.get(int(i), 0) + 1 / (RRF_K + rank)
        return order(fused)

    position = {c.chunk_id: i for i, c in enumerate(chunks)}
    return vec.name, {
        "BM25 بدون معالجة عربية": by_raw,
        "BM25 مع المعالجة العربية": by_arabic,
        f"Embeddings: {vec.name}": by_vectors,
        "Hybrid: دمج BM25 مع Embeddings": by_hybrid,
        "المعتمد: BM25 العربي + ترجيح الفصل والقسم": lambda q: [position[c.chunk_id] for c in searcher.search(q, k=20)],
    }


def measure(method, chunks, questions) -> dict:
    ranks = []
    for q in questions:
        rank = next((r for r, i in enumerate(method(q["q"])[:20], 1) if is_gold(chunks[i], q)), None)
        ranks.append(rank)
    n = len(ranks)
    return {"n": n, "recall1": sum(r == 1 for r in ranks) / n, "recall5": sum(bool(r and r <= 5) for r in ranks) / n,
            "mrr": sum(1 / r for r in ranks if r) / n, "ranks": ranks}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()
    questions = [q for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8")) if q["type"] == "answer"]
    searcher = Searcher(today=TODAY)
    for q in questions:
        assert any(is_gold(c, q) for c in searcher.chunks), f"لا يوجد مقطع صحيح للسؤال {q['id']}"
    vector_name, methods = build_methods(searcher, args.model)
    report = {"vectors": vector_name, "chunks": len(searcher.chunks), "today": TODAY.isoformat(), "methods": {}}
    lines = ["# مقارنة طرق البحث", "", f"{len(searcher.chunks)} مقطع. الأسئلة التي لها جواب فقط.", ""]
    for split, label in (("test", "أسئلة الاختبار"), ("dev", "أسئلة الضبط")):
        subset = [q for q in questions if q["split"] == split]
        lines += [f"## {label} ({len(subset)})", "", "| الطريقة | Recall@1 | Recall@5 | MRR |", "|---|---|---|---|"]
        for name, method in methods.items():
            r = measure(method, searcher.chunks, subset)
            report["methods"].setdefault(name, {})[split] = r
            lines.append(f"| {name} | {r['recall1']:.0%} | {r['recall5']:.0%} | {r['mrr']:.2f} |")
        lines.append("")
    missed = [q for q, r in zip([q for q in questions if q["split"] == "test"],
                                report["methods"]["المعتمد: BM25 العربي + ترجيح الفصل والقسم"]["test"]["ranks"])
              if not r or r > 5]
    lines += ["## ما لم يجده البحث المعتمد ضمن أول 5", ""] + ([f"- {q['q']}" for q in missed] or ["- لا شيء"])
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "retrieval.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (HERE / "results" / "retrieval.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
