"""قائمة مساقات القسم — الموقع القديم:
    /ar/collegesandinstitutes/it/departments/cs/pages/coursedescription.aspx?facno=9&deptid=<رمز القسم>
(رابط القائمة في موقع قسمنا يشير لـ deptid=901 بالغلط، لذلك نبني الرابط من رمز web2 للقسم.)
الصفحة فيها: رقم المساق، الاسم، الساعات. لا يوجد نص وصف (ملف PDF غير مرفوع: href="#").
"""
from __future__ import annotations

from ...text import clean_text
from ..common import Context
from . import sp_main

DATASET = "course_descriptions"


def parse_course_list(html: str) -> list[dict]:
    out = []
    table = sp_main(html).select_one("table.course-list-table")
    if not table:
        return out
    for tr in table.find_all("tr"):
        if tr.find_parent("thead"):
            continue
        cells = [clean_text(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
        if len(cells) < 3 or not cells[0] or not cells[0].isdigit():
            continue
        plan = tr.find("a", href=True)
        out.append({"course_code": cells[0], "course_name": cells[1],
                    "credit_hours": int(cells[2]) if cells[2] and cells[2].isdigit() else cells[2],
                    "extra_column": cells[3] if len(cells) > 3 and cells[3] not in (None, "null") else None,
                    "syllabus_url": plan["href"] if plan and plan["href"] not in ("#", "") else None,
                    "description": None, "plan_year": None, "prerequisite": None})
    return out


def run(ctx: Context) -> list[dict]:
    tmpl = ctx.cfg["legacy"]["course_list_url"]
    fac = ctx.cfg["college"]["web2_faculty_no"]
    records = []
    for d in ctx.departments:
        if not d.get("web2_code"):
            continue
        url = tmpl.format(fac=fac, dept=d["web2_code"])
        try:
            items = parse_course_list(ctx.get_html(DATASET, url, f"courses_{d['web2_code']}"))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not items:
            ctx.fail(DATASET, url, f"لا توجد مساقات منشورة لقسم {d['department_name']}")
            continue
        for it in items:
            records.append(ctx.record(DATASET, record_key=f"{d['web2_code']}-{it['course_code']}",
                                      title=f"{it['course_code']} {it['course_name']}", source_url=url,
                                      data={**it, "department_name": d["department_name"], "department_slug": d["department_slug"]},
                                      notes="الموقع القديم ينشر الرقم والاسم والساعات فقط (بدون نص وصف)"))
    return records
