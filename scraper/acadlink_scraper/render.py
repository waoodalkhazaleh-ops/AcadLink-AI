"""تحويل سجلات الـ scraping لنص عربي مقروء (للـ RAG): قالب لكل نوع بيانات."""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict

UNIT_FIELDS = ["kb_id", "origin", "dataset", "category", "title", "text", "source_url", "source_authority",
               "publication_date", "last_updated", "collection_date", "academic_year", "term", "language",
               "verification_status", "file_path", "record_key", "document_id", "notes", "content_hash"]


# ------------------------------------------------------------------ rendering scraped records → Arabic text

def _j(xs, sep="، "):
    return sep.join(str(x) for x in xs if x) if xs else ""


def _line(label, value):
    return f"{label}: {value}" if value not in (None, "", [], {}) else None


WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def ar_date(iso: str | None) -> str | None:
    """2027-02-14 → "الأحد 14/02/2027"."""
    if not iso:
        return None
    d = dt.date.fromisoformat(iso)
    return f"{WEEKDAYS[d.weekday()]} {d:%d/%m/%Y}"


def ar_time(hhmm: str | None) -> str | None:
    """14:30 → "2:30 مساءً"."""
    if not hhmm:
        return None
    h, m = map(int, hhmm.split(":"))
    return f"{(h - 1) % 12 + 1}:{m:02d} {'صباحاً' if h < 12 else 'مساءً'}"


def academic_years(text: str | None) -> str:
    """الموقع يكتب السنة معكوسة بسبب اتجاه النص: 2027/2026 → 2026/2027."""
    return re.sub(r"(20\d\d)/(20\d\d)", lambda m: "/".join(sorted(m.groups())), text or "")


def render(dataset: str, r: dict) -> str:
    L = []
    if dataset == "course_schedule":
        times = [ar_time(r.get("time_start_24h")), ar_time(r.get("time_end_24h"))]
        status = f"مغلقة عند آخر جمع ({r.get('collection_date')})" if r.get("is_closed") else None
        L = [f"المادة {r.get('course_code') or ''} {r.get('course_name') or ''} — الشعبة {r.get('section')}",
             _line("المدرّس", r.get("instructor") or "لم يُحدَّد بعد"),
             _line("الأيام", _j(r.get("days"))),
             _line("الوقت", f"من {times[0]} إلى {times[1]}" if all(times) else None),
             _line("القاعة", r.get("room")), _line("نوع التدريس", r.get("delivery_mode")),
             _line("الفئة", r.get("audience")), _line("حالة الشعبة", status),
             _line("الساعات المعتمدة", r.get("credit_hours")),
             _line("القسم", r.get("department_name")), _line("الفصل", r.get("semester_label"))]
    elif dataset == "academic_calendar":
        start, end = ar_date(r.get("start_date")), ar_date(r.get("end_date"))
        when = f"من {start} إلى {end}" if end else start
        y = r.get("academic_year_start")
        L = [f"التقويم الجامعي: {academic_years(r.get('event'))}", _line("الموعد", when),
             _line("الفصل", f"{r.get('semester_name')} {y}/{y + 1}" if y else r.get("semester_name")),
             _line("الدرجة", r.get("level_name")), _line("بالإنجليزية", r.get("event_en"))]
    elif dataset == "faculty_members":
        ext = r.get("extension")
        L = [f"عضو هيئة تدريس: {r.get('name')}", _line("القسم", r.get("department_name")),
             _line("الرتبة الأكاديمية", (r.get("academic_rank") or r.get("position") or "").split("/")[0]),
             _line("المنصب الإداري", r.get("administrative_role")), _line("البريد الإلكتروني", r.get("email")),
             _line("الرقم الفرعي", ext if ext not in ("0", 0) else None)]
    elif dataset == "leadership":
        L = [f"{r.get('role')} ({r.get('unit_name')}): {r.get('role_holder_name')}",
             _line("البريد الإلكتروني", r.get("email")), _line("الرقم الفرعي", r.get("extension"))]
    elif dataset == "department_governance":
        t = r.get("record_type")
        if t == "committee":
            L = [f"{r.get('committee')} — قسم {r.get('department_name')}",
                 _line("الرئيس/المنسق", r.get("chair_or_coordinator")), _line("الأعضاء", _j(r.get("members")))]
        elif t == "council_member":
            L = [f"مجلس قسم {r.get('department_name')}: {r.get('name')} — {r.get('role')}"]
        elif t == "contact":
            c = r.get("contact") or {}
            L = [f"معلومات الاتصال بقسم {r.get('department_name')}"] + [f"{k}: {v}" for k, v in c.items() if v]
        else:
            L = [f"{r.get('section')} — قسم {r.get('department_name')}", r.get("text")]
    elif dataset == "course_descriptions":
        L = [f"المساق {r.get('course_code')} {r.get('course_name')} — قسم {r.get('department_name')}",
             _line("الساعات المعتمدة", r.get("credit_hours")), _line("المتطلب السابق", r.get("prerequisite")),
             _line("سنة الخطة", r.get("plan_year")), _line("الوصف", r.get("description"))]
    elif dataset == "announcements":
        L = [f"إعلان: {r.get('title')}", _line("التاريخ", r.get("date_iso")),
             _line("المصدر", r.get("source_list") or r.get("category_label")), r.get("text")]
    elif dataset in ("department_pages", "custom_pages"):
        L = [r.get("page_title") or r.get("title"), _line("القسم", r.get("department_name")), r.get("text")]
    elif dataset == "student_forms":
        L = [f"نموذج: {r.get('form_label')}", _line("الجهة", r.get("owner")), _line("صفحة النماذج", r.get("page_url"))]
    elif dataset == "regulations":
        L = [f"{r.get('title')}", _line("التصنيف", r.get("section")), _line("رابط الملف", r.get("file_url"))]
    elif dataset == "fees":
        v = r.get("values") or {}
        if v.get("عدد الساعات"):       # جداول رسوم التخصصات: عمود واحد هو سعر الساعة، والأخير مجموع فصل القبول
            keys = list(v)
            L = [f"رسوم تخصص {v.get('التخصص')} — {r.get('table_title')}",
                 _line("رسوم الساعة المعتمدة الواحدة", f"{v[keys[2]]} دينار"),
                 _line("رسوم القبول (تُدفع مرة واحدة)", f"{v.get('رسوم القبول تدفع لمرة واحدة')} دينار"),
                 _line("الرسوم الفصلية", f"{v.get('رسوم فصلية')} دينار"),
                 _line("مجموع المطلوب في فصل القبول", f"{v[keys[-1]]} دينار ({v['عدد الساعات']} ساعة)")]
        else:
            vals = "؛ ".join(f"{k}: {x}" for k, x in v.items() if x and x != "-")
            L = [f"الرسوم الجامعية — {r.get('table_title')}", vals, "العملة: دينار أردني"]
    elif dataset == "departments":
        L = [f"قسم {r.get('department_name')}", _line("رمز القسم في نظام التسجيل", r.get("web2_code")),
             _line("صفحة القسم", r.get("department_url"))]
    else:
        L = [r.get("title") or r.get("document_title")] + [f"{k}: {v}" for k, v in r.items()
                                                           if isinstance(v, (str, int, float)) and k not in UNIT_FIELDS]
    return "\n".join(x for x in L if x)


_CODE = re.compile(r"\b\d{6,7}\b")
_CREDITS = {0: "بدون ساعات", 1: "ساعة واحدة"}


def _group_study_plans(records: list[dict], known_names: dict[str, str] | None = None) -> list[dict]:
    """من كل خطة نبني نوعين من الوحدات:
    - وحدة لكل مجموعة متطلبات (متطلبات القسم الإجبارية مثلاً)
    - بطاقة لكل مادة فيها متطلبها السابق بالاسم، لأن الطالب يسأل بالاسم وليس بالرقم.
    """
    names = dict(known_names or {})
    names.update({r["course_code"]: r["course_name"] for r in records if r.get("course_code")})

    def prerequisite(r: dict) -> str:
        return _CODE.sub(lambda m: f"{names[m[0]]} ({m[0]})" if m[0] in names else m[0], r.get("prerequisite") or "")

    groups = defaultdict(list)
    for r in records:
        groups[(r.get("specialization_code"), r.get("plan_year"), r.get("requirement_group"))].append(r)
    out = []
    for (code, year, grp), rows in groups.items():
        f = rows[0]
        plan = f"خطة {f.get('specialization_name')} {year}/{year + 1}"
        lines = [plan, f"{grp}" + (f" — {f['group_required_hours']} ساعة معتمدة" if f.get("group_required_hours") else "")]
        for r in rows:
            hours = _CREDITS.get(r.get("credit_hours"), f"{r.get('credit_hours')} ساعات")
            lines.append(f"- {r.get('course_code')} {r.get('course_name')} ({hours})")
        out.append({**f, "record_key": f"{code}-{year}-{grp}", "_text": "\n".join(lines), "_kind": "group",
                    "document_title": f"{plan}: {grp}"})
        for r in rows:
            card = [f"مادة {r.get('course_name')} ({r.get('course_code')}) — {plan}",
                    _line("المتطلب السابق", prerequisite(r) or "لا يوجد"),
                    _line("الساعات المعتمدة", r.get("credit_hours")), _line("التصنيف", grp),
                    _line("نوع التدريس", r.get("delivery_mode"))]
            out.append({**r, "_text": "\n".join(x for x in card if x), "_kind": "course",
                        "document_title": f"{r.get('course_name')} ({r.get('course_code')}) — {plan}"})
    return out + _plan_overviews(groups)


def _plan_overviews(groups: dict) -> list[dict]:
    """ملخص لكل خطة: كم ساعة لكل مجموعة، والمجموع. الجداول وحدها لا تجيب عن "كم ساعة التخصص؟"."""
    plans = defaultdict(list)
    for (code, year, grp), rows in groups.items():
        if rows[0].get("group_required_hours"):
            plans[(code, year)].append((grp, rows[0]["group_required_hours"], rows[0]))
    out = []
    for (code, year), parts in plans.items():
        f = parts[0][2]
        plan = f"خطة {f.get('specialization_name')} {year}/{year + 1}"
        lines = [f"توزيع ساعات {plan}", f"مجموع ساعات الخطة للتخرج: {sum(h for _, h, _ in parts)} ساعة معتمدة"]
        lines += [f"- {g}: {h} ساعة" for g, h, _ in parts]
        out.append({**f, "record_key": f"{code}-{year}-overview", "_text": "\n".join(lines), "_kind": "group",
                    "document_title": f"{plan}: توزيع الساعات والمجموع"})
    return out
