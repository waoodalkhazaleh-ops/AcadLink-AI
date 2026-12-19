"""Unit tests للـ parsers على ملفات HTML حقيقية محفوظة (fixtures).
إذا فشل اختبار هنا بعد تحديث الـ fixture من الموقع → تصميم الموقع تغيّر ويلزم تعديل الـ parser.
"""
from pathlib import Path

import pytest

from acadlink_scraper.http import looks_like_bot_challenge
from acadlink_scraper.scrapers.academic_calendar import parse_calendar_api, parse_calendar_html
from acadlink_scraper.scrapers.announcements import is_college_related, news_urls_from_sitemap, parse_ads_listing
from acadlink_scraper.scrapers.common import parse_ar_date
from acadlink_scraper.scrapers.course_descriptions import parse_course_descriptions
from acadlink_scraper.scrapers.course_schedule import parse_schedule, to_24h
from acadlink_scraper.scrapers.department_governance import build_items
from acadlink_scraper.scrapers.departments import (parse_department_page, parse_web2_dept_options,
                                                   sitemap_department_urls)
from acadlink_scraper.scrapers.dept_page import head_from_council, head_word_signature, parse_sections, same_person
from acadlink_scraper.scrapers.faculty_members import parse_instructor_list, parse_instructor_profile
from acadlink_scraper.scrapers.generic_page import parse_generic_page
from acadlink_scraper.scrapers.leadership import parse_dean
from acadlink_scraper.scrapers.study_plans import parse_plan
from acadlink_scraper.term import term_from_header

FX = Path(__file__).parent / "fixtures"


def fx(name: str) -> str:
    return (FX / name).read_text(encoding="utf-8")


# ---------------- web2 ----------------

def test_schedule_rows_and_forward_fill():
    rows, total = parse_schedule(fx("web2_schedule_fac9.html"))
    assert total == 187
    assert len(rows) == 9
    first, second = rows[0], rows[1]
    assert first["course_code"] == "901200" and first["section"] == "1"
    assert second["course_code"] == "901200", "الشعبة الثانية يجب أن تأخذ رمز المادة من السطر السابق"
    assert second["instructor"] == "ابتسام فارس موسى المشاقبه"
    assert second["room"] == "قاعة الدراسات العليا"
    assert first["time_start"] == "8.30 AM" and first["time_end_24h"] == "10:00"
    assert first["days"] == ["الاثنين", "الأربعاء"]
    assert first["delivery_mode"] == "وجاهي" and first["credit_hours"] == 3
    assert all(r["course_code"] for r in rows)


def test_time_conversion():
    assert to_24h("2.30 PM") == "14:30"
    assert to_24h("12.00 PM") == "12:00"
    assert to_24h("garbage") is None


def test_term_from_schedule_header():
    t = term_from_header(fx("web2_schedule_main_header.html"))
    assert t.folder == "2026-2027_S2" and t.academic_year == "2026/2027"


def test_dept_list_ignores_all_and_commented():
    opts = parse_web2_dept_options(fx("web2_dept_list_fac9.html"))
    codes = [o["code"] for o in opts]
    assert codes == ["901", "902", "906", "908", "910"]
    assert "905" not in codes  # معلّق عليه بـ <!-- -->
    assert opts[3]["name"] == "علم البيانات والذكاء الاصطناعي"


def test_study_plan_groups_and_remedial():
    rows = parse_plan(fx("web2_plan_908_2026.html"))
    normal = [r for r in rows if not r["is_remedial"]]
    remedial = [r for r in rows if r["is_remedial"]]
    assert len(normal) == 4 and len(remedial) == 1
    assert normal[0]["requirement_group"] == "متطلبات الجامعة الاجبارية"
    assert normal[0]["group_required_hours"] == 18
    assert normal[2]["credit_hours"] == 0  # خدمة المجتمع
    assert normal[3]["prerequisite"] == "5002202"
    assert normal[3]["group_required_hours"] == 9
    assert remedial[0]["course_code"] == "1301099"
    assert any("العلوم العسكرية" in n for n in rows[0]["plan_notes"])


def test_bot_challenge_detection():
    assert looks_like_bot_challenge(fx("web2_tspd_challenge.html"))
    # صفحة web2 حقيقية فيها بيانات لا تُعتبر تحدّياً حتى لو فيها /TSPD/
    real = fx("web2_schedule_fac9.html").replace("<html", '<html><script src="/TSPD/?type=18"></script', 1)
    assert not looks_like_bot_challenge(real)


# ---------------- aabu.edu.jo ----------------

def test_instructor_list():
    items = parse_instructor_list(fx("aabu_instructors_dsai.html"))
    assert len(items) == 4
    a = items[0]
    assert a["name"] == "انس جبرين عطيه حسين" and a["position"] == "استاذ"
    assert a["extension"] == "3354" and a["instructor_id"] == "2717"
    assert items[3]["extension"] is None  # "—" تعني غير متوفر
    assert items[3]["position"] == "محاضر متفرغ/براتب استاذ مساعد"


def test_instructor_profile():
    p = parse_instructor_profile(fx("aabu_instructor_profile_2717.html"))
    assert p["email"] == "anasjh@aabu.edu.jo"
    assert p["extension"] == "3354" and p["position"] == "استاذ"
    assert "علم البيانات والذكاء الاصطناعي" in p["affiliation"]
    assert set(p["profile_links"]) == {"Google Scholar", "Scopus", "Orcid"}
    assert p["research"][0]["year"] == 2025
    assert p["research"][0]["venue"] == "Journal of Information Technology Education: Research"


def test_department_page_breadcrumb():
    info = parse_department_page(fx("aabu_department_dsai.html"))
    assert info["name"] == "علم البيانات والذكاء الاصطناعي"
    assert "faculty-of-prince-al-hussein-bin-abdallah-ii-for-it" in info["college_href"]


def test_department_head_and_conflict():
    s = parse_sections(fx("aabu_department_dsai.html"))
    assert head_from_council(s) == "د. انس جبرين"
    assert head_word_signature(s) == "د. سهيله ابو عويضه"
    assert not same_person(head_from_council(s), head_word_signature(s))
    assert same_person("د. سهيلة أبو عويضة", "سهيله فرحان احمد ابو عويضه")


def test_governance_items():
    items = build_items(parse_sections(fx("aabu_department_dsai.html")))
    kinds = [i["record_type"] for i in items]
    assert kinds.count("council_member") == 5
    assert kinds.count("committee") == 4
    comm = [i for i in items if i["record_type"] == "committee"]
    assert comm[0]["members"] == ["د. سهيلة أبو عويضة", "د. أمجد قطيش"]
    assert comm[3]["members"] == []  # "-" = لا أعضاء
    contact = [i for i in items if i["record_type"] == "contact"][0]["contact"]
    assert contact["البريد الإلكتروني"] == "anasjh@aabu.edu.jo"
    assert any(i["record_type"] == "page_section" and i["section"] == "نبذة عن القسم" for i in items)


def test_dean():
    d = parse_dean(fx("aabu_college_it.html"))
    assert d["name"] == "محمدعيسى رياض موسى الجرادات"
    assert d["badges"] == ["استاذ", "هيئة تدريسية"]
    assert d["college_name"] == "كلية الأمير الحسين بن عبدالله لتكنولوجيا المعلومات"


def test_course_descriptions():
    c = parse_course_descriptions(fx("aabu_course_descriptions_dsai.html"))
    assert len(c) == 2
    assert c[0] == {**c[0], "course_code": "908100", "course_name": "أساسيات علم البيانات",
                    "credit_hours": 3, "plan_year": 2021, "prerequisite": None}
    assert c[0]["description"].startswith("This course introduces")


def test_ads_listing_and_filter():
    ads = parse_ads_listing(fx("aabu_advertisements.html"))
    assert len(ads) == 3
    assert ads[0]["date_iso"] == "2026-12-14" and ads[0]["path"] == "/ar/advertisements/item-13"
    assert not is_college_related(ads[1]["title"], ["تكنولوجيا المعلومات", "علم الحاسوب"])
    assert is_college_related("ورشة في كلية تكنولوجيا المعلومات", ["تكنولوجيا المعلومات"])


def test_sitemap_parsing():
    xml = fx("aabu_sitemap_excerpt.xml")
    depts = sitemap_department_urls(xml, ("prod.aabu.edu.jo", "aabu.edu.jo"))
    assert "https://aabu.edu.jo/ar/college-departments/cybersecurity" in depts
    assert all("/en/" not in u for u in depts) and len(depts) == 4
    news = news_urls_from_sitemap(xml, ["faculty-of-information-technology"], ("prod.aabu.edu.jo", "aabu.edu.jo"))
    assert len(news) == 1 and "faculty-of-information-technology" in news[0]


def test_calendar_api():
    ev = parse_calendar_api(fx("aabu_calendar_api_2026_level1.json"))
    assert len(ev) == 5
    assert ev[0]["event"] == "مدة الانسحاب والاضافة مع الترصيد"
    assert ev[0]["start_date"] == "2026-09-27" and ev[0]["end_date"] == "2026-10-01"
    assert ev[1]["end_date"] is None  # حدث بيوم واحد
    assert ev[3]["seq_no"] == 998 and ev[3]["semester_name"] == "الفصل الأول" and ev[3]["level_name"] == "بكالوريوس"
    assert parse_calendar_api('{"success": false}') == []


def test_calendar_html_fallback():
    html = ('<main><table class="table-bordered"><thead><tr><th>الحدث</th><th>من</th><th>الى</th></tr></thead><tbody>'
            '<tr><td>مدة التدريس للفصل الأول 2027/2026</td><td dir="ltr">11/10/2026</td><td dir="ltr">14/01/2027</td></tr>'
            '<tr><td>بدء العام الجامعي</td><td>04/10/2026</td><td>-</td></tr></tbody></table></main>')
    rows = parse_calendar_html(html)
    assert rows[0]["start_date"] == "2026-10-11" and rows[0]["end_date"] == "2027-01-14"
    assert rows[1]["end_date"] is None
    assert parse_calendar_html(fx("aabu_calendar_empty.html")) == []


def test_generic_page_drops_footer():
    p = parse_generic_page(fx("aabu_department_dsai.html"), "https://aabu.edu.jo/ar/x")
    assert p["title"] == "علم البيانات والذكاء الاصطناعي"
    assert "info@aabu.edu.jo" not in p["text"]


@pytest.mark.parametrize("txt,iso", [("14 كانون الأول 2026", "2026-12-14"), ("25-09-2024", "2024-09-25"),
                                     ("2026/02/01", "2026-02-01"), ("بدون تاريخ", None)])
def test_ar_dates(txt, iso):
    assert parse_ar_date(txt) == iso
