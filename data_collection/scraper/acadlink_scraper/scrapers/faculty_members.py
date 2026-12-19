"""أعضاء الهيئة التدريسية لكل قسم (الموقع الجديد aabu.edu.jo).

صفحة القائمة: /ar/college-departments/<slug>/instructors
    بطاقة لكل عضو: الاسم، الرتبة، الرقم الفرعي، رابط الصفحة التعريفية.
الصفحة التعريفية: /instructors/<name-id>
    الرتبة، الانتماء، الإيميل (إذا منشور)، الفرعي، روابط (Scholar/Scopus/ORCID)، الأبحاث.
لا نجمع الصور الشخصية.
"""
from __future__ import annotations

import re

from ..text import clean_text
from .common import Context, soup_of

DATASET = "faculty_members"


def parse_instructor_list(html: str) -> list[dict]:
    soup = soup_of(html)
    out = []
    for a in soup.select("a.instructor-card-link"):
        href = a.get("href")
        name_el = a.select_one(".moderator-card-name .staff-card-name__text") or a.select_one(".staff-card-name__text")
        badges = [clean_text(b.get_text()) for b in a.select(".moderator-card-position-badge")]
        ext_el = a.select_one(".moderator-card-phone-row__value")
        ext = clean_text(ext_el.get_text()) if ext_el else None
        if ext in ("—", "-", ""):
            ext = None
        m = re.search(r"-(\d+)/?$", href or "")
        out.append({
            "name": clean_text(name_el.get_text()) if name_el else None,
            "position": badges[0] if badges else None,
            "positions_all": badges,
            "extension": ext,
            "profile_path": href,
            "instructor_id": m.group(1) if m else None,
        })
    return out


def parse_instructor_profile(html: str) -> dict:
    soup = soup_of(html)
    page = soup.select_one(".cv-page") or soup
    name = page.select_one(".cv-hero__name")
    pos = page.select_one(".cv-hero__position")
    aff = page.select_one(".cv-hero__affiliation")
    email = None
    for a in page.select('a[href^="mailto:"]'):
        email = a["href"].split(":", 1)[1].strip() or None
        break
    ext = None
    for c in page.select(".cv-hero__contact-item"):
        t = clean_text(c.get_text(" ")) or ""
        m = re.search(r"فرعي\s*(\d+)", t)
        if m:
            ext = m.group(1)
    links = {}
    for a in page.select(".cv-hero__links a[href]"):
        label = clean_text(a.get_text())
        if label:
            links[label] = a["href"].strip()
    research = []
    for li in page.select(".cv-research__item"):
        t = li.select_one(".cv-research__text")
        y = li.select_one(".cv-research__year")
        p = li.select_one(".cv-research__publisher")
        year = re.search(r"\d{4}", y.get_text()) if y else None
        venue = clean_text(p.get_text(" ")) if p else None
        if venue:
            venue = re.sub(r"^[—\-:\s]+", "", venue) or None
        research.append({"title": clean_text(t.get_text(" ")) if t else None,
                         "year": int(year.group(0)) if year else None, "venue": venue})
    return {
        "name": clean_text(name.get_text(" ")) if name else None,
        "position": clean_text(pos.get_text(" ")) if pos else None,
        "affiliation": clean_text(aff.get_text(" ")) if aff else None,
        "email": email,
        "extension": ext,
        "profile_links": links,
        "research": research,
    }


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    depts = [d for d in ctx.departments if d.get("department_url")]
    if not depts:
        ctx.fail(DATASET, None, "لا توجد أقسام مكتشفة (فشل اكتشاف الأقسام)")
        return []
    records = []
    for d in depts:
        url = d["department_url"] + "/instructors"
        try:
            items = parse_instructor_list(ctx.get_html(DATASET, url, f"{d['department_slug']}_instructors"))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not items:
            ctx.fail(DATASET, url, "لم يُعثر على أي بطاقة عضو هيئة تدريس (ربما تغيّر تصميم الصفحة)")
            continue
        for it in items:
            prof_url = ctx.abs_url(it["profile_path"]) if it["profile_path"] else None
            data = {**it, "department_name": d["department_name"], "department_slug": d["department_slug"],
                    "department_code": d.get("web2_code"), "profile_url": prof_url,
                    "email": None, "affiliation": None, "profile_links": {}, "research": []}
            notes = None
            if src.get("fetch_profiles") and prof_url:
                try:
                    p = parse_instructor_profile(ctx.get_html(DATASET, prof_url))
                    for k in ("email", "affiliation", "profile_links", "research"):
                        data[k] = p[k]
                    if p["extension"] and not data["extension"]:
                        data["extension"] = p["extension"]
                    if p["position"] and p["position"] != data["position"]:
                        notes = f"الرتبة في الصفحة التعريفية ({p['position']}) تختلف عن القائمة ({data['position']})"
                except Exception as e:  # noqa: BLE001
                    ctx.fail(DATASET, prof_url, f"الصفحة التعريفية: {e}")
            data.pop("profile_path", None)
            data["research_count"] = len(data["research"])
            key = f"{d.get('web2_code') or d['department_slug']}-{it['instructor_id'] or it['name']}"
            records.append(ctx.record(DATASET, record_key=key, title=f"{it['name']} - {d['department_name']}",
                                      source_url=prof_url or url, data=data, notes=notes))
    return records
