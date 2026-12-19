"""تحويل سجلات الـ scraping لنص عربي مقروء (للـ RAG): قالب لكل نوع بيانات."""
from __future__ import annotations

from collections import defaultdict

UNIT_FIELDS = ["kb_id", "origin", "dataset", "category", "title", "text", "source_url", "source_authority",
               "publication_date", "last_updated", "collection_date", "academic_year", "term", "language",
               "verification_status", "file_path", "record_key", "document_id", "notes", "content_hash"]


# ------------------------------------------------------------------ rendering scraped records → Arabic text

def _j(xs, sep="، "):
    return sep.join(str(x) for x in xs if x) if xs else ""


def _line(label, value):
    return f"{label}: {value}" if value not in (None, "", [], {}) else None


def render(dataset: str, r: dict) -> str:
    L = []
    if dataset == "course_schedule":
        L = [f"المادة {r.get('course_code') or ''} {r.get('course_name') or ''} — الشعبة {r.get('section')}",
             _line("الساعات المعتمدة", r.get("credit_hours")),
             _line("الوقت", f"{r.get('time_start')} - {r.get('time_end')}" if r.get("time_start") else None),
             _line("الأيام", _j(r.get("days"))), _line("المدرّس", r.get("instructor")),
             _line("القاعة", r.get("room")), _line("نوع التدريس", r.get("delivery_mode")),
             _line("القسم", r.get("department_name")), _line("الفصل", r.get("semester_label"))]
    elif dataset == "academic_calendar":
        when = f"من {r.get('start_date')}" + (f" إلى {r.get('end_date')}" if r.get("end_date") else "") if r.get("start_date") else None
        L = [f"التقويم الجامعي: {r.get('event')}", _line("الموعد", when), _line("الفصل", r.get("semester_name")),
             _line("الدرجة", r.get("level_name")), _line("بالإنجليزية", r.get("event_en"))]
    elif dataset == "faculty_members":
        res = [x.get("title_ar") or x.get("title") or x.get("title_en") for x in (r.get("research") or [])][:5]
        L = [f"عضو هيئة تدريس: {r.get('name')}", _line("القسم", r.get("department_name")),
             _line("الرتبة الأكاديمية", r.get("academic_rank") or r.get("position")),
             _line("المنصب الإداري", r.get("administrative_role")), _line("البريد الإلكتروني", r.get("email")),
             _line("الرقم الفرعي", r.get("extension")),
             _line("الصفحات الأكاديمية", _j([f"{k}: {v}" for k, v in (r.get("profile_links") or {}).items()])),
             _line("عدد الأبحاث المنشورة على الموقع", r.get("research_count")), _line("من أبحاثه", _j(res, " | ")),
             _line("الصفحة التعريفية", r.get("profile_url"))]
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
        vals = "؛ ".join(f"{k}: {v}" for k, v in (r.get("values") or {}).items() if v)
        L = [f"الرسوم الجامعية — {r.get('table_title')}", vals, "العملة: دينار أردني"]
    elif dataset == "departments":
        L = [f"قسم {r.get('department_name')}", _line("رمز القسم في نظام التسجيل", r.get("web2_code")),
             _line("صفحة القسم", r.get("department_url"))]
    else:
        L = [r.get("title") or r.get("document_title")] + [f"{k}: {v}" for k, v in r.items()
                                                           if isinstance(v, (str, int, float)) and k not in UNIT_FIELDS]
    return "\n".join(x for x in L if x)


def _group_study_plans(records: list[dict]) -> list[dict]:
    """صف لكل مساق كثير → وحدة لكل (تخصص، سنة، مجموعة متطلبات)."""
    groups = defaultdict(list)
    for r in records:
        groups[(r.get("specialization_code"), r.get("plan_year"), r.get("requirement_group"))].append(r)
    out = []
    for (code, year, grp), rows in groups.items():
        f = rows[0]
        lines = [f"الخطة الدراسية لتخصص {f.get('specialization_name')} ({code}) — سنة {year}",
                 f"{grp}" + (f" — {f.get('group_description')}" if f.get("group_description") else "")]
        for r in rows:
            pre = f"، المتطلب السابق {r['prerequisite']}" if r.get("prerequisite") else ""
            lines.append(f"- {r.get('course_code')} {r.get('course_name')} ({r.get('credit_hours')} ساعات{pre})")
        if f.get("plan_notes"):
            lines.append("ملاحظات: " + " | ".join(f["plan_notes"]))
        u = dict(f)
        u["record_key"] = f"{code}-{year}-{grp}"
        u["_text"] = "\n".join(lines)
        u["title"] = f"الخطة الدراسية {f.get('specialization_name')} {year}: {grp}"
        out.append(u)
    return out
