"""إدخال المصادر المأخوذة يدوياً من data/manual/<الفصل>/ إلى مخرجات الجمع data/scraped/<الفصل>/.

قاعدة الإنقاذ: أي مصدر رسمي لم ينجح جمعه آلياً نأخذه يدوياً ونسجّل رابطه وتاريخه.
السجلات تُبنى بنفس دوال الـ scraper، فلا يختلف شكلها عن السجلات الآلية.

    python scraper/import_manual.py            # آخر فصل
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from acadlink_scraper.metadata import make_record  # noqa: E402
from acadlink_scraper.pipeline import load_config  # noqa: E402
from acadlink_scraper.scrapers.common import parse_ar_date  # noqa: E402
from acadlink_scraper.scrapers.course_schedule import DAY_MAP, NOT_ASSIGNED, split_mode, to_24h  # noqa: E402
from acadlink_scraper.storage import TermStore  # noqa: E402
from acadlink_scraper.term import parse_term  # noqa: E402
from acadlink_scraper.text import normalize_ar  # noqa: E402

DATA = HERE.parent / "data"
COLLECTED = "2026-12-25"
CAL_URL = "https://aabu.edu.jo/ar/pages/academiccalendar.aspx"
PLAN_URL = "https://web2.aabu.edu.jo/plan/plan_mat.jsp?a=9&b=908&c={year}&f=0&g=0"
SCHEDULE_URL = "https://web2.aabu.edu.jo/nara/reg/MatProgram/mat_program_main.jsp"
SEMESTERS = {"S1": "الفصل الأول", "S2": "الفصل الثاني", "S3": "الفصل الصيفي"}


class Importer:
    def __init__(self, folder: Path):
        self.folder = folder
        self.term = parse_term(folder.name)
        self.store = TermStore(DATA / "scraped", folder.name)
        self.authority = load_config(HERE / "config.yaml")["project"]["source_authority"]

    def record(self, dataset: str, category: str, **kw) -> dict:
        r = make_record(dataset=dataset, term=self.term, source_authority=self.authority, category=category, **kw)
        r["collection_method"], r["collection_date"] = "manual_download", COLLECTED
        return r

    def calendar(self, path: Path) -> list[dict]:
        out = []
        year = self.term.start_year
        for line in path.read_text(encoding="utf-8").splitlines():
            sem, event, start, end = (line.split("\t") + ["", ""])[:4]
            term = f"{year}-{year + 1}_{sem}"
            rec = self.record("academic_calendar", "academic_calendar", title=event, source_url=CAL_URL,
                              record_key=f"بكالوريوس-{sem}-{normalize_ar(event)[:90]}",
                              data={"event": event, "start_date": parse_ar_date(start), "end_date": parse_ar_date(end),
                                    "semester_name": SEMESTERS[sem], "level_name": "بكالوريوس",
                                    "academic_year_start": year})
            rec["term"] = term
            out.append(rec)
        return out

    def plan(self, path: Path) -> list[dict]:
        year = int(re.search(r"_(\d{4})\.", path.name)[1])
        rows = self.store.load_dataset("study_plans") or []
        rows = [r for r in rows if not (r["specialization_code"] == "908" and r["plan_year"] == year)]
        group, hours = None, None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                group, hours = line[1:].rsplit("|", 1)
                continue
            code, name, credit, pre, mode = line.split("|")
            rows.append(self.record(
                "study_plans", "study_plan", title=f"خطة علم البيانات والذكاء الاصطناعي {year}: {code} {name}",
                record_key=f"908-{year}-{code}-{normalize_ar(group)}", source_url=PLAN_URL.format(year=year),
                academic_year=f"{year}/{year + 1}",
                data={"requirement_group": group, "group_description": f"يخصص لها ({hours}) ساعة معتمدة",
                      "group_required_hours": int(hours), "course_code": code, "course_name": name,
                      "credit_hours": int(credit), "prerequisite": pre or None, "delivery_mode": mode,
                      "is_remedial": False, "plan_notes": None, "specialization_code": "908",
                      "specialization_name": "علم البيانات والذكاء الاصطناعي", "plan_year": year}))
        return rows

    def schedule(self, path: Path) -> list[dict]:
        rows = {(r["course_code"], str(r["section"])): r for r in self.store.load_dataset("course_schedule") or []}
        dept = {r["department_code"]: r["department_name"] for r in rows.values()}
        label = next(iter(rows.values()))["semester_label"]
        closed: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("!"):
                closed = set(line[1:].split())
            elif line.startswith("-"):
                rows.pop(tuple(line[1:].split("|")), None)
            else:
                code, sec, name, credit, start, end, days, teacher, room, mode = line.split("|")
                rows[(code, sec)] = self.record(
                    "course_schedule", "course_schedule", title=f"{code} {name} - شعبة {sec}",
                    record_key=f"{code}-S{sec}", source_url=SCHEDULE_URL,
                    data={"course_code": code, "course_name": name, "section": sec, "credit_hours": int(credit),
                          "time_start": start, "time_end": end, "days_raw": days, "instructor": teacher, "room": room,
                          "delivery_mode": mode, "remarks": None, "department_code": code[:3],
                          "department_name": dept.get(code[:3]), "semester_label": label})
        for (code, sec), r in rows.items():       # توحيد كل السجلات مع القراءة الجديدة للأعمدة
            mode = split_mode(r["delivery_mode"])
            mode["audience"] = mode["audience"] or r.get("audience")
            r.update(mode, is_closed=f"{code}-{sec}" in closed)
            r["days"] = [DAY_MAP.get(d, d) for d in r["days_raw"].split()]
            r["time_start_24h"], r["time_end_24h"] = to_24h(r["time_start"]), to_24h(r["time_end"])
            r["instructor"] = None if r["instructor"] in NOT_ASSIGNED else r["instructor"]
            r["collection_date"] = COLLECTED       # كل الشعب قورنت بالموقع في هذا التاريخ
        return list(rows.values())

    def run(self) -> None:
        jobs = [("academic_calendar", self.calendar, "calendar_*.tsv"), ("study_plans", self.plan, "plan_*.txt"),
                ("course_schedule", self.schedule, "schedule_changes_*.txt")]
        for dataset, reader, pattern in jobs:
            for path in sorted(self.folder.glob(pattern)):
                records = reader(path)
                self.store.write_dataset(dataset, records)
                self.store.mark_done(dataset, len(records))
                print(f"{dataset}: {len(records)} سجل من {path.name}")
        self.store.flush()


FEE_LABELS = {"البكالوريوس / موازي": ["الكلية", "التخصص", "البرنامج الموازي اردني", "عدد الساعات",
                                     "رسوم القبول تدفع لمرة واحدة", "رسوم فصلية",
                                     "رسوم بكالوريوس البرنامج الموازي / اردني"]}


def repair_fee_headers(term_dir: Path) -> None:
    """جدول الموازي حُفظ قبل إصلاح قراءة العناوين (col_1, col_2...) → نعيد تسمية أعمدته ونُبقي صفوف كليتنا."""
    path = term_dir / "fees.json"
    rows, out = json.loads(path.read_text(encoding="utf-8")), []
    for r in rows:
        names = FEE_LABELS.get(r["table_title"])
        if names and "col_1" in r["values"]:
            if "تكنولوجيا المعلومات" not in (r["values"]["col_1"] or ""):
                continue
            r["values"] = dict(zip(names, r["values"].values()))
            r.update(college=r["values"]["الكلية"], specialization=r["values"]["التخصص"], has_college_column=True,
                     columns_matched_header=True, notes=None, program_row=None,
                     document_title=f"{r['table_title']}: {r['values']['التخصص']}")
            r["record_key"] = "-".join(normalize_ar(x) for x in (r["table_title"], r["college"], r["specialization"]))
        out.append(r)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    TermStore._write_csv(path.with_suffix(".csv"), out)
    print(f"fees: {len(out)} سجل")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    folder = sorted(p for p in (DATA / "manual").iterdir() if p.is_dir())[-1]
    Importer(folder).run()
    repair_fee_headers(DATA / "scraped" / folder.name)
