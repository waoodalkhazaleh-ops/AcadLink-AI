"""وصف المساقات لكل قسم: /ar/college-departments/<slug>/course-descriptions"""
from __future__ import annotations

import re

from ..text import clean_text
from .common import Context, soup_of

DATASET = "course_descriptions"


def parse_course_descriptions(html: str) -> list[dict]:
    soup = soup_of(html)
    out = []
    for card in soup.select("article.cd-card"):
        num = card.select_one(".cd-card-number")
        name = card.select_one(".cd-card-name")
        hours = year = prereq = None
        for chip in card.select(".cd-meta-chip"):
            t = clean_text(chip.get_text(" ")) or ""
            if "cd-meta-chip--prereq" in (chip.get("class") or []):
                v = clean_text(t.split(":", 1)[-1])
                prereq = None if v in (None, "—", "-") else v
            elif "ساع" in t:
                m = re.search(r"\d+", t)
                hours = int(m.group(0)) if m else None
            elif "السنة" in t:
                m = re.search(r"\d{4}", t)
                year = int(m.group(0)) if m else None
        desc = card.select_one(".cd-intro-text")
        out.append({
            "course_code": clean_text(num.get_text()) if num else None,
            "course_name": clean_text(name.get_text()) if name else None,
            "credit_hours": hours,
            "plan_year": year,
            "prerequisite": prereq,
            "description": clean_text(desc.get_text(" ")) if desc else None,
        })
    return out


def run(ctx: Context) -> list[dict]:
    records = []
    for d in ctx.departments:
        if not d.get("department_url"):
            continue
        url = d["department_url"] + "/course-descriptions"
        try:
            items = parse_course_descriptions(ctx.get_html(DATASET, url, f"{d['department_slug']}_course_descriptions"))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not items:
            ctx.fail(DATASET, url, "لا توجد بطاقات مساقات في الصفحة")
            continue
        for it in items:
            records.append(ctx.record(
                DATASET, record_key=f"{d['department_slug']}-{it['course_code']}-{it['plan_year']}",
                title=f"{it['course_code']} {it['course_name']}", source_url=url,
                language="en" if it["description"] and it["description"].isascii() else "ar",
                data={**it, "department_name": d["department_name"], "department_slug": d["department_slug"]}))
    return records
