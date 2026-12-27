"""ما الذي يدخل فهرس البحث؟ قواعد صريحة، وكل استبعاد له سبب مكتوب.

النسخة الأولى لقسم علم البيانات والذكاء الاصطناعي (908) فقط. نُبقي ما يخص الجامعة والكلية كلها،
ونُبقي شعب ومدرّسي باقي أقسام الكلية لأن خطة القسم فيها مواد منها.
"""
from __future__ import annotations

import re

from .text import normalize_ar

DEPT_CODE = "908"
DEPT_NAME = "علم البيانات"
OTHER_DEPT_FILE = re.compile(r"(?:dept)_(?!908)\d{3}_")
OTHER_PLANS = ("cyber_security", "business_it", "computer_information", "computer_science", "health_information")

# وثائق قديمة: (جزء من اسم الملف الأصلي أو المسار، السبب)
OUTDATED = [
    ("دليل الطالب 2021", "دليل 2021/2022 فيه تقويم وتعليمات قديمة، ونصه مشوّه"),
    ("فهرس لنماذج الدائرة 2022", "يوجد فهرس أحدث (2023)"),
]
# النسخة الأولى لطلبة البكالوريوس في القسم
GRADUATE = re.compile(r"ماجستير|دكتور|دبلوم|رسال|دراسات عليا|بالدراسات")
STAFF_FORMS = re.compile(r"ترقيه|العبء التدريسي|كشف حضور|كشف المحاضرات|تعويض المحاضرات|نموذج الاعتماد|^timetable|"
                         r"^training2017|^course +syllabus|كشف علامات|تعبيه جهه التدريب|كشف حركات|تحميل$|^manual$")
_NAME_HEADER = re.compile(r"الاسم\s*(?:الكامل)?\s*التخصص")


def is_name_list(text: str) -> bool:
    """كشف أسماء طلبة بلا أرقام جامعية: ترويسة "الاسم التخصص" متكررة على صفحات طويلة."""
    return len(text) > 5000 and len(_NAME_HEADER.findall(text)) >= 3


def _specialization(u: dict, r: dict) -> str | None:
    """رقم القسم الذي يخصه السجل، أو None إذا كان عاماً."""
    if u["dataset"] == "study_plans":
        return str(r.get("specialization_code"))
    if u["dataset"] == "course_descriptions":
        return str(r.get("course_code") or "")[:3]
    if u["dataset"] in ("department_pages", "department_governance"):
        return DEPT_CODE if DEPT_NAME in (r.get("department_name") or "") else "other"
    if u["dataset"] == "fees" and r.get("specialization"):
        return DEPT_CODE if DEPT_NAME in r["specialization"] else "other"
    return None


def exclusion(u: dict, r: dict, original_name: str = "") -> tuple[str, str] | None:
    """(الحالة، السبب) إذا كان يجب ألا تدخل الوحدة الفهرس، وإلا None."""
    path = (u.get("file_path") or "").replace("\\", "/")
    hay = normalize_ar(f"{original_name} {u.get('title') or ''}")
    for marker, why in OUTDATED:
        if normalize_ar(marker) in hay:
            return "Outdated", why
    if u["origin"] == "team_static" and u["granularity"] == "chunk":
        return "Summary", "ملخص كتبه الفريق من وثيقة. الفهرس للوثائق نفسها فقط (قاعدة data/sources/Mariam/README.md)"
    spec = _specialization(u, r)
    if (spec and spec != DEPT_CODE) or OTHER_DEPT_FILE.search(path):
        return "OutOfScope", "يخص قسماً آخر، والنسخة الأولى لقسم علم البيانات والذكاء الاصطناعي فقط"
    if u["dataset"] in ("student_forms", "documents") or re.search(r"cs_marks|masters_|final_report_company", path):
        if GRADUATE.search(hay):
            return "OutOfScope", "يخص الدراسات العليا"
        if STAFF_FORMS.search(hay):
            return "OutOfScope", "نموذج داخلي لأعضاء هيئة التدريس أو ملف بلا عنوان واضح"
    if "/syllabus_" in path:
        return "NotPublic", "من مودل المادة (صفحة بتسجيل دخول)، وقاعدة الفريق: الصفحات العامة فقط"
    if u["dataset"] == "documents" and u["char_count"] <= len(u["title"] or "") + 40:
        return "NoText", "لا يوجد نص للملف، العنوان فقط"
    if u["origin"] == "team_static" and "study_plan" in path:
        if any(p in path for p in OTHER_PLANS):
            return "OutOfScope", "خطة قسم آخر"
        return "Superseded", "نسخة تشرين الثاني من الخطة؛ الخطة تغيّرت على الموقع بعدها، والمرجع هو الجمع الأحدث"
    if u["dataset"] == "documents" and "programstudyplan" in path and "الخطه الدراسيه" in normalize_ar(original_name):
        return "Superseded", "المرجع هو جدول الخطة في نظام web2"
    if u["dataset"] == "course_descriptions":
        return "Superseded", "رقم واسم وساعات فقط، وكلها موجودة في بطاقات مواد الخطة"
    return None


PAGE_TITLES = {
    "facultybrief": "نبذة عن كلية تكنولوجيا المعلومات", "mission": "رؤية ورسالة كلية تكنولوجيا المعلومات",
    "undergraduateprogs": "برامج البكالوريوس في كلية تكنولوجيا المعلومات",
    "masterprogs": "برامج الماجستير في كلية تكنولوجيا المعلومات", "collegecommittees": "لجان كلية تكنولوجيا المعلومات",
    "faculityboard": "مجلس كلية تكنولوجيا المعلومات", "statistics": "إحصائيات طلبة كلية تكنولوجيا المعلومات",
    "contactus": "اتصل بنا — كلية تكنولوجيا المعلومات", "instructionsmove": "تعليمات الانتقال إلى الجامعة",
    "papersrequired": "الوثائق المطلوبة للقبول", "guidelines": "أدلة الخدمات الإلكترونية — دائرة القبول والتسجيل",
    "askedquestions": "الأسئلة الشائعة — دائرة القبول والتسجيل",
    "definitions": "تعريفات خاصة للطلبة — دائرة القبول والتسجيل",
}


def page_title(slug: str) -> str | None:
    """عنوان عربي لصفحة حُفظت باسم رابطها (..._pages_facultybrief_aspx)."""
    return next((t for k, t in PAGE_TITLES.items() if f"_{k}_aspx" in slug), None)
