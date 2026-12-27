"""التصنيف الموحّد (Taxonomy) لكل داتا المشروع — الثابتة (من الفريق) والمتغيّرة (من الـ scraping).

كل وحدة معرفة تأخذ category واحدة (الأساسية) + tags (تصنيفات ثانوية).
freshness:
  dynamic : تتغيّر كل فصل/أسبوع → مصدرها الأساسي الـ scraping (والنسخة اليدوية القديمة تُعلَّم Superseded)
  static  : ثابتة نسبياً (تعليمات، رؤية القسم، تفاصيل التدريب...) → مصدرها وثائق الفريق + الـ scraping إن وُجد
"""
from __future__ import annotations

from .text import normalize_ar

CATEGORIES = {
    # key                       (الاسم بالعربي,                         freshness)
    "course_schedule":        ("جريدة المواد والشعب",                 "dynamic"),
    "academic_calendar":      ("التقويم الجامعي",                     "dynamic"),
    "faculty":                ("الهيئة التدريسية",                    "dynamic"),
    "department_leadership":  ("رئاسة القسم والكلية واللجان",         "dynamic"),
    "announcements":          ("الإعلانات والأخبار",                  "dynamic"),
    "fees_financial":         ("الرسوم والشؤون المالية",              "dynamic"),
    "study_plan":             ("الخطط الدراسية والمساقات",            "static"),
    "department_info":        ("معلومات القسم والبرنامج",             "static"),
    "regulations":            ("الأنظمة والتعليمات الجامعية",         "static"),
    "field_training":         ("التدريب الميداني",                    "static"),
    "graduation_project":     ("مشروع التخرج",                        "static"),
    "registration_admission": ("القبول والتسجيل",                     "static"),
    "student_services":       ("خدمات وأنشطة الطلبة",                 "static"),
    "forms_general":          ("نماذج عامة",                          "static"),
    "general":                ("عام",                                 "static"),
}

# فئات متغيّرة: إذا الـ scraping جاب بيانات لنفس الفئة، النسخة اليدوية القديمة تصير Superseded
SUPERSEDABLE = {"course_schedule", "academic_calendar", "faculty", "department_leadership"}

# الفئات اللي الـ scraping بيغطيها (لتحديد هل سؤال "غير متوفر" هو فجوة حقيقية)
COVERED_BY_SCRAPING = {"course_schedule", "academic_calendar", "faculty", "department_leadership", "announcements",
                       "fees_financial", "study_plan", "regulations", "registration_admission", "department_info"}

_KW = [  # (كلمات، فئة) — الترتيب مهم: الأدق أولاً
    (["تدريب ميداني", "التدريب الميداني", "تدريب الميداني", "training"], "field_training"),
    (["مشروع التخرج", "مشاريع التخرج", "مشرف", "مناقشة", "graduation project", "project proposal"], "graduation_project"),
    (["تقويم", "calendar"], "academic_calendar"),
    (["الشعب", "جريده المواد", "sections", "الجدول الدراسي"], "course_schedule"),
    (["خطه دراسيه", "خطه استرشاديه", "الخطه الدراسيه", "الخطه الاسترشاديه", "study plan", "syllabus", "وصف المساق", "مساقات"], "study_plan"),
    (["رسوم", "fees", "مالي"], "fees_financial"),
    (["قبول", "تسجيل", "انتقال", "الوثائق المطلوبه", "دليل الطالب"], "registration_admission"),
    (["لجان", "لجنه", "مجلس", "رئيس القسم", "رئيسه القسم", "عميد"], "department_leadership"),
    (["تعليمات", "نظام", "اسس", "قانون"], "regulations"),
]


def by_keywords(*texts: str | None, default: str = "general") -> str:
    n = normalize_ar(" ".join(t for t in texts if t))
    for kws, cat in _KW:
        if any(normalize_ar(k) in n for k in kws):
            return cat
    return default


def classify_scraped(dataset: str, r: dict) -> tuple[str, list[str]]:
    """(الفئة، tags) لسجل من الـ scraping."""
    title = r.get("document_title") or r.get("title") or ""
    if dataset == "course_schedule":
        return "course_schedule", []
    if dataset == "academic_calendar":
        return "academic_calendar", []
    if dataset in ("study_plans", "course_descriptions"):
        return "study_plan", []
    if dataset == "faculty_members":
        return "faculty", []
    if dataset == "leadership":
        return "department_leadership", []
    if dataset == "department_governance":
        t = r.get("record_type")
        if t == "page_section":
            return "department_info", []
        return "department_leadership", (["field_training"] if "تدريب" in (r.get("committee") or "") else
                                         ["graduation_project"] if "مشاريع" in (r.get("committee") or "") else [])
    if dataset == "departments":
        return "department_info", []
    if dataset == "announcements":
        tags = list(r.get("topics") or [])
        return "announcements", tags
    if dataset == "fees":
        return "fees_financial", []
    if dataset == "regulations":
        sec = by_keywords(title, default="regulations")
        return "regulations", ([sec] if sec not in ("regulations", "general") else [])
    if dataset == "student_forms":
        cat = by_keywords(title, r.get("form_label"), default="")
        if cat in ("field_training", "graduation_project"):
            return cat, ["forms"]
        if "تسجيل" in (r.get("owner") or ""):
            return "registration_admission", ["forms"]
        return "forms_general", ["forms"]
    if dataset in ("department_pages", "custom_pages"):
        if "/registrationunit/" in (r.get("source_url") or "").lower():   # صفحات دائرة القبول والتسجيل
            return "registration_admission", []
        return by_keywords(r.get("page_title"), title, default="department_info"), []
    if dataset == "documents":
        return by_keywords(title, default="general"), ["attachment"]
    return by_keywords(title), []


# تصنيفات الفريق → التصنيف الموحّد
_TEAM_MAP = {
    "field training": "field_training",
    "graduation projects": "graduation_project",
    "university regulations (shared)": "regulations",
    "study plan (shared)": "study_plan",
    "study plan": "study_plan",
    "syllabus": "study_plan",
    "study_plan": "study_plan",
    "sections": "course_schedule",
    "academic_regulations": "regulations",
    "academic_records": "regulations",
    "examinations": "regulations",
    "student_conduct": "regulations",
    "financial_affairs": "fees_financial",
    "financial_aid": "student_services",
    "student_activities": "student_services",
    "student_services": "student_services",
}
_WAOOD_DEPT = {
    "committees": "department_leadership", "department_head": "department_leadership",
    "contact": "department_leadership", "faculty_members": "faculty", "faculty_profile": "faculty",
}


def classify_team(category: str | None, subcategory: str | None, title: str | None, file_name: str | None) -> tuple[str, list[str]]:
    c = (category or "").strip().lower()
    s = (subcategory or "").strip().lower()
    if c == "department_information":
        return _WAOOD_DEPT.get(s, "department_info"), []
    if c == "registration":   # ملف هالة: التقويم الجامعي مصنّف "registration"
        return by_keywords(title, file_name, default="registration_admission"), []
    if c in _TEAM_MAP:
        cat = _TEAM_MAP[c]
        tags = ["regulations"] if c == "financial_affairs" else (["syllabus"] if c == "syllabus" else [])
        return cat, tags
    return by_keywords(title, file_name, category), []


# تصنيفات أسئلة الفريق → intent
QUESTION_INTENTS = {
    "التدريب الميداني": "field_training",
    "مشروع التخرج": "graduation_project",
    "عام": "general",
    "المواد": "study_plan",
    "التسجيل": "academic_calendar",
    "الشعب": "course_schedule",
}


def question_intent(category: str | None, subcategory: str | None) -> str:
    sub = {"الخطة الدراسية": "study_plan", "التقويم الجامعي": "academic_calendar",
           "الجدول الدراسي": "course_schedule"}.get((subcategory or "").strip())
    return sub or QUESTION_INTENTS.get((category or "").strip()) or by_keywords(category, subcategory)


def label(cat: str) -> str:
    return CATEGORIES.get(cat, (cat, ""))[0]


def freshness(cat: str) -> str:
    return CATEGORIES.get(cat, ("", "static"))[1]
