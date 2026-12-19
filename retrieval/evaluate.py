"""تقييم البحث بالأرقام: كم مرة المقطع الصحيح طلع بالنتائج؟

التشغيل:  python retrieval/evaluate.py
الأسئلة بـ eval_set.jsonl — كل سطر: question + expected_title (جزء من عنوان المقطع الصحيح).
المقاييس:
  Recall@1  — الجواب الصح كان أول نتيجة
  Recall@5  — الجواب الصح كان من أول 5 نتائج (هاد المهم، لأن الـ LLM بيستلم 5)
  MRR       — متوسط 1/ترتيب الجواب الصح (كل ما قرب من 1 أحسن)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retrieval.retriever import Retriever  # noqa: E402
from arabic_text import normalize  # noqa: E402  (retriever ضاف مسار preprocessing)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    here = Path(__file__).resolve().parent
    cases = [json.loads(x) for x in (here / "eval_set.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    r = Retriever()
    hit1 = hit5 = 0
    mrr = 0.0
    lines = ["# تقييم البحث (BM25)", "", "| # | السؤال | ترتيب الجواب الصح | أول نتيجة |", "|---|---|---|---|"]
    for i, c in enumerate(cases, 1):
        res = r.search(c["question"], k=5)
        want = normalize(c["expected_title"])
        rank = next((x["rank"] for x in res if want in normalize(x["title"] or "")), None)
        hit1 += rank == 1
        hit5 += rank is not None
        mrr += 1 / rank if rank else 0
        lines.append(f"| {i} | {c['question']} | {rank or '❌ مش موجود'} | {res[0]['title'] if res else '-'} |")
    n = len(cases)
    summary = [f"- عدد الأسئلة: **{n}**", f"- Recall@1: **{hit1 / n:.0%}**", f"- Recall@5: **{hit5 / n:.0%}**",
               f"- MRR: **{mrr / n:.2f}**", ""]
    report = lines[:2] + summary + lines[2:]
    out = here / "eval_report.md"
    out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(summary))
    print(f"التفاصيل: {out}")


if __name__ == "__main__":
    main()
