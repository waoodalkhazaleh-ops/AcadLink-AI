"""تحديد الفصل الدراسي الحالي (مثل 2026-2027_S2).

الأولوية:
1) القيمة اللي تعطيها يدوياً: --term 2026-2027_S1
2) عنوان جريدة المواد في web2 ("الفصل الدراسي الثاني 2026 / 2027") — هذا المصدر الرسمي
3) تقدير من التاريخ (احتياطي فقط ويُكتب في السجل إنه تقدير)
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

SEMESTERS = {"الاول": "S1", "الأول": "S1", "الثاني": "S2", "الصيفي": "S3"}
SEMESTER_NAMES_AR = {"S1": "الفصل الأول", "S2": "الفصل الثاني", "S3": "الفصل الصيفي"}

_HEADER_RE = re.compile(r"الفصل\s+(?:الدراسي\s+)?(الاول|الأول|الثاني|الصيفي)\s+(\d{4})\s*/\s*(\d{4})")
_TERM_RE = re.compile(r"^(\d{4})-(\d{4})_S([123])$")


@dataclass(frozen=True)
class Term:
    start_year: int
    end_year: int
    semester: str          # S1 / S2 / S3
    source: str            # manual / schedule_header / date_estimate

    @property
    def folder(self) -> str:
        return f"{self.start_year}-{self.end_year}_{self.semester}"

    @property
    def academic_year(self) -> str:   # نفس صيغة sources.json عند الفريق
        return f"{self.start_year}/{self.end_year}"

    @property
    def label_ar(self) -> str:
        return f"{SEMESTER_NAMES_AR[self.semester]} {self.academic_year}"


def parse_term(value: str) -> Term:
    m = _TERM_RE.match(value.strip())
    if not m:
        raise ValueError(f"صيغة الفصل غير صحيحة: {value!r} (المطلوب مثل 2026-2027_S1)")
    return Term(int(m.group(1)), int(m.group(2)), f"S{m.group(3)}", "manual")


def term_from_header(text: str) -> Term | None:
    m = _HEADER_RE.search(text or "")
    if not m:
        return None
    return Term(int(m.group(2)), int(m.group(3)), SEMESTERS[m.group(1)], "schedule_header")


def term_from_date(today: dt.date | None = None) -> Term:
    d = today or dt.date.today()
    if d.month >= 9:
        return Term(d.year, d.year + 1, "S1", "date_estimate")
    if d.month == 1:
        return Term(d.year - 1, d.year, "S1", "date_estimate")
    if d.month <= 6:
        return Term(d.year - 1, d.year, "S2", "date_estimate")
    return Term(d.year - 1, d.year, "S3", "date_estimate")
