"""عميد الكلية ورؤساء الأقسام.

- العميد: من صفحة الكلية، قسم "كلمة العميد" (الاسم + الرتبة).
- رئيس القسم: من جدول "مجلس القسم" (الصف اللي منصبه "رئيس القسم").
  نسجّل كمان توقيع "كلمة رئيس القسم". إذا الاسمان مختلفان → نكتب التعارض في notes
  ولا نختار نحن أيهما الصحيح.
(مساعدو العميد: غير منشورين في الموقع الجديد — لا يُجمعون حالياً.)
"""
from __future__ import annotations

from ..text import clean_text
from .common import Context, soup_of
from .dept_page import head_from_council, head_word_signature, parse_sections, same_person

DATASET = "leadership"


def parse_dean(html: str) -> dict | None:
    soup = soup_of(html)
    card = soup.select_one(".dean-word-card")
    if not card:
        return None
    name = card.select_one(".dean-word-profile-name")
    badges = [clean_text(b.get_text()) for b in card.select(".dean-word-profile-badge")]
    h1 = soup.select_one("h1.college-hero-title") or soup.find("h1")
    return {"name": clean_text(name.get_text(" ")) if name else None,
            "badges": badges, "college_name": clean_text(h1.get_text()) if h1 else None}


def run(ctx: Context) -> list[dict]:
    records = []
    college_url = ctx.abs_url(f"/ar/college/{ctx.cfg['college']['slug']}")
    try:
        dean = parse_dean(ctx.get_html(DATASET, college_url, "college_page"))
        if dean and dean["name"]:
            records.append(ctx.record(
                DATASET, record_key="college-dean", title=f"عميد {dean['college_name']}",
                source_url=college_url,
                data={"role": "عميد الكلية", "unit_name": dean["college_name"],
                      "role_holder_name": dean["name"], "academic_rank": dean["badges"][0] if dean["badges"] else None,
                      "badges": dean["badges"], "evidence": "قسم 'كلمة العميد' في صفحة الكلية"}))
        else:
            ctx.fail(DATASET, college_url, "لم يُعثر على قسم 'كلمة العميد' في صفحة الكلية")
    except Exception as e:  # noqa: BLE001
        ctx.fail(DATASET, college_url, str(e))

    for d in ctx.departments:
        url = d.get("department_url")
        if not url:
            continue
        try:
            sections = parse_sections(ctx.get_html(DATASET, url, f"{d['department_slug']}_page"))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        head = head_from_council(sections)
        sig = head_word_signature(sections)
        if not head and not sig:
            ctx.fail(DATASET, url, "لم يُعثر على رئيس القسم (لا جدول مجلس القسم ولا توقيع)")
            continue
        notes = None
        if head and sig and not same_person(head, sig):
            notes = (f"تعارض في المصدر نفسه: جدول مجلس القسم يذكر '{head}' كرئيس للقسم، "
                     f"بينما 'كلمة رئيس القسم' موقّعة باسم '{sig}'. يحتاج تحقق يدوي.")
        elif not head:
            notes = "الاسم مأخوذ من توقيع 'كلمة رئيس القسم' فقط (لا يوجد جدول مجلس القسم)"
        records.append(ctx.record(
            DATASET, record_key=f"head-{d.get('web2_code') or d['department_slug']}", title=f"رئيس قسم {d['department_name']}",
            source_url=url, notes=notes,
            data={"role": "رئيس القسم", "unit_name": d["department_name"],
                  "role_holder_name": head or sig, "council_table_head": head,
                  "head_word_signature": sig, "department_slug": d["department_slug"],
                  "department_code": d.get("web2_code")}))
    return records
