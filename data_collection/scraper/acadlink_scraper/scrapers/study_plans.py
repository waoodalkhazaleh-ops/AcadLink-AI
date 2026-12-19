"""الخطط الدراسية من web2/plan.

1) sec_list.jsp?fac_no=9 → التخصصات (بما فيها القديمة) — تُكتشف تلقائياً.
2) plan_mat.jsp?a=<كلية>&b=<تخصص>&c=<سنة>&... → جدول الخطة.
   كل مجموعة تبدأ بصف "plan-group-banner" (مثل: متطلبات الجامعة الاجبارية — 18 ساعة)،
   ثم صفوف "plan-course-row" لكل مساق.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from ..text import clean_text, normalize_ar
from .common import Context, soup_of
from .departments import parse_web2_dept_options

DATASET = "study_plans"


def parse_plan(html: str) -> list[dict]:
    soup = soup_of(html)
    table = soup.find("table", class_="plan-table")
    if table is None:
        return []
    body = table.find("tbody") or table
    out, group, group_desc, group_hours, notes = [], None, None, None, []
    for tr in body.find_all("tr", recursive=False):
        cls = tr.get("class") or []
        if "plan-group-banner" in cls:
            h4 = tr.find("h4")
            group = clean_text(h4.get_text()) if h4 else None
            full = clean_text(tr.get_text(" ")) or ""
            group_desc = clean_text(full.replace(group or "", "", 1))
            m = re.search(r"\((\d+)\)", full)
            group_hours = int(m.group(1)) if m else None
        elif "plan-course-row" in cls:
            tds = [clean_text(td.get_text(" ")) for td in tr.find_all("td")]
            tds += [None] * (5 - len(tds))
            out.append({"requirement_group": group, "group_description": group_desc,
                        "group_required_hours": group_hours, "course_code": tds[0], "course_name": tds[1],
                        "credit_hours": int(tds[2]) if tds[2] and tds[2].isdigit() else tds[2],
                        "prerequisite": tds[3] if tds[3] not in (None, "-", "—") else None,
                        "delivery_mode": tds[4], "is_remedial": False})
        elif "plan-note-row" in cls:
            for h3 in tr.find_all("h3", recursive=True):
                if h3.find_parent("caption"):
                    continue
                t = clean_text(h3.get_text(" "))
                if t:
                    notes.append(t)
            rem = tr.find("table", class_="remedial-table")
            if rem:
                for r in rem.find_all("tr"):
                    if "remedial-head" in (r.get("class") or []):
                        continue
                    tds = [clean_text(td.get_text(" ")) for td in r.find_all("td")]
                    if len(tds) >= 3 and tds[0]:
                        out.append({"requirement_group": "المساقات الاستدراكية", "group_description": None,
                                    "group_required_hours": None, "course_code": tds[0], "course_name": tds[1],
                                    "credit_hours": int(tds[2]) if tds[2] and tds[2].isdigit() else tds[2],
                                    "prerequisite": tds[3] if len(tds) > 3 and tds[3] not in (None, "-", "—") else None,
                                    "delivery_mode": None, "is_remedial": True})
    for r in out:
        r["plan_notes"] = notes or None
    return out


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    fac = str(ctx.cfg["college"]["web2_faculty_no"])
    sl_url = f"{src['sec_list_url']}?fac_no={fac}"
    try:
        r = ctx.session.get(sl_url)
        ctx.store.save_raw(DATASET, sl_url, r.text, f"plan_sec_list_fac{fac}")
        specs = parse_web2_dept_options(r.text)
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, sl_url, str(e))
        return []
    years = [ctx.term.start_year if y == "auto" else int(y) for y in src.get("plan_years", ["auto"])]
    records = []
    for spec in specs:
        for year in years:
            college_name = ctx.cfg["project"]["source_authority"].split(" - ")[-1]
            url = (f"{src['plan_url']}?a={fac}&b={spec['code']}&c={year}"
                   f"&d={quote(college_name)}&e={quote(spec['name'])}&f=0&g=0")
            try:
                rows = parse_plan(ctx.get_html(DATASET, url, f"plan_{spec['code']}_{year}"))
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, url, str(e))
                continue
            if not rows:
                ctx.fail(DATASET, url, f"لا توجد خطة منشورة لتخصص {spec['name']} ({spec['code']}) لسنة {year}")
                continue
            for row in rows:
                key = f"{spec['code']}-{year}-{row['course_code']}-{normalize_ar(row['requirement_group'] or '')}"
                records.append(ctx.record(
                    DATASET, record_key=key, title=f"خطة {spec['name']} {year}: {row['course_code']} {row['course_name']}",
                    source_url=url, academic_year=f"{year}/{year + 1}",
                    data={**row, "specialization_code": spec["code"], "specialization_name": spec["name"],
                          "plan_year": year}))
    return records
