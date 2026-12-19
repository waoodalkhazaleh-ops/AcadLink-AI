"""عميد الكلية ورؤساء الأقسام — الموقع القديم.

المصادر (كلها رسمية، لكنها أحياناً تختلف عن بعض):
  1) صفحة "ادارة الكلية" collegeadministration.aspx: العميد + رؤساء الأقسام (الاسم، الفرعي، الإيميل)
  2) صفحة "اتصل بنا" لكل قسم: اسم رئيس القسم
  3) قائمة الهيئة التدريسية: المنصب الإداري "رئيس قسم ..." بجانب اسم العضو
نأخذ الاسم من (1) ثم (2) ثم (3)، ونسجّل الثلاثة. إذا اختلفوا → notes فيها التعارض، ولا نختار نحن.
نائب العميد ومساعدو العميد: لا يُجمعون (قرار الفريق) — يمكن تفعيلهم من config: legacy.include_deputy_deans
"""
from __future__ import annotations

import re

from ...text import clean_text, normalize_ar
from ..common import Context
from ..dept_page import same_person
from . import find_email, sp_main, split_person
from .faculty_members import parse_staff_list

DATASET = "leadership"


def parse_administration(html: str) -> list[dict]:
    """كل خلية = شخص: المنصب، اللقب، الاسم، الفرعي، الإيميل."""
    main = sp_main(html)
    out = []
    for td in main.select(".ms-rtestate-field td"):
        lines = [clean_text(x) for x in td.get_text("\n").replace("\u200b", "").split("\n")]
        lines = [x for x in lines if x]
        if not lines:
            continue
        role = lines[0]
        person = next((x for x in lines[1:] if not re.match(r"^\.?(Tel|E-mail)", x, re.I) and "@" not in x), None)
        title, name = split_person(person) if person else (None, None)
        text = " ".join(lines)
        ext = re.search(r"Ext\.?\s*(\d+)", text)
        out.append({"role": role, "honorific": title, "name": name,
                    "extension": ext.group(1) if ext and ext.group(1) != "0" else None,
                    "email": find_email(text)})
    return out


def parse_contact_head(html: str) -> dict:
    """صفحة اتصل بنا للقسم: اسم رئيس القسم + الإيميل + الفرعي."""
    field = sp_main(html).select_one(".ms-rtestate-field")
    if not field:
        return {}
    lines = [clean_text(x) for x in field.get_text("\n").replace("\u200b", "").split("\n")]
    lines = [x for x in lines if x]
    joined = " ".join(lines)
    name = None
    for i, ln in enumerate(lines):
        if "رئيس قسم" in ln and i > 0:
            name = " ".join(lines[:i])
            break
    _, name = split_person(name) if name else (None, None)
    ext = re.search(r"فرعي\s*(\d+)", joined)
    return {"name": name, "email": find_email(joined), "extension": ext.group(1) if ext else None}


def _dept_for_role(role: str, departments: list[dict]) -> dict | None:
    r = normalize_ar(role)
    best = None
    for d in departments:
        n = normalize_ar(d.get("department_name") or d.get("web2_name") or "")
        if n and n in r and (best is None or len(n) > len(normalize_ar(best["department_name"] or ""))):
            best = d
    return best


def run(ctx: Context) -> list[dict]:
    lg = ctx.cfg["legacy"]
    records = []
    admin_url = lg["administration_url"]
    people = []
    try:
        people = parse_administration(ctx.get_html(DATASET, admin_url, "college_administration"))
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, admin_url, str(e))
    include_deputies = bool(lg.get("include_deputy_deans", False))
    admin_heads = {}
    for p in people:
        role = p["role"] or ""
        if role.startswith("عميد"):
            records.append(ctx.record(DATASET, record_key="college-dean", title=role, source_url=admin_url,
                                      data={"role": "عميد الكلية", "role_full": role, "unit_name": ctx.cfg["project"]["source_authority"].split(" - ")[-1],
                                            "role_holder_name": p["name"], "honorific": p["honorific"],
                                            "email": p["email"], "extension": p["extension"],
                                            "evidence": "صفحة ادارة الكلية"}))
        elif role.startswith("رئيس قسم"):
            d = _dept_for_role(role, ctx.departments)
            if d:
                admin_heads[d["record_key"]] = p
            else:
                ctx.fail(DATASET, admin_url, f"منصب '{role}' لم يُطابق قسماً مكتشفاً")
        elif include_deputies and ("نائب" in role or "مساعد" in role):
            records.append(ctx.record(DATASET, record_key="deputy-" + normalize_ar(p["name"] or role), title=role,
                                      source_url=admin_url, data={"role": role, "role_holder_name": p["name"],
                                                                  "email": p["email"], "extension": p["extension"]}))
    if not any(r["record_key"] == "college-dean" for r in records):
        ctx.fail(DATASET, admin_url, "لم يُعثر على العميد في صفحة ادارة الكلية")

    for d in ctx.departments:
        if not d.get("department_url"):
            continue
        evidence = {}
        a = admin_heads.get(d["record_key"])
        if a:
            evidence["صفحة ادارة الكلية"] = a["name"]
        contact = {}
        if d.get("contact_url"):
            try:
                contact = parse_contact_head(ctx.get_html(DATASET, d["contact_url"], f"{d['department_slug']}_contact"))
                if contact.get("name"):
                    evidence["صفحة اتصل بنا للقسم"] = contact["name"]
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, d["contact_url"], str(e))
        if d.get("staff_url"):
            try:
                for s in parse_staff_list(ctx.get_html(DATASET, d["staff_url"], f"{d['department_slug']}_staff"), d["staff_url"]):
                    if s["administrative_role"] and "رئيس قسم" in s["administrative_role"]:
                        evidence["قائمة الهيئة التدريسية"] = s["name"]
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, d["staff_url"], str(e))
        if not evidence:
            ctx.fail(DATASET, d["department_url"], f"لم يُعثر على رئيس قسم {d['department_name']} في أي مصدر")
            continue
        holder = next(iter(evidence.values()))
        names = list(evidence.items())
        conflict = [f"{src}: {nm}" for src, nm in names if not same_person(nm, holder)]
        notes = None
        if conflict:
            notes = ("تعارض بين مصادر الموقع حول رئيس القسم — " + "؛ ".join(f"{s}: {n}" for s, n in names)
                     + ". يحتاج تحقق يدوي.")
        records.append(ctx.record(
            DATASET, record_key=f"head-{d.get('web2_code') or d['department_slug']}", title=f"رئيس قسم {d['department_name']}",
            source_url=admin_url if a else (d.get("contact_url") or d["department_url"]), notes=notes,
            data={"role": "رئيس القسم", "unit_name": d["department_name"], "role_holder_name": holder,
                  "email": (a or {}).get("email") or contact.get("email"),
                  "extension": (a or {}).get("extension") or contact.get("extension"),
                  "evidence_by_source": evidence, "department_slug": d["department_slug"],
                  "department_code": d.get("web2_code")}))
    return records
