"""اكتشاف أقسام الكلية تلقائياً — بدون أي قائمة ثابتة في الكود.

مصدران يُدمجان:
1) web2 (نظام التسجيل): dept_list.jsp?fac_no=9 → رمز القسم (901, 908...) واسمه
2) الموقع الجديد: sitemap.xml → كل صفحات /ar/college-departments/<slug>
   → نفتح كل صفحة ونأخذ فقط الأقسام اللي الـ breadcrumb فيها يشير لكلية IT.
أي قسم جديد يُضاف للموقع سيظهر تلقائياً في التشغيل التالي.
"""
from __future__ import annotations

import re

from ..text import clean_text, normalize_ar
from .common import Context, soup_of

DATASET = "departments"


def parse_web2_dept_options(html: str) -> list[dict]:
    """<select> من dept_list.jsp أو sec_list.jsp → [{code, name}] (بدون 'الكل' والمعلّق عليه)."""
    soup = soup_of(html)  # lxml يتجاهل <!-- --> تلقائياً، فالأقسام المعطّلة ما بتظهر
    out = []
    for o in soup.find_all("option"):
        code = (o.get("value") or "").strip()
        name = clean_text(o.get_text())
        if code and code != "0" and code.isdigit() and name:
            out.append({"code": code, "name": name})
    return out


def sitemap_department_urls(xml: str, host_rewrite: tuple[str, str] | None) -> list[str]:
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)
    out = []
    for u in urls:
        if host_rewrite:
            u = u.replace(host_rewrite[0], host_rewrite[1])
        if re.search(r"/ar/college-departments/[^/]+/?$", u) and u not in out:
            out.append(u.rstrip("/"))
    return out


def parse_department_page(html: str) -> dict:
    """الاسم (h1) ورابط الكلية من الـ breadcrumb."""
    soup = soup_of(html)
    h1 = soup.find("h1", class_="dept-hero-title") or soup.find("h1")
    college_href = None
    bc = soup.find(class_="breadcrumb")
    if bc:
        a = bc.find("a", href=re.compile(r"/ar/college/"))
        college_href = a["href"] if a else None
    return {"name": clean_text(h1.get_text()) if h1 else None, "college_href": college_href}


def _match(web2: list[dict], name: str | None) -> dict | None:
    if not name:
        return None
    n = normalize_ar(name)
    for d in web2:
        w = normalize_ar(d["name"])
        if w == n:
            return d
    for d in web2:  # احتياط: احتواء (مثل "نظم المعلومات" ⊂ "نظم المعلومات الحاسوبية")
        w = normalize_ar(d["name"])
        if w in n or n in w:
            return d
    return None


def run(ctx: Context) -> list[dict]:
    cfg = ctx.cfg
    fac = str(cfg["college"]["web2_faculty_no"])
    college_slug = cfg["college"]["slug"]

    web2 = []
    url = cfg["sources"]["course_schedule"]["dept_list_url"]
    try:
        r = ctx.session.post(url, {"fac_no": fac})
        ctx.store.save_raw(DATASET, url, r.text, f"web2_dept_list_fac{fac}")
        web2 = parse_web2_dept_options(r.text)
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, url, f"قائمة أقسام web2: {e}")

    site_depts = []
    sm_url = cfg["sites"]["sitemap"]
    try:
        xml = ctx.session.get(sm_url).text
        rw = tuple(cfg["sites"].get("sitemap_host_rewrite") or []) or None
        candidates = sitemap_department_urls(xml, rw)
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, sm_url, f"sitemap: {e}")
        candidates = []
    for u in candidates:
        try:
            html = ctx.session.get(u).text
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, u, str(e))
            continue
        info = parse_department_page(html)
        if info["college_href"] and college_slug in info["college_href"]:
            ctx.page_cache[u] = html
            ctx.store.save_raw(DATASET, u, html)
            site_depts.append({"slug": u.rsplit("/", 1)[-1], "url": u, "name": info["name"]})

    records, used = [], set()
    for d in site_depts:
        m = _match(web2, d["name"])
        if m:
            used.add(m["code"])
        records.append(ctx.record(
            DATASET, record_key=f"dept-{m['code']}" if m else d["slug"], title=f"قسم {d['name']}", source_url=d["url"],
            data={"department_slug": d["slug"], "department_name": d["name"],
                  "web2_code": m["code"] if m else None, "web2_name": m["name"] if m else None,
                  "department_url": d["url"]},
            notes=None if m else "لم يُطابَق مع رمز قسم في web2 — يحتاج مراجعة"))
    for d in web2:
        if d["code"] not in used:
            records.append(ctx.record(
                DATASET, record_key=f"dept-{d['code']}", title=f"قسم {d['name']}", source_url=url,
                data={"department_slug": None, "department_name": d["name"], "web2_code": d["code"],
                      "web2_name": d["name"], "department_url": None},
                notes="موجود في نظام التسجيل web2 فقط ولم تُعثر له صفحة في الموقع الجديد"))
    ctx.departments = records
    return records
