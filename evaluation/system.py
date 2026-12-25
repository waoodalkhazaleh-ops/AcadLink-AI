"""تقييم النظام كاملاً: هل أجاب عمّا له جواب، وحوّل ما يجب تحويله، ورفض ما هو خارج النطاق؟

    python -m evaluation.system                 # أسئلة الاختبار الـ30
    python -m evaluation.system --split dev     # أسئلة الضبط الـ10

يعمل بـ Gemini إن وُجد المفتاح في .env، وإلا بالقواعد المحلية، ويكتب في التقرير أيهما استُعمل.
يولّد كذلك ورقة المراجعة اليدوية لعضوتين (evaluation/results/manual_review.csv).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
import time
from pathlib import Path

from agent.orchestrator import Orchestrator
from database.store import Store
from evaluation.retrieval_methods import TODAY, is_gold
from llm.gemini import connect

HERE = Path(__file__).resolve().parent
EXPECTED = {"answer": "answer", "contact": "answer", "escalate": "escalate", "out": "reply"}
LABEL = {"answer": "لها جواب", "contact": "وسيلة تواصل مع مدرّس", "escalate": "يجب تحويلها", "out": "خارج النطاق"}


def cites_gold(result, q, searcher) -> bool:
    titles = {s["title"] for s in result.sources}
    return any(c.title in titles and is_gold(c, q) for c in searcher.chunks)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("dev", "test"), default="test")
    ap.add_argument("--delay", type=float, default=4.5, help="ثوانٍ بين الأسئلة مع Gemini، احتراماً لحد الخطة المجانية")
    args = ap.parse_args()
    model = connect()
    questions = [q for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8")) if q["split"] == args.split]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        orchestrator = Orchestrator(Store(Path(tmp) / "eval.db"), model=model, today=TODAY)
        for q in questions:
            user = orchestrator.store.add_user(f"q{q['id']}", "طالب تجريبي", "x")     # حساب لكل سؤال: لا سياق بينها
            started = time.perf_counter()
            r = orchestrator.ask(user, q["q"])
            rows.append({"q": q, "r": r, "seconds": time.perf_counter() - started,
                         "routed": r.action == EXPECTED[q["type"]],
                         "sourced": r.action == "answer" and q["type"] == "answer" and cites_gold(r, q, orchestrator.searcher)})
            if model:
                time.sleep(args.delay)
    engine = f"Gemini ({model.model})" if model else "القواعد المحلية (بلا مفتاح Gemini)"
    lines = [f"# تقييم النظام: {'أسئلة الاختبار' if args.split == 'test' else 'أسئلة الضبط'}", "",
             f"المحرّك: {engine}. تاريخ التجربة الثابت: {TODAY:%d/%m/%Y}.", "",
             "| النوع | العدد | القرار الصحيح |", "|---|---|---|"]
    for kind, label in LABEL.items():
        group = [x for x in rows if x["q"]["type"] == kind]
        if group:
            lines.append(f"| {label} | {len(group)} | {sum(x['routed'] for x in group)} |")
    answered = [x for x in rows if x["r"].action == "answer" and x["q"]["type"] != "contact"]
    good = sum(x["sourced"] for x in answered)
    lines += ["", f"- الأجوبة التي استشهدت بالمقطع الصحيح: {good} من {len(answered)}",
              f"- متوسط زمن الرد: {sum(x['seconds'] for x in rows) / len(rows):.2f} ثانية", "", "## التفاصيل", "",
              "| # | السؤال | المتوقع | الناتج | المصدر الصحيح |", "|---|---|---|---|---|"]
    lines += [f"| {x['q']['id']} | {x['q']['q']} | {EXPECTED[x['q']['type']]} | "
              f"{x['r'].action}{'' if x['routed'] else ' ✗'} | "
              f"{('نعم' if x['sourced'] else 'لا') if x['r'].action == 'answer' else ''} |" for x in rows]
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / f"system_{args.split}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (out / "manual_review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["#", "السؤال", "الجواب", "المصدر", "الرابط", "صحيح؟ (العضوة 1)", "صحيح؟ (العضوة 2)", "المصدر يدعمه؟"])
        for x in answered:
            s = x["r"].sources
            w.writerow([x["q"]["id"], x["q"]["q"], x["r"].message, " | ".join(i["title"] for i in s),
                        " | ".join(i["url"] or "" for i in s), "", "", ""])
    print("\n".join(lines))


if __name__ == "__main__":
    main()
