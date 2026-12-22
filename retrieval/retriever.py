"""البحث (Retrieval) بـ BM25 — الجزء اللي بيوصل بين الداتا وبين الـ LLM.

الاستخدام من أي كود بالمنصة:

    from retrieval.retriever import Retriever
    r = Retriever()                                   # بيحمّل الفهرس (وبيبنيه لحاله إذا الداتا تغيّرت)
    pack = r.retrieve_for_llm("مين رئيسة قسم علم البيانات")
    pack["has_answer"]   # True / False  (False → السؤال بيروح لرئيسة القسم عن طريق الـ Agent)
    pack["context"]      # نص جاهز يتحط بالـ prompt، فيه المقاطع مرقّمة [1] [2] ...
    pack["sources"]      # قائمة المصادر بنفس الترقيم (رابط + تاريخ تحديث + حالة التحقق)

ما بيحتاج أي مكتبة خارجية.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent                      # مجلد المشروع الرئيسي
CHUNKS = ROOT / "data_collection" / "preprocessed" / "chunks.jsonl"
INDEX = Path(__file__).resolve().parent / "index" / "bm25_index.json"

sys.path.insert(0, str(ROOT / "data_collection" / "preprocessing"))
from arabic_text import preprocess  # noqa: E402  (نفس معالجة الوثائق بالضبط)

# ------------------------------------------------------------------ الإعدادات
K1, B = 1.5, 0.75                 # إعدادات BM25 القياسية
VERIFIED_BOOST = 1.15             # المعلومة المعتمدة (Verified) بتطلع قبل اللي لسا بدها مراجعة
DEPT_BOOST = 1.2                  # المنصة لقسم علم البيانات والذكاء الاصطناعي: معلوماته بتطلع قبل الأقسام التانية
DEPT_MARKERS = ("علم البيانات", "908")
LOW_QUALITY_PENALTY = 0.7
MIN_SCORE = 8.0                   # أقل من هيك = ما في جواب كافي (معايَر على test_questions.txt)
MIN_COVERAGE = 0.5                # لازم نص كلمات السؤال المهمة على الأقل تكون موجودة بأحسن نتيجة
SNIPPET_CHARS = 1200              # أقصى طول للمقطع بالسياق اللي بيروح للـ LLM


def _file_hash(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------ 1) بناء الفهرس
def build_index(chunks_path: Path = CHUNKS, index_path: Path = INDEX) -> dict:
    chunks = [json.loads(line) for line in chunks_path.open(encoding="utf-8") if line.strip()]
    df: Counter = Counter()
    for c in chunks:
        df.update(set(c["tokens"]))
    n = len(chunks)
    lengths = [len(c["tokens"]) for c in chunks]
    index = {
        "source_file": str(chunks_path.relative_to(ROOT)) if chunks_path.is_relative_to(ROOT) else str(chunks_path),
        "source_sha256": _file_hash(chunks_path),
        "params": {"k1": K1, "b": B},
        "n_chunks": n,
        "avg_len": sum(lengths) / max(n, 1),
        "idf": {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()},
        "chunks": [{"tf": dict(Counter(c["tokens"])), "len": len(c["tokens"]),
                    **{k: v for k, v in c.items() if k != "tokens"}} for c in chunks],
    }
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index


# ------------------------------------------------------------------ 2) البحث
class Retriever:
    def __init__(self, chunks_path: Path = CHUNKS, index_path: Path = INDEX, auto_rebuild: bool = True):
        self.chunks_path, self.index_path = Path(chunks_path), Path(index_path)
        idx = None
        if self.index_path.exists():
            idx = json.loads(self.index_path.read_text(encoding="utf-8"))
            if auto_rebuild and self.chunks_path.exists() and idx.get("source_sha256") != _file_hash(self.chunks_path):
                idx = None                                         # الداتا تغيّرت → فهرس جديد
        if idx is None:
            idx = build_index(self.chunks_path, self.index_path)
        self.idx = idx
        self.chunks = idx["chunks"]
        self.idf = idx["idf"]
        self.avg = idx["avg_len"] or 1.0

    def _bm25(self, q: list[str], c: dict) -> float:
        tf, dl, s = c["tf"], c["len"], 0.0
        for t in q:
            f = tf.get(t)
            if f:
                s += self.idf[t] * f * (K1 + 1) / (f + K1 * (1 - B + B * dl / self.avg))
        return s

    def search(self, question: str, k: int = 5, category: str | list[str] | None = None) -> list[dict]:
        """أحسن k مقاطع. category (اختياري): فئة أو قائمة فئات (من تصنيف السؤال) عشان نضيّق البحث."""
        q = list(dict.fromkeys(preprocess(question)))      # كلمات السؤال بدون تكرار
        if not q:
            return []
        cats = {category} if isinstance(category, str) else set(category or [])
        scored = []
        for c in self.chunks:
            if cats and c.get("category") not in cats:
                continue
            s = self._bm25(q, c)
            if s <= 0:
                continue
            if c.get("verification_status") == "Verified":
                s *= VERIFIED_BOOST
            if c.get("text_quality") == "low":           # نص من OCR ضعيف → أولوية أقل
                s *= LOW_QUALITY_PENALTY
            head = f"{c.get('title') or ''} {c['text'][:300]}"
            if any(m in head for m in DEPT_MARKERS):
                s *= DEPT_BOOST
            scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        results, seen_units, seen_text = [], set(), set()
        for s, c in scored:
            text_key = hashlib.md5(" ".join(c["text"].split())[:300].encode("utf-8")).hexdigest()
            if c["kb_id"] in seen_units or text_key in seen_text:   # نفس الوثيقة أو نفس النص → مرة وحدة
                continue
            seen_units.add(c["kb_id"])
            seen_text.add(text_key)
            matched = [t for t in q if t in c["tf"]]
            results.append({
                "rank": len(results) + 1, "score": round(s, 3),
                "coverage": round(len(matched) / len(q), 2), "matched_terms": matched,
                **{key: c.get(key) for key in ("chunk_id", "kb_id", "title", "text", "category", "category_ar",
                                               "source_url", "source_authority", "last_updated", "term",
                                               "verification_status", "effective_status", "freshness")},
            })
            if len(results) >= k:
                break
        return results

    # ------------------------------------------------------------------ 3) التجهيز للـ LLM
    def retrieve_for_llm(self, question: str, k: int = 5, category: str | list[str] | None = None) -> dict:
        results = self.search(question, k=k, category=category)
        top = results[0] if results else None
        has_answer = bool(top and top["score"] >= MIN_SCORE and top["coverage"] >= MIN_COVERAGE)
        blocks, sources = [], []
        for r in results:
            src = r["source_url"] or r["source_authority"] or "غير محدد"
            date = r["last_updated"] or "غير محدد"
            status = "معتمد" if r["verification_status"] == "Verified" else "بانتظار المراجعة"
            text = r["text"] if len(r["text"]) <= SNIPPET_CHARS else r["text"][:SNIPPET_CHARS] + " …"
            blocks.append(f"[{r['rank']}] {r['title']}\n(المصدر: {src} | آخر تحديث: {date} | {status})\n{text}")
            sources.append({"n": r["rank"], "title": r["title"], "url": r["source_url"],
                            "authority": r["source_authority"], "last_updated": r["last_updated"],
                            "verification_status": r["verification_status"], "kb_id": r["kb_id"],
                            "chunk_id": r["chunk_id"], "score": r["score"]})
        return {"question": question, "has_answer": has_answer,
                "reason": None if has_answer else ("لا توجد نتائج" if not top else
                                                   "النتائج ضعيفة (الكلمات المهمة بالسؤال مش موجودة كفاية)"),
                "context": "\n\n".join(blocks), "sources": sources, "results": results}


if __name__ == "__main__":                       # تجربة سريعة: python retrieval/retriever.py "سؤال"
    sys.stdout.reconfigure(encoding="utf-8")
    pack = Retriever().retrieve_for_llm(" ".join(sys.argv[1:]) or "مين رئيسة قسم علم البيانات")
    print(json.dumps({k: pack[k] for k in ("question", "has_answer", "reason", "sources")}, ensure_ascii=False, indent=2))
