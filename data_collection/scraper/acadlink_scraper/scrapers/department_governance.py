"""مجالس الأقسام، اللجان، معلومات الاتصال، ونصوص صفحة القسم (نبذة/رؤية/أهداف).

كل لجنة = سجل، كل عضو مجلس = سجل، معلومات الاتصال = سجل لكل قسم،
وكل قسم نصي (نبذة، الرؤية والرسالة، الأهداف...) = سجل حتى نكشف إذا تغيّر النص.
"""
from __future__ import annotations

from ..text import normalize_ar
from .common import Context
from .dept_page import find_section, parse_sections

DATASET = "department_governance"


def build_items(sections: dict) -> list[dict]:
    """يحوّل أقسام الصفحة لعناصر (بدون metadata) — قابلة للاختبار."""
    items = []
    council = find_section(sections, "مجلس القسم")
    if council and council["tables"]:
        for row in council["tables"][0]:
            v = list(row.values())
            items.append({"record_type": "council_member", "name": v[0], "role": v[1] if len(v) > 1 else None,
                          "key": "council-" + normalize_ar(v[0] or "") + "-" + normalize_ar(v[1] if len(v) > 1 else "")})
    comm = find_section(sections, "اللجان")
    if comm and comm["tables"]:
        for row in comm["tables"][0]:
            v = list(row.values())
            members = [m.strip() for m in (v[2] or "").replace("،", ",").split(",") if m.strip() and m.strip() != "-"] if len(v) > 2 else []
            items.append({"record_type": "committee", "committee": v[0], "chair_or_coordinator": v[1] if len(v) > 1 else None,
                          "members": members, "key": "committee-" + normalize_ar(v[0] or "")})
    contact = find_section(sections, "الاتصال")
    if contact and contact["tables"]:
        info = {}
        for row in contact["tables"][0]:
            v = list(row.values())
            if len(v) >= 2 and v[0]:
                info[v[0]] = v[1]
        items.append({"record_type": "contact", "contact": info, "key": "contact"})
    for label, s in sections.items():
        if s["tables"] or not s["text"]:
            continue
        items.append({"record_type": "page_section", "section": label, "text": s["text"],
                      "key": "section-" + normalize_ar(label)})
    return items


def run(ctx: Context) -> list[dict]:
    records = []
    for d in ctx.departments:
        url = d.get("department_url")
        if not url:
            continue
        try:
            sections = parse_sections(ctx.get_html(DATASET, url, f"{d['department_slug']}_page"))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        items = build_items(sections)
        if not items:
            ctx.fail(DATASET, url, "صفحة القسم لا تحتوي أقساماً معروفة (ربما تغيّر التصميم)")
        for it in items:
            key = f"{d['department_slug']}-{it.pop('key')}"
            title = {"council_member": "عضو مجلس القسم", "committee": "لجنة", "contact": "معلومات الاتصال",
                     "page_section": "قسم من صفحة القسم"}[it["record_type"]]
            label = it.get("name") or it.get("committee") or it.get("section")
            full_title = f"{title}: {label} - {d['department_name']}" if label else f"{title} - {d['department_name']}"
            records.append(ctx.record(DATASET, record_key=key, title=full_title,
                                      source_url=url, data={**it, "department_name": d["department_name"],
                                                            "department_slug": d["department_slug"],
                                                            "department_code": d.get("web2_code")}))
    return records
