"""لجان القسم + معلومات الاتصال + كلمة رئيس القسم — الموقع القديم.

صفحة اللجان boardandcommitees.aspx نص حر (قوائم):
    "لجنة البحث العلمي:"  ثم أسماء  "د. نجاح الشنابله (رئيسا)", "د. سهيلة أبو عويضة" ...
    أو سطر واحد: "منسق مشاريع التخرج: د. علاء العموش"
نحوّلها لسجل لكل لجنة: الاسم، الرئيس/المنسق، الأعضاء.
"""
from __future__ import annotations

import re

from ...text import clean_text, normalize_ar
from ..common import Context
from . import sp_main
from .leadership import parse_contact_head

DATASET = "department_governance"
_CHAIR = re.compile(r"\(\s*رئيس[اًا]?\s*\)")
_PERSON = re.compile(r"^(د|أ\.\s*د|ا\.\s*د|م)\s*\.")


def _leaf_lines(field) -> list[str]:
    """نص كل عنصر "ورقة" (li/div بدون li/div داخله) بالترتيب."""
    out = []
    for el in field.find_all(["li", "div", "p"]):
        if el.find(["li", "div", "p"]):
            continue
        t = clean_text(el.get_text(" ").replace("\u200b", ""))
        if t:
            out.append(t)
    return out


def parse_committees(html: str) -> list[dict]:
    field = sp_main(html).select_one(".ms-rtestate-field")
    if not field:
        return []
    committees, cur = [], None
    for line in _leaf_lines(field):
        line = re.sub(r"^\d+\s*\.\s*", "", line)          # "2.لجنة ..." → "لجنة ..."
        if _PERSON.match(line) and cur is not None:
            is_chair = bool(_CHAIR.search(line))
            name = clean_text(_CHAIR.sub("", line))
            if is_chair and not cur["chair"]:
                cur["chair"] = name
            else:
                cur["members"].append(name)
            continue
        if ":" in line:
            head, rest = [clean_text(x) for x in line.split(":", 1)]
            if not head or head.startswith("تشكل") or "على النحو التالي" in line:
                continue
            cur = {"committee": head, "chair": None, "members": []}
            committees.append(cur)
            if rest and _PERSON.match(rest):     # "منسق مشاريع التخرج: د. علاء العموش"
                cur["chair"] = clean_text(_CHAIR.sub("", rest))
            continue
    return committees


def parse_text_page(html: str) -> str | None:
    main = sp_main(html)
    zone = main.select_one(".ms-webpart-zone") or main
    for t in zone.select(".ShareSocialMedia, .icons, img"):
        t.decompose()
    paras = [clean_text(p.get_text(" ")) for p in zone.find_all(["p", "div"]) if not p.find(["p", "div"])]
    paras = [p for p in paras if p]
    return "\n".join(dict.fromkeys(paras)) or clean_text(zone.get_text(" "))


def run(ctx: Context) -> list[dict]:
    records = []
    for d in ctx.departments:
        if not d.get("department_url"):
            continue
        base = {"department_name": d["department_name"], "department_slug": d["department_slug"],
                "department_code": d.get("web2_code")}
        code = d.get("web2_code") or d["department_slug"]
        if d.get("committees_url"):
            try:
                comms = parse_committees(ctx.get_html(DATASET, d["committees_url"], f"{d['department_slug']}_committees"))
                if not comms:
                    ctx.fail(DATASET, d["committees_url"], "صفحة اللجان بدون لجان قابلة للقراءة")
                for c in comms:
                    records.append(ctx.record(DATASET, record_key=f"{code}-committee-{normalize_ar(c['committee'])}",
                                              title=f"{c['committee']} - {d['department_name']}", source_url=d["committees_url"],
                                              data={"record_type": "committee", "committee": c["committee"],
                                                    "chair_or_coordinator": c["chair"], "members": c["members"], **base}))
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, d["committees_url"], str(e))
        if d.get("contact_url"):
            try:
                c = parse_contact_head(ctx.get_html(DATASET, d["contact_url"], f"{d['department_slug']}_contact"))
                if c:
                    records.append(ctx.record(DATASET, record_key=f"{code}-contact", title=f"معلومات الاتصال - {d['department_name']}",
                                              source_url=d["contact_url"],
                                              data={"record_type": "contact", "contact": {"head_name": c.get("name"),
                                                    "email": c.get("email"), "extension": c.get("extension")}, **base}))
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, d["contact_url"], str(e))
        for key, label in (("head_message_url", "كلمة رئيس القسم"), ("about_url", "نبذة عن القسم")):
            if d.get(key):
                try:
                    txt = parse_text_page(ctx.get_html(DATASET, d[key], f"{d['department_slug']}_{key}"))
                    if txt:
                        records.append(ctx.record(DATASET, record_key=f"{code}-section-{normalize_ar(label)}",
                                                  title=f"{label} - {d['department_name']}", source_url=d[key],
                                                  data={"record_type": "page_section", "section": label, "text": txt, **base}))
                except Exception as e:  # noqa: BLE001
                    ctx.fail(DATASET, d[key], str(e))
    return records
