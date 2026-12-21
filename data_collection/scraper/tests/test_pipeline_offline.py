"""تشغيل كامل للـ pipeline بدون إنترنت: FakeSession يرجّع الـ fixtures.
يتأكد إن: المجلدات تنشأ، JSON/CSV/raw تنكتب، الفشل في مصدر لا يوقف الباقي،
وتقرير التغييرات يكشف "دكتور جديد" و"رئيس قسم تغيّر" بين فصلين.
"""
import json
from pathlib import Path

import yaml

from acadlink_scraper import pipeline
from acadlink_scraper.http import FetchError, Response

HERE = Path(__file__).parent
FX = HERE / "fixtures"
CFG = HERE.parent / "config.yaml"
DSAI = "https://aabu.edu.jo/ar/college-departments/data-science-and-artificial-intelligence"


class FakeSession:
    overrides: dict = {}

    def __init__(self, cfg):
        self.stats = {"requests": 0}
        self.routes = {
            "https://web2.aabu.edu.jo/nara/reg/MatProgram/mat_program_main.jsp": "web2_schedule_main_header.html",
            "https://web2.aabu.edu.jo/nara/reg/MatProgram/mat_program_hash_fac_no.jsp": "web2_schedule_fac9.html",
            "https://web2.aabu.edu.jo/nara/reg/MatProgram/dept_list.jsp": "web2_dept_list_fac9.html",
            "https://web2.aabu.edu.jo/plan/sec_list.jsp?fac_no=9": "web2_plan_sec_list_fac9.html",
            "https://aabu.edu.jo/sitemap.xml": "aabu_sitemap_excerpt.xml",
            DSAI: "aabu_department_dsai.html",
            DSAI + "/instructors": "aabu_instructors_dsai.html",
            DSAI + "/course-descriptions": "aabu_course_descriptions_dsai.html",
            "https://aabu.edu.jo/ar/college/faculty-of-prince-al-hussein-bin-abdallah-ii-for-it": "aabu_college_it.html",
            "https://aabu.edu.jo/ar/advertisements": "aabu_advertisements.html",
            "https://aabu.edu.jo/ar/calendar": "aabu_calendar_empty.html",
            "https://aabu.edu.jo/api/proxy/ingres/university_calendar?param1=2026&param2=1": "aabu_calendar_api_2026_level1.json",
        }

    def _resolve(self, url):
        if url in self.overrides:
            return self.overrides[url]
        if url in self.routes:
            return (FX / self.routes[url]).read_text(encoding="utf-8")
        if "/instructors/" in url:
            return (FX / "aabu_instructor_profile_2717.html").read_text(encoding="utf-8")
        if "plan_mat.jsp" in url and "b=908" in url:
            return (FX / "web2_plan_908_2026.html").read_text(encoding="utf-8")
        if "plan_mat.jsp" in url:
            return "<html><body>لا توجد خطة</body></html>"
        if "/college-departments/" in url:   # أقسام كليات أخرى
            return "<html><body><ul class='breadcrumb'><a href='/ar/college/faculty-of-law'>x</a></ul><h1>قسم آخر</h1></body></html>"
        raise FetchError(f"404 الصفحة غير موجودة: {url}")

    def get(self, url, **kw):
        self.stats["requests"] += 1
        t = self._resolve(url)
        return Response(url, 200, t, t.encode(), "text/html")

    def post(self, url, data, **kw):
        return self.get(url)

    def render(self, url, **kw):
        return self.get(url)

    def close(self):
        pass


def make_cfg(tmp_path, site="new"):
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    cfg["sites"]["main_site"] = site
    cfg["project"]["output_root"] = str(tmp_path / "scraped")
    cfg["project"]["team_sources_root"] = str(tmp_path / "team")
    cfg["http"]["delay_seconds"] = 0
    team = tmp_path / "team" / "waood"
    team.mkdir(parents=True)
    (team / "sources.json").write_text(json.dumps([{"document_id": "DEPT-1", "verification_status": "Verified",
        "source_url": "https://aabu.edu.jo/AR/collegesandinstitutes/IT/Departments/DSAI/Pages/default.aspx"}]),
        encoding="utf-8")
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return p


def test_full_run_and_change_report(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "PoliteSession", FakeSession)
    cfg = make_cfg(tmp_path)

    # ---- الفصل الأول (بيانات كما هي) ----
    assert pipeline.run(cfg, term_override="2026-2027_S1") == 0
    d1 = tmp_path / "scraped" / "2026-2027_S1"
    for name in ("departments", "course_schedule", "faculty_members", "leadership", "department_governance",
                 "course_descriptions", "study_plans", "announcements", "broken_links_check"):
        assert (d1 / f"{name}.json").exists(), name
        assert (d1 / f"{name}.csv").exists(), name
    assert any((d1 / "raw").rglob("*.html"))
    deps = json.loads((d1 / "departments.json").read_text(encoding="utf-8"))
    dsai = [d for d in deps if d["department_slug"] == "data-science-and-artificial-intelligence"][0]
    assert dsai["record_key"] == "dept-908" and dsai["source_site"] == "new"
    assert dsai["web2_code"] == "908"
    assert all(r["verification_status"] == "Pending" for r in deps)
    lead = json.loads((d1 / "leadership.json").read_text(encoding="utf-8"))
    head = [r for r in lead if r["record_key"] == "head-908"][0]
    assert "تعارض" in head["notes"]
    cal = json.loads((d1 / "academic_calendar.json").read_text(encoding="utf-8"))
    assert len(cal) == 5 and cal[0]["record_key"] == "L1-1124"
    links = json.loads((d1 / "broken_links_check.json").read_text(encoding="utf-8"))
    assert links[0]["ok"] is False
    report1 = (d1 / "changes_report.md").read_text(encoding="utf-8")
    assert "روابط مصادر معطّلة" in report1

    # ---- الفصل الثاني: دكتور جديد + رئيس قسم تغيّر ----
    inst = (FX / "aabu_instructors_dsai.html").read_text(encoding="utf-8")
    new_card = inst.split('<a class="instructor-card-link"')[1]
    new_card = ('<a class="instructor-card-link"' + new_card).replace("انس جبرين عطيه حسين", "ريم خالد الزعبي") \
        .replace("dr-anas-jebreen-ateyyeh-husain-2717", "reem-khaled-9999")
    api = "https://aabu.edu.jo/api/proxy/ingres/university_calendar?param1=2026&param2=1"
    FakeSession.overrides = {
        api: (FX / "aabu_calendar_api_2026_level1.json").read_text(encoding="utf-8").replace("2027-01-14", "2027-01-21"),
        DSAI + "/instructors": inst.replace('<div class="faculty-grid">', '<div class="faculty-grid">' + new_card),
        DSAI: (FX / "aabu_department_dsai.html").read_text(encoding="utf-8").replace(
            "<strong>د. انس جبرين</strong></td><td>رئيس القسم", "<strong>د. سهيلة أبو عويضة</strong></td><td>رئيس القسم"),
    }
    try:
        assert pipeline.run(cfg, term_override="2026-2027_S2") == 0
    finally:
        FakeSession.overrides = {}
    report = (tmp_path / "scraped" / "2026-2027_S2" / "changes_report.md").read_text(encoding="utf-8")
    assert "عضو هيئة تدريس جديد" in report and "ريم خالد الزعبي" in report
    assert "تغيّر **رئيس القسم**" in report
    assert "الفصل السابق (2026-2027_S1)" in report
    assert "موعد تغيّر" in report and "2027-01-21" in report


def test_weekly_vs_per_term(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "PoliteSession", FakeSession)
    cfg = make_cfg(tmp_path)
    pipeline.run(cfg, term_override="2026-2027_S1", only=["faculty_members"])
    summ = lambda: json.loads((tmp_path / "scraped" / "2026-2027_S1" / "last_run_summary.json").read_text(encoding="utf-8"))
    assert summ()["results"]["faculty_members"]["status"] == "ok"
    pipeline.run(cfg, term_override="2026-2027_S1", only=["faculty_members"])
    assert summ()["results"]["faculty_members"]["status"] == "skipped"   # per_term: مرة لكل فصل
    pipeline.run(cfg, term_override="2026-2027_S1", only=["faculty_members"], force=True)
    assert summ()["results"]["faculty_members"]["status"] == "ok"
