"""ورقة مراجعة البيانات لوعود وشهد: التواريخ والأرقام مقابل الأصل.

    python data/review_sheet.py       # يكتب data/review/review.csv (يفتح في Excel)

اكتبي "نعم" في عمود reviewed لكل سطر طابق الأصل، ثم: python -m retrieval.chunker
التشغيل مرة ثانية لا يمسح ما راجعتماه، إلا إذا تغيّر نص السجل نفسه.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent
OUT = DATA / "review" / "review.csv"
FIRST = ["academic_calendar", "fees_financial", "study_plan", "course_schedule", "department_leadership"]
COLUMNS = ["reviewed", "reviewer", "note", "category", "title", "text", "source_url", "kb_id"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    old = {}
    if OUT.exists():
        with OUT.open(encoding="utf-8-sig", newline="") as f:
            old = {(r["kb_id"], r["text"]): r for r in csv.DictReader(f)}
    rows = []
    for line in (DATA / "corpus" / "documents.jsonl").open(encoding="utf-8"):
        d = json.loads(line)
        if d["effective_status"] != "Pending" or d["category"] not in FIRST or len(d["text"]) > 3000:
            continue
        if d["category"] == "course_schedule" and "\nالقسم: علم البيانات" not in d["text"]:
            continue                                   # نبدأ بشعب القسم
        before = old.get((d["kb_id"], d["text"]), {})
        rows.append({"reviewed": before.get("reviewed", ""), "reviewer": before.get("reviewer", ""),
                     "note": before.get("note", ""), **{k: d[k] for k in COLUMNS[3:]}})
    rows.sort(key=lambda r: (FIRST.index(r["category"]), r["title"]))
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} سجل للمراجعة، منها {sum(bool(r['reviewed']) for r in rows)} تمت. الملف: {OUT}")


if __name__ == "__main__":
    main()
