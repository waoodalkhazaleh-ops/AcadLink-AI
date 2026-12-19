"""الهيئة التدريسية — الموقع القديم.

قائمة القسم: .../Departments/<CODE>/Pages/departmentstaff.aspx?typecode=2&main=5&sectiontype=5
    كل عضو في <div class="author-block course-speaker">: الاسم، المنصب ("استاذ مساعد/رئيس قسم اكاديمي")،
    رابط ProfessorDetails، ورقم الموظف من اسم الصورة (human/2717.jpg).
الصفحة التعريفية: ProfessorDetails.aspx?ItemId=...
    الاسم، المنصب، الإيميل، الفرعي، روابط (ORCID/Scholar/Scopus/ResearchGate)، الأبحاث، المؤهلات، الخبرات.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from ...text import clean_text
from ..common import Context, parse_table
from . import find_email, sp_main

DATASET = "faculty_members"
LINK_IDS = {"orcidURL": "ORCID", "googlescholarURL": "Google Scholar", "scopusidURL": "Scopus",
            "researchgateLink": "ResearchGate", "linkedInURL": "LinkedIn"}


def split_position(pos: str | None) -> tuple[str | None, str | None]:
    """'استاذ مساعد/رئيس قسم اكاديمي' → ('استاذ مساعد', 'رئيس قسم اكاديمي').
    'محاضر متفرغ/براتب استاذ مساعد' ليس منصباً إدارياً → يبقى كرتبة كاملة."""
    if not pos or "/" not in pos:
        return pos, None
    rank, role = [p.strip() for p in pos.split("/", 1)]
    if role.startswith("براتب"):
        return pos, None
    return rank or None, role or None


def parse_staff_list(html: str, base: str) -> list[dict]:
    main = sp_main(html)
    out = []
    for blk in main.select("div.author-block.course-speaker"):
        a = blk.select_one("header a[href]")
        fig = [f for f in blk.find_all("figure") if "author-picture" not in (f.get("class") or [])]
        img = blk.select_one("img")
        emp = re.search(r"/human/(\d+)\.", img["src"]) if img and img.get("src") else None
        pos = clean_text(fig[0].get_text(" ")) if fig else None
        rank, role = split_position(pos)
        out.append({"name": clean_text(a.get_text(" ")) if a else None, "position": pos,
                    "academic_rank": rank, "administrative_role": role,
                    "profile_url": urljoin(base, a["href"]) if a else None,
                    "instructor_id": emp.group(1) if emp else None})
    return out


def parse_professor(html: str) -> dict:
    main = sp_main(html)
    pm = main.select_one("#page-main") or main
    name = pm.select_one("[id$=lblName]")
    pos = pm.select_one("[id$=lblProfdescription]")
    text = pm.get_text(" ")
    ext = re.search(r"فرعي\s*([\d,\s]+)", text)
    exts = [e for e in re.split(r"[,\s]+", ext.group(1)) if e] if ext else []
    links = {}
    for suffix, label in LINK_IDS.items():
        a = pm.select_one(f"a[id$={suffix}]")
        if a and a.get("href") and a["href"].strip() not in ("", "#"):
            href = a["href"].strip()
            if "_CONTROLTEMPLATES" in href:  # خطأ بالموقع: رابط نسبي → نأخذ الجزء بعد ProfessorDetails/
                href = "https://" + href.split("ProfessorDetails/", 1)[-1]
            links[label] = href
    sections = {}
    for hdr in pm.select("header[id] h2"):
        title = clean_text(hdr.get_text())
        tbl = hdr.find_parent("header").find_next("table")
        sections[title] = parse_table(tbl) if tbl else []
    research = []
    for row in sections.get("الابحاث", []):
        v = list(row.values())
        year = re.search(r"\d{4}", v[2] or "") if len(v) > 2 else None
        research.append({"title_en": v[0], "title_ar": v[1] if len(v) > 1 else None,
                         "year": int(year.group(0)) if year else None})
    return {"name": clean_text(name.get_text()) if name else None,
            "position": clean_text(pos.get_text()) if pos else None,
            "email": find_email(text), "extensions": exts, "profile_links": links,
            "qualifications": sections.get("المؤهلات العلمية") or [],
            "experience": sections.get("الخبرات العملية") or [], "research": research}


def run(ctx: Context) -> list[dict]:
    depts = [d for d in ctx.departments if d.get("staff_url")]
    if not depts:
        ctx.fail(DATASET, None, "لا توجد أقسام فيها رابط صفحة الهيئة التدريسية")
        return []
    records = []
    for d in depts:
        url = d["staff_url"]
        try:
            items = parse_staff_list(ctx.get_html(DATASET, url, f"{d['department_slug']}_staff"), url)
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not items:
            ctx.fail(DATASET, url, "لم يُعثر على أعضاء (ربما تغيّر تصميم الصفحة)")
            continue
        for it in items:
            data = {**it, "department_name": d["department_name"], "department_slug": d["department_slug"],
                    "department_code": d.get("web2_code"), "email": None, "extension": None,
                    "profile_links": {}, "research": [], "qualifications": [], "experience": []}
            notes = None
            if ctx.cfg["sources"]["faculty_members"].get("fetch_profiles") and it["profile_url"]:
                try:
                    p = parse_professor(ctx.get_html(DATASET, it["profile_url"]))
                    data.update({k: p[k] for k in ("email", "profile_links", "research", "qualifications", "experience")})
                    data["extension"] = ",".join(p["extensions"]) or None
                    if p["position"] and p["position"] != it["position"]:
                        notes = f"المنصب في الصفحة التعريفية ({p['position']}) يختلف عن القائمة ({it['position']})"
                except Exception as e:  # noqa: BLE001
                    ctx.fail(DATASET, it["profile_url"], f"الصفحة التعريفية: {e}")
            data["research_count"] = len(data["research"])
            key = f"{d.get('web2_code') or d['department_slug']}-{it['instructor_id'] or it['name']}"
            records.append(ctx.record(DATASET, record_key=key, title=f"{it['name']} - {d['department_name']}",
                                      source_url=it["profile_url"] or url, data=data, notes=notes))
    return records
