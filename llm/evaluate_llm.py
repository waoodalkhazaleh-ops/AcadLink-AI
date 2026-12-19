"""تقييم أجوبة الـ LLM.

التشغيل (من المجلد الرئيسي للمشروع):
    python -m llm.evaluate_llm                # كل الأسئلة من الأول (بيمسح نتائج المرة الماضية)
    python -m llm.evaluate_llm --start 11     # بيكمّل من السؤال 11 (بيحتفظ بنتائج 1–10)
    python -m llm.evaluate_llm --limit 3      # أول 3 من كل ملف (تجربة سريعة)
    python -m llm.evaluate_llm --sleep 6      # ثواني بين كل سؤال (عشان حد الطلبات المجاني)

الأسئلة:
  retrieval/eval_set.jsonl   (ملف وعود — بنقرأه بس) ← الجواب لازم يطلع ومستشهد بالمصدر الصح
  llm/eval_extra.jsonl       ← أسئلة لازم يطلع فيها تصعيد (NEEDS_HUMAN) بدل تخمين

الفحص التلقائي:
  answered        الجواب طلع (مش تصعيد ومش خطأ)
  cited           الجواب فيه أرقام مصادر
  right_source    المصدر الصح (expected_title) من ضمن المصادر المستشهد فيها
  escalated_ok    بأسئلة eval_extra: السؤال تصعّد بدل ما ينجاوب

النتائج بتنحفظ بعد كل سؤال بـ llm/eval_results/results.jsonl، فإذا وقف بالنص ما بتضيع.
إذا صار خطأين اتصال ورا بعض (مثلاً خلص الحد اليومي) بيوقف لحاله وبيحكيلك من وين تكمّلي.

"هل الجواب صح؟" ما بنقدر نفحصه تلقائياً لأن eval_set ما فيه الأجوبة الصح،
عشان هيك بيطلع ملف llm/eval_results/review.csv — افتحيه بالإكسل وعبّي عمود human_correct (صح / غلط).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from llm.answerer import answer  # noqa: E402  (بيضيف مسار preprocessing عن طريق retriever)
from arabic_text import normalize  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "eval_results"
PROGRESS = OUT / "results.jsonl"
MAX_ERRORS_IN_ROW = 2

COLS = ["#", "set", "question", "expected", "model", "answer", "cited_sources", "needs_human", "escalation_reason",
        "error", "answered", "cited", "right_source", "escalated_ok", "auto_pass",
        "human_correct", "notes"]


def _load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _yes(b: bool) -> str:
    return "✅" if b else "❌"


def _evaluate_one(i: int, kind: str, c: dict) -> dict:
    r = answer(c["question"])
    cited_titles = [s["title"] or "" for s in r["sources"]]
    row = {"#": i, "set": kind, "question": c["question"],
           "expected": c.get("expected_title") or c.get("expect"), "model": r["model"] or "",
           "answer": r["answer"] or "", "cited_sources": " | ".join(f"[{s['n']}] {s['title']}" for s in r["sources"]),
           "needs_human": r["needs_human"], "escalation_reason": r["escalation_reason"] or "",
           "error": r["error"] or ""}
    if kind == "main":
        want = normalize(c["expected_title"])
        row["answered"] = r["answer"] is not None
        row["cited"] = bool(r["sources"])
        row["right_source"] = any(want in normalize(t) for t in cited_titles)
        row["auto_pass"] = row["answered"] and row["cited"] and row["right_source"]
    else:
        row["escalated_ok"] = r["needs_human"]
        row["auto_pass"] = row["escalated_ok"]
    row["human_correct"] = ""      # تعبّيه هالة بإيدها
    row["notes"] = c.get("note", "")
    return row


def _write_reports(rows: list[dict], total: int) -> None:
    rows = sorted(rows, key=lambda x: x["#"])
    main_rows = [x for x in rows if x["set"] == "main"]
    extra_rows = [x for x in rows if x["set"] == "extra"]
    errors = sum(1 for x in rows if x["error"])
    models = sorted({x["model"] for x in rows if x["model"]})

    def frac(xs, key):
        return f"{sum(1 for x in xs if x.get(key))}/{len(xs)}" if xs else "-"

    summary = [
        f"- النموذج: **{'، '.join(models) or 'غير معروف'}**",
        f"- الأسئلة اللي انفحصت: **{len(rows)} من {total}**",
        f"- أسئلة eval_set: **{len(main_rows)}** — جاوب: **{frac(main_rows, 'answered')}**، "
        f"مستشهد: **{frac(main_rows, 'cited')}**، المصدر الصح: **{frac(main_rows, 'right_source')}**",
        f"- أسئلة التصعيد (eval_extra): **{len(extra_rows)}** — تصعّد صح: **{frac(extra_rows, 'escalated_ok')}**",
        f"- أخطاء اتصال بالنموذج: **{errors}**",
    ]
    if len(models) > 1:
        summary.append("- ⚠ النتائج من أكثر من نموذج — الأفضل تعيدي التقييم كامل بدون --start")
    lines = ["# تقييم أجوبة الـ LLM", "", *summary, "",
             "صحة الجواب نفسه بتنراجع بإيد: `llm/eval_results/review.csv` (عمود human_correct).", "",
             "| # | السؤال | جاوب؟ | مستشهد؟ | المصدر الصح؟ / تصعيد صح؟ | ملاحظة |",
             "|---|---|---|---|---|---|"]
    for x in rows:
        note = x["escalation_reason"] or x["error"]
        if x["set"] == "main":
            lines.append(f"| {x['#']} | {x['question']} | {_yes(x['answered'])} | {_yes(x['cited'])} | "
                         f"{_yes(x['right_source'])} | {note} |")
        else:
            lines.append(f"| {x['#']} | {x['question']} | - | - | {_yes(x['escalated_ok'])} | {note} |")

    OUT.mkdir(exist_ok=True)
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with (OUT / "review.csv").open("w", encoding="utf-8-sig", newline="") as f:   # utf-8-sig عشان الإكسل يقرأ العربي
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print("\n" + "\n".join(summary))
    print(f"التقرير: {OUT / 'report.md'}\nملف المراجعة: {OUT / 'review.csv'}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--sleep", type=float, default=4.0, help="ثواني بين الأسئلة (الافتراضي 4)")
    ap.add_argument("--limit", type=int, default=0, help="عدد الأسئلة من كل ملف (0 = الكل)")
    ap.add_argument("--start", type=int, default=1, help="رقم السؤال اللي بنبلّش منه (الافتراضي 1)")
    args = ap.parse_args()

    main_set = _load(ROOT / "retrieval" / "eval_set.jsonl")
    extra_set = _load(HERE / "eval_extra.jsonl")
    if args.limit:
        main_set, extra_set = main_set[:args.limit], extra_set[:args.limit]
    cases = [("main", c) for c in main_set] + [("extra", c) for c in extra_set]
    total = len(cases)

    # النتائج القديمة: بنحتفظ فيها بس إذا بنكمّل (--start أكبر من 1)
    OUT.mkdir(exist_ok=True)
    done: dict[int, dict] = {}
    if args.start > 1 and PROGRESS.exists():
        for line in PROGRESS.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row["#"] < args.start:
                    done[row["#"]] = row
    PROGRESS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done.values()), encoding="utf-8")

    errors_in_row, stopped_at = 0, None
    try:
        for i, (kind, c) in enumerate(cases, 1):
            if i < args.start:
                continue
            row = _evaluate_one(i, kind, c)
            done[i] = row
            with PROGRESS.open("a", encoding="utf-8") as f:          # حفظ فوري بعد كل سؤال
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{i:>2}/{total} {_yes(row['auto_pass'])} {c['question']}"
                  + (f"  ({row['escalation_reason'] or row['error']})" if not row["answer"] else ""))

            errors_in_row = errors_in_row + 1 if row["error"] else 0
            if errors_in_row >= MAX_ERRORS_IN_ROW:
                stopped_at = i - MAX_ERRORS_IN_ROW + 1
                break
            if i < total and not row["error"] and row["escalation_reason"] != "no_retrieval_match":
                time.sleep(args.sleep)     # بس لما ناديها للنموذج
    except KeyboardInterrupt:
        stopped_at = max(done) + 1 if done else args.start
        print("\nوقّفتيه بإيدك.")

    if stopped_at:
        # أسئلة الخطأ ما بنحسبها، عشان لما تكمّلي تنعاد
        for n in [n for n in done if n >= stopped_at]:
            del done[n]
        PROGRESS.write_text("".join(json.dumps(done[n], ensure_ascii=False) + "\n" for n in sorted(done)),
                            encoding="utf-8")
        print(f"\n⚠ التقييم وقف. لما تكمّلي (مثلاً بعد ما يرجع الحد اليومي) شغّلي:\n"
              f"    python -m llm.evaluate_llm --start {stopped_at}")

    if done:
        _write_reports(list(done.values()), total)


if __name__ == "__main__":
    main()
