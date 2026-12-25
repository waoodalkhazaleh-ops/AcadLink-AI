"""اختبارات الموقع القديم (SharePoint) على صفحات حقيقية محفوظة بتاريخ 2026-12-18."""
import json
from pathlib import Path

import yaml

from acadlink_scraper import pipeline
from acadlink_scraper.http import FetchError, Response
from acadlink_scraper.scrapers.legacy import split_person
from acadlink_scraper.scrapers.legacy.academic_calendar import find_controls, form_fields, parse_calendar_tables
from acadlink_scraper.scrapers.legacy.announcements import parse_detail, parse_listing
from acadlink_scraper.scrapers.legacy.course_descriptions import parse_course_list
from acadlink_scraper.scrapers.legacy.department_governance import parse_committees
from acadlink_scraper.scrapers.legacy.departments import find_department_links, find_subpages
from acadlink_scraper.scrapers.legacy.faculty_members import parse_professor, parse_staff_list, split_position
from acadlink_scraper.scrapers.legacy.leadership import parse_administration, parse_contact_head
from acadlink_scraper.scrapers.legacy.student_forms import parse_forms
from acadlink_scraper.site import looks_legacy, looks_new

FX = Path(__file__).parent / "fixtures"
LG = FX / "legacy"
CFG = Path(__file__).parent.parent / "config.yaml"
B = "https://aabu.edu.jo"
DSAI = B + "/AR/collegesandinstitutes/IT/Departments/DSAI/Pages/"


def lg(n):
    return (LG / n).read_text(encoding="utf-8")


def test_site_detection():
    assert looks_legacy(lg("home_legacy.html"))
    assert not looks_new(lg("home_legacy.html"))
    assert looks_new('<script src="/_next/static/chunks/a.js"></script>')


def test_department_links_and_subpages():
    links = find_department_links(lg("college_it_home.html"), B + "/AR/collegesandinstitutes/IT/Pages/default.aspx")
    assert [c for c, _ in links] == ["CS", "cis", "DSAI", "CyberSecurity", "IT"]
    sub = find_subpages(lg("dept_dsai_home.html"), DSAI + "default.aspx")
    assert sub["staff_url"].endswith("departmentstaff.aspx?typecode=2&main=5&sectiontype=5")
    assert sub["committees_url"].endswith("boardandcommitees.aspx")
    assert sub["contact_url"].endswith("ContactUs.aspx")
    assert sub["forms_url"].endswith("Forms.aspx")
    assert sub["head_message_url"].endswith("DeanMessage.aspx")


def test_staff_list():
    s = parse_staff_list(lg("departmentstaff_dsai.html"), DSAI)
    assert len(s) == 4
    assert s[1]["name"] == "سهيله فرحان احمد ابو عويضه"
    assert s[1]["academic_rank"] == "استاذ مساعد" and s[1]["administrative_role"] == "رئيس قسم اكاديمي"
    assert s[2]["instructor_id"] == "2717" and s[2]["administrative_role"] == "مساعد عميد"
    assert s[3]["academic_rank"] == "محاضر متفرغ/براتب استاذ مساعد" and s[3]["administrative_role"] is None
    assert "ProfessorDetails.aspx?ItemId=" in s[0]["profile_url"]


def test_split_position():
    assert split_position("استاذ") == ("استاذ", None)
    assert split_position("استاذ/مساعد عميد") == ("استاذ", "مساعد عميد")


def test_professor_page():
    p = parse_professor(lg("professor_2717.html"))
    assert p["name"] == "انس جبرين عطيه حسين" and p["position"] == "استاذ/مساعد عميد"
    assert p["email"] == "anasjh@aabu.edu.jo"
    assert p["extensions"] == ["3380", "3354"]
    assert p["profile_links"]["ORCID"].startswith("https://orcid.org/0000-0001-8690-2176")
    assert p["profile_links"]["LinkedIn"] == "https://linkedin.com/in/anas-jh-061bb5104"
    assert len(p["research"]) == 2 and p["research"][0]["year"] == 2025
    assert p["research"][0]["title_en"].startswith("ChatGPT for Operating Systems")
    assert p["qualifications"] == [] and p["experience"] == []


def test_split_person():
    assert split_person("الاستاذ الدكتور محمدعيسى رياض موسى الجرادات") == ("الاستاذ الدكتور", "محمدعيسى رياض موسى الجرادات")
    assert split_person("الدكتورمحمود صالح")[1] == "محمود صالح"


def test_administration():
    ppl = parse_administration(lg("collegeadministration.html"))
    roles = [p["role"] for p in ppl]
    assert roles[0] == "عميد كلية تكنولوجيا المعلومات"
    assert ppl[0]["name"] == "محمدعيسى رياض موسى الجرادات" and ppl[0]["extension"] == "3351"
    assert ppl[0]["email"] == "mi_jaradat@aabu.edu.jo"
    dsai = [p for p in ppl if "علم البيانات" in p["role"]][0]
    assert dsai["name"] == "نجاح مثقال علي الشنابلة" and dsai["email"] == "najah2746@aabu.edu.jo"
    cs = [p for p in ppl if p["role"] == "رئيس قسم علم الحاسوب"][0]
    assert cs["name"] == "اريج راتب الشرمان"


def test_contact_head():
    c = parse_contact_head(lg("contactus_dsai.html"))
    assert c == {"name": "نجاح مثقال الشنابلة", "email": "najah2746@aabu.edu.jo", "extension": "3359"}


def test_committees_free_text():
    cs = parse_committees(lg("boardandcommitees_dsai.html"))
    names = [c["committee"] for c in cs]
    assert names == ["لجنة ضبط الجودة للقسم", "لجنة البحث العلمي", "لجنة الدراسات العليا", "اللجنة الإجتماعية",
                     "منسق مشاريع التخرج", "لجنة الارشاد الأكاديمي في قسم علم البيانات والذكاء الاصطناعي", "لجنة التدريب الميداني"]
    assert cs[1]["chair"] == "د. نجاح الشنابله" and cs[1]["members"] == ["د. سهيلة أبو عويضة", "د. امجد قطيش"]
    assert cs[2]["chair"] == "د. نجاح الشنابله"            # "(رئيسا)" ملتصق بدون مسافة
    assert cs[4]["chair"] == "د. علاء العموش" and cs[4]["members"] == []
    assert len(cs[5]["members"]) == 5


def test_course_list():
    c = parse_course_list(lg("coursedescription_908.html"))
    assert len(c) == 5 and c[0]["course_code"] == "908271" and c[1]["credit_hours"] == 1
    assert c[4]["course_code"] == "5002200" and c[0]["syllabus_url"] is None


def test_calendar_postback_parsing():
    c = find_controls(lg("calendar_form_initial.html"))
    assert c["year"].endswith("$ddSearch") and c["degree"].endswith("$ddDegree")
    assert c["years"] == ["2025", "2026"]
    f = form_fields(lg("calendar_form_initial.html"))
    assert f["__VIEWSTATE"] == "VSTATE123" and not any(k.endswith("btnView") for k in f)
    c2 = find_controls(lg("calendar_form_after_year.html"))
    assert c2["degree_options"] == ["بكالوريوس", "دراسات عليا"]
    ev = parse_calendar_tables(lg("calendar_result_2026_bachelor.html"))
    assert len(ev) == 5
    assert ev[0]["event"] == "مدة الانسحاب والاضافة مع الترصيد" and ev[0]["start_date"] == "2026-09-27"
    assert ev[1]["end_date"] is None
    assert ev[3]["semester_name"] == "الفصل الثاني" and ev[3]["start_date"] == "2027-02-14"
    assert ev[4]["event"].startswith("مدة الانسحاب")          # "_" الزائدة أُزيلت


def test_announcements_listing_and_detail():
    items = parse_listing(lg("all_announcements.html"), B + "/AR/Pages/AllAnnouncements.aspx")
    assert len(items) == 3 and items[0]["date_iso"] == "2026-12-13"
    assert items[2]["title"] == "اعلان هام بخصوص امتحان الكفاءة الجامعية"
    news = parse_listing(lg("college_it_home.html"), B + "/AR/collegesandinstitutes/IT/Pages/default.aspx")
    assert len(news) == 1 and news[0]["date_iso"] == "2026-05-31" and news[0]["title_truncated"]
    d = parse_detail(lg("announcement_details_787.html"), B + "/AR/Pages/AnnouncementsDetails.aspx?ItemId=787")
    assert d["title"] == "إعلان بيع بقايا الأعشاب ومخلفات تقليم الأشجار"
    assert d["date_iso"] == "2026-12-13" and "دائرة الدعم اللوجستي" in d["text"]


def test_forms():
    f = parse_forms(lg("forms_dsai.html"), DSAI + "Forms.aspx")
    assert [x["label"] for x in f] == ["الوصف المبدئي للمشروع.doc", "نموذج موافقة المشرف_2627.docx"]


# ------------------------------------------------------------ full offline run (legacy)

class LegacySession:
    def __init__(self, cfg):
        self.stats = {"requests": 0}
        self.posts = 0

    def _f(self, n):
        return (LG / n).read_text(encoding="utf-8")

    def get(self, url, **kw):
        u = url.lower()
        routes = [("mat_program_main", (FX / "web2_schedule_main_header.html")), ]
        for needle, path in routes:
            if needle in u:
                return self._r(url, path.read_text(encoding="utf-8"))
        table = {
            "/ar/pages/default.aspx": "home_legacy.html",
            "/it/pages/default.aspx": "college_it_home.html",
            "/departments/dsai/pages/default.aspx": "dept_dsai_home.html",
            "departmentstaff.aspx": "departmentstaff_dsai.html",
            "professordetails.aspx": "professor_2717.html",
            "collegeadministration.aspx": "collegeadministration.html",
            "contactus.aspx": "contactus_dsai.html",
            "boardandcommitees.aspx": "boardandcommitees_dsai.html",
            "coursedescription.aspx": "coursedescription_908.html",
            "academiccalendar.aspx": "calendar_form_initial.html",
            "allannouncements.aspx": "all_announcements.html",
            "announcementsdetails.aspx": "announcement_details_787.html",
            "newsdetails.aspx": "announcement_details_787.html",
            "deanmessage.aspx": "dept_dsai_home.html",
            "about-department.aspx": "dept_dsai_home.html",
            "programstudyplan.aspx": "programStudyPlan_dsai.html",
            "/legalaffairs/pages/": "legal_students.html",
            "hourfeesforundergraduate.aspx": "fees_undergraduate.html",
            "registrationunit/pages/forms.aspx": "registration_forms.html",
            "/departments/dsai/pages/forms.aspx": "forms_dsai.html",
        }
        for needle, f in table.items():
            if needle in u:
                return self._r(url, self._f(f))
        if u.endswith((".pdf", ".doc", ".docx")):
            return Response(url, 200, "", b"%PDF-1.4 fake", "application/pdf")
        if "sec_list.jsp" in u:
            return self._r(url, (FX / "web2_plan_sec_list_fac9.html").read_text(encoding="utf-8"))
        if "plan_mat.jsp" in u:
            return self._r(url, (FX / "web2_plan_908_2026.html").read_text(encoding="utf-8") if "b=908" in u else "<html></html>")
        if "/departments/" in u and "/pages/default.aspx" in u:
            return self._r(url, "<html><head><title>قسم آخر</title></head><body></body></html>")
        raise FetchError(f"404 الصفحة غير موجودة: {url}")

    def post(self, url, data, **kw):
        u = url.lower()
        if "dept_list.jsp" in u:
            return self._r(url, (FX / "web2_dept_list_fac9.html").read_text(encoding="utf-8"))
        if "mat_program_hash" in u:
            return self._r(url, (FX / "web2_schedule_fac9.html").read_text(encoding="utf-8"))
        if "academiccalendar" in u:
            if data.get("__EVENTTARGET", "").endswith("ddSearch"):
                return self._r(url, self._f("calendar_form_after_year.html"))
            assert data.get("__VIEWSTATE") == "VSTATE456", "لازم نرسل الـ VIEWSTATE من خطوة اختيار السنة"
            return self._r(url, self._f("calendar_result_2026_bachelor.html"))
        raise FetchError("unexpected POST " + url)

    def render(self, url, **kw):
        return self.get(url)

    def _r(self, url, t):
        self.stats["requests"] += 1
        return Response(url, 200, t, t.encode(), "text/html")

    def close(self):
        pass


def test_full_legacy_run(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "PoliteSession", LegacySession)
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    cfg["project"]["output_root"] = str(tmp_path / "scraped")
    cfg["project"]["team_sources_root"] = str(tmp_path)
    cfg["http"]["delay_seconds"] = 0
    cfg["legacy"]["custom_page_urls"] = []
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    assert pipeline.run(p, term_override="2026-2027_S2") == 0
    d = tmp_path / "scraped" / "2026-2027_S2"
    summary = json.loads((d / "last_run_summary.json").read_text(encoding="utf-8"))
    assert summary["site"] == "legacy"
    fac = json.loads((d / "faculty_members.json").read_text(encoding="utf-8"))
    anas = [r for r in fac if r["record_key"] == "908-2717"][0]
    assert anas["email"] == "anasjh@aabu.edu.jo" and anas["administrative_role"] == "مساعد عميد"
    assert anas["source_site"] == "legacy" and anas["verification_status"] == "Pending"
    lead = json.loads((d / "leadership.json").read_text(encoding="utf-8"))
    dean = [r for r in lead if r["record_key"] == "college-dean"][0]
    assert dean["role_holder_name"] == "محمدعيسى رياض موسى الجرادات"
    head = [r for r in lead if r["record_key"] == "head-908"][0]
    assert head["role_holder_name"] == "نجاح مثقال علي الشنابلة"
    assert "تعارض" in head["notes"] and "سهيله" in head["notes"]          # قائمة الهيئة تقول سهيلة
    assert not any("مساعد" in (r.get("role") or "") for r in lead)        # قرار الفريق
    cal = json.loads((d / "academic_calendar.json").read_text(encoding="utf-8"))
    assert len(cal) == 5 and {r["semester_name"] for r in cal} == {"الفصل الأول", "الفصل الثاني"}
    gov = json.loads((d / "department_governance.json").read_text(encoding="utf-8"))
    assert sum(r["record_type"] == "committee" for r in gov) == 7
    report = (d / "changes_report.md").read_text(encoding="utf-8")
    assert "القديم (SharePoint)" in report
    pages = json.loads((d / "department_pages.json").read_text(encoding="utf-8"))
    plan = [r for r in pages if r["page_slug"] == "programStudyPlan"][0]
    assert len(plan["attachments"]) == 2 and (d / "documents" / plan["attachments"][0]["file_name"]).exists()
    forms = json.loads((d / "student_forms.json").read_text(encoding="utf-8"))
    assert len(forms) >= 2 and all(f["file_name"] for f in forms)
    assert any(f["owner"] == "دائرة القبول والتسجيل" for f in forms)
    regs = json.loads((d / "regulations.json").read_text(encoding="utf-8"))
    bach = [r for r in regs if r["record_key"] == "students-45"][0]
    assert bach["title"] == "تعليمات منح درجة البكالوريوس في جامعة آل البيت" and bach["file_name"] == "regulation_students_45.pdf"
    assert bach["sha256"] and bach["notes"]                     # ملف وهمي → ملاحظة "تعذّر قراءة PDF"
    fees = json.loads((d / "fees.json").read_text(encoding="utf-8"))
    assert {r["college"] for r in fees if r["has_college_column"]} == {"كلية الأمير الحسين بن عبدالله لتكنولوجيا المعلومات"}
    assert any(not r["has_college_column"] for r in fees)


def test_department_pages_discovery_and_parse():
    from acadlink_scraper.scrapers.legacy.department_pages import discover_pages, parse_page
    pages = discover_pages(lg("dept_dsai_home.html"), DSAI + "default.aspx")
    assert any(p.endswith("programStudyPlan.aspx") for p in pages)
    assert not any(s in p.lower() for p in pages for s in ("departmentstaff", "contactus", "boardandcommitees", "web2"))
    p = parse_page(lg("programStudyPlan_dsai.html"), DSAI + "programStudyPlan.aspx")
    assert p["title"] == "الخطة الدراسية للبرنامج"
    assert len(p["attachment_urls"]) == 2 and p["attachment_urls"][0].endswith(".pdf")


def test_regulations_listdata():
    from acadlink_scraper.scrapers.legacy.regulations import parse_list_data, title_from_filename, wanted
    rows = parse_list_data(lg("legal_students.html"))
    assert len(rows) == 3
    assert rows[1]["file_name_original"] == "تعليمات منح درجة البكالوريوس في جامعة آل البيت.pdf"
    assert rows[1]["file_ref"].startswith("/AR/Departments/legalaffairs/DocLib3/")
    assert rows[0]["unique_id"] == "C4F74487-EA39-4947-9D82-1FF29FEF71B2" and rows[1]["item_id"] == "45"
    t = title_from_filename(rows[1]["file_name_original"])
    assert t == "تعليمات منح درجة البكالوريوس في جامعة آل البيت"
    assert wanted("أسس رد الرسوم الجامعية وترصيدها", {"include_keywords": ["رسوم"]})
    assert not wanted("نظام صندوق إسكان العاملين", {"include_keywords": ["الطلبة", "رسوم"]})


def test_pdf_text_extraction_handles_bad_files():
    from acadlink_scraper.scrapers.legacy.regulations import extract_pdf_text
    text, note = extract_pdf_text(b"not a pdf")
    assert text is None and note


def test_fee_tables():
    from acadlink_scraper.scrapers.legacy.fees import parse_fee_tables
    rows = parse_fee_tables(lg("fees_undergraduate.html"))
    t1 = [r for r in rows if r["table_index"] == 1]
    assert len(t1) == 3 and t1[0]["college"] == "كلية الشريعة" and t1[0]["specialization"] == "الفقه وأصوله"
    assert t1[0]["values"]["عدد الساعات"] == "30" or t1[0]["columns_matched_header"]
    assert list(t1[0]["values"])[:3] == ["الكلية", "التخصص", "البرنامج العادي"]
    gen = [r for r in rows if r["table_index"] == 2][0]
    assert gen["has_college_column"] is False and gen["program_row"] == "بكالوريوس عادي"
    assert gen["values"]["المجموع"] == "15"


def test_registration_forms_dedup():
    f = parse_forms(lg("registration_forms.html"), B + "/AR/Departments/registrationunit/Pages/Forms.aspx")
    assert len(f) == 2
    assert f[0]["label"] == "نموذج (1) إعطاء فرصة"


def test_announcement_topics():
    from acadlink_scraper.scrapers.legacy.announcements import topics_of
    assert "exams" in topics_of("برنامج الامتحانات النهائية للفصل الأول")
    assert topics_of("اعلان التعاقد مع محاضرين") == []
