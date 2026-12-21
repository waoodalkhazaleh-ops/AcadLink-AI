"""اكتشاف الأقسام — الموقع القديم.

صفحة الكلية /AR/collegesandinstitutes/IT/Pages/default.aspx فيها روابط لكل قسم:
    /AR/collegesandinstitutes/IT/Departments/<CODE>/Pages/default.aspx
نفتح كل قسم ونأخذ اسمه (<title>) وروابط صفحاته (الهيئة التدريسية، اللجان، اتصل بنا، النماذج...).
ثم نطابقه مع رمز القسم في web2 (901، 908...).
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..common import Context
from ..departments import _match, parse_web2_dept_options
from . import sp_title

DATASET = "departments"
_DEPT_RE = re.compile(r"/collegesandinstitutes/it/departments/([^/]+)/pages/default\.aspx", re.I)

# كلمة مميزة في رابط كل صفحة فرعية داخل القسم
SUBPAGES = {
    "staff_url": "departmentstaff",
    "committees_url": "boardandcommitees",
    "contact_url": "contactus",
    "forms_url": "forms.aspx",
    "head_message_url": "deanmessage",
    "about_url": "about-department",
}


def find_department_links(college_html: str, base: str) -> list[tuple[str, str]]:
    """[(code, url)] بدون تكرار."""
    out, seen = [], set()
    for a in BeautifulSoup(college_html, "lxml").find_all("a", href=True):
        m = _DEPT_RE.search(a["href"].strip())
        if m and m.group(1).lower() not in seen:
            seen.add(m.group(1).lower())
            out.append((m.group(1), urljoin(base, a["href"].strip())))
    return out


def find_subpages(dept_html: str, base: str) -> dict:
    links = [a["href"].strip() for a in BeautifulSoup(dept_html, "lxml").find_all("a", href=True)]
    out = {}
    for key, needle in SUBPAGES.items():
        for h in links:
            if needle in h.lower() and "/departments/" in h.lower():
                out[key] = urljoin(base, h)
                break
        else:
            out[key] = None
    return out


def run(ctx: Context) -> list[dict]:
    cfg, lg = ctx.cfg, ctx.cfg["legacy"]
    fac = str(cfg["college"]["web2_faculty_no"])
    web2, url = [], cfg["sources"]["course_schedule"]["dept_list_url"]
    try:
        r = ctx.session.post(url, {"fac_no": fac})
        ctx.store.save_raw(DATASET, url, r.text, f"web2_dept_list_fac{fac}")
        web2 = parse_web2_dept_options(r.text)
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, url, f"قائمة أقسام web2: {e}")

    college_url = lg["college_url"]
    try:
        links = find_department_links(ctx.get_html(DATASET, college_url, "college_home"), college_url)
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, college_url, f"صفحة الكلية: {e}")
        links = []
    if not links:
        ctx.fail(DATASET, college_url, "لم يُعثر على روابط أقسام في صفحة الكلية")

    records, used = [], set()
    for code, durl in links:
        try:
            html = ctx.get_html(DATASET, durl, f"dept_{code}_home")
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, durl, str(e))
            continue
        name = sp_title(html)
        m = _match(web2, name)
        if m:
            used.add(m["code"])
        sub = find_subpages(html, durl)
        key = f"dept-{m['code']}" if m else f"dept-{code.lower()}"
        records.append(ctx.record(
            DATASET, record_key=key, title=f"قسم {name}", source_url=durl,
            notes=None if m else "لم يُطابَق مع رمز قسم في web2 — يحتاج مراجعة",
            data={"department_slug": code, "department_name": name, "web2_code": m["code"] if m else None,
                  "web2_name": m["name"] if m else None, "department_url": durl, **sub}))
    for d in web2:
        if d["code"] not in used:
            records.append(ctx.record(
                DATASET, record_key=f"dept-{d['code']}", title=f"قسم {d['name']}", source_url=url,
                notes="موجود في نظام التسجيل web2 فقط ولم تُعثر له صفحة في موقع الكلية",
                data={"department_slug": None, "department_name": d["name"], "web2_code": d["code"],
                      "web2_name": d["name"], "department_url": None, **{k: None for k in SUBPAGES}}))
    ctx.departments = records
    return records
