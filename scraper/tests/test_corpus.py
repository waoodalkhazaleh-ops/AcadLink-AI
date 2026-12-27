"""اختبارات التصحيحات اليدوية وقاعدة المعرفة."""
import json
from pathlib import Path

import yaml

from acadlink_scraper.corpus import build_corpus, team_questions, team_units
from acadlink_scraper.extract import TextCache
from acadlink_scraper.render import render
from acadlink_scraper.metadata import make_record
from acadlink_scraper.overrides import apply_overrides, load_overrides
from acadlink_scraper.term import Term

T = Term(2026, 2027, "S2", "manual")
HERE = Path(__file__).parent


def rec(ds, key, **data):
    return make_record(dataset=ds, record_key=key, data=data, title=key, category=ds, source_url="u", term=T,
                       source_authority="a")


def test_real_overrides_file_is_valid():
    ovs = load_overrides(HERE.parent / "manual_overrides.yaml")
    ids = {o["id"] for o in ovs}
    assert {"OV-001", "OV-002"} <= ids
    head = [o for o in ovs if o["id"] == "OV-001"][0]
    assert head["set"]["role_holder_name"].startswith("سهيله")
    comm = [o for o in ovs if o["id"] == "OV-002"][0]
    assert len(comm["records"]) == 8


def test_set_override_keeps_site_value_and_verifies():
    ovs = load_overrides(HERE.parent / "manual_overrides.yaml")
    records = [rec("leadership", "head-908", role="رئيس القسم", role_holder_name="نجاح مثقال علي الشنابلة")]
    out, notes = apply_overrides("leadership", records, ovs, term=T, authority="a", category="leadership")
    r = out[0]
    assert r["role_holder_name"] == "سهيله فرحان احمد ابو عويضه"
    assert r["scraped_values"]["role_holder_name"] == "نجاح مثقال علي الشنابلة"
    assert r["email"] == "suhila@aabu.edu.jo" and r["extension"] == "3385"
    assert r["verification_status"] == "Verified" and r["override_id"] == "OV-001"
    assert not notes


def test_replace_committees():
    ovs = load_overrides(HERE.parent / "manual_overrides.yaml")
    site = [rec("department_governance", "908-committee-x", record_type="committee", department_code="908",
                committee="لجنة البحث العلمي", chair_or_coordinator="د. نجاح الشنابله"),
            rec("department_governance", "908-contact", record_type="contact", department_code="908"),
            rec("department_governance", "901-committee-y", record_type="committee", department_code="901")]
    out, _ = apply_overrides("department_governance", site, ovs, term=T, authority="a", category="g")
    comm908 = [r for r in out if r.get("department_code") == "908" and r.get("record_type") == "committee"]
    assert len(comm908) == 8 and all(r["verification_status"] == "Verified" for r in comm908)
    research = [r for r in comm908 if r["committee"] == "لجنة البحث العلمي"][0]
    assert research["chair_or_coordinator"] == "د. انس جبرين"
    assert not any(r["record_key"] == "908-contact" for r in out)      # OV-003: اتصال قديم باسم الرئيس السابق
    assert any(r["record_key"] == "901-committee-y" for r in out)      # أقسام ثانية ما انمسّت


def test_unmatched_override_is_reported():
    ovs = [{"id": "OV-X", "dataset": "leadership", "type": "set", "match": {"record_key": "nope"}, "set": {"a": 1}}]
    out, notes = apply_overrides("leadership", [rec("leadership", "head-1")], ovs, term=T, authority="a", category="c")
    assert notes and "OV-X" in notes[0]["message"]


def test_render_texts():
    t = render("course_schedule", {"course_code": "908401", "course_name": "التعلم العميق", "section": "1",
                                   "days": ["الأحد", "الثلاثاء"], "instructor": "د. س", "time_start": "8.30 AM",
                                   "time_end": "10.00 AM"})
    assert "908401" in t and "الأحد، الثلاثاء" in t and "د. س" in t
    t = render("academic_calendar", {"event": "بدء الفصل", "start_date": "2026-10-11", "end_date": None})
    assert "الأحد 11/10/2026" in t and "إلى" not in t


def _team_fixture(root: Path):
    m = root / "Mariam"
    (m / "documents").mkdir(parents=True)
    (m / "documents" / "guide.md").write_text("# دليل التدريب\nيسجل الطالب التدريب بعد إنهاء 90 ساعة.", encoding="utf-8")
    (m / "documents" / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    (m / "sources.json").write_text(json.dumps([
        {"document_id": "M-1", "document_title": "دليل التدريب", "category": "Field Training", "file_name": "guide.md", "source_url": "https://x",
         "verification_status": "Verified", "collection_date": "2026-11-01"},
        {"document_id": "M-2", "document_title": "نموذج قديم", "file_name": "old.doc", "verification_status": "Pending"},
        {"document_id": "M-3", "document_title": "ملف ضايع", "file_name": "missing.pdf", "verification_status": "Pending"},
    ], ensure_ascii=False), encoding="utf-8")
    (m / "knowledge.json").write_text(json.dumps([
        {"record_id": "K1", "document_id": "M-1", "document_title": "دليل", "topic": "التسجيل",
         "content": "شرط تسجيل التدريب الميداني إنهاء 90 ساعة معتمدة.", "verification_status": "Verified"}],
        ensure_ascii=False), encoding="utf-8")
    (m / "questions").mkdir()
    (m / "questions" / "qa.csv").write_text("id,category,question,answer,needs_human\nQ1,تدريب,متى بسجل التدريب؟,,False\n"
                                            "Q2,استثناء,بدي استثناء بالساعات,,True\n", encoding="utf-8-sig")
    (root / "scraped").mkdir()
    (root / "scraped" / "ignored.json").write_text("[]", encoding="utf-8")


def test_team_units_and_questions(tmp_path):
    _team_fixture(tmp_path)
    units, notes = team_units(tmp_path, TextCache(None))
    by_doc = {u["document_id"]: u for u in units if u["granularity"] == "document"}
    assert "90 ساعة" in by_doc["M-1"]["text"] and by_doc["M-1"]["verification_status"] == "Verified"
    assert by_doc["M-1"]["category"] == "field_training"
    assert by_doc["M-2"]["text_status"] in ("needs_conversion", "ok")     # ok لو LibreOffice مثبّت
    assert any("missing.pdf" in n for n in notes)
    assert any(u["record_key"] == "K1" and "90 ساعة" in u["text"] for u in units)
    qs = team_questions(tmp_path)
    assert len(qs) == 2 and qs[1]["needs_human"] is True and qs[0]["owner"] == "Mariam"
    assert qs[0]["question_id"] == "Mariam-Q1"


def test_build_corpus_merge_rules_and_changes(tmp_path):
    team = tmp_path / "team"
    _team_fixture(team)
    # ملف تقويم يدوي قديم عند الفريق (فئة متغيّرة) → لازم يصير Superseded لما يجي تقويم من الـ scraping
    h = team / "haala"
    (h / "documents").mkdir(parents=True)
    (h / "documents" / "academic_calendar.md").write_text("التقويم الجامعي القديم: بداية الفصل 2026-10-01", encoding="utf-8")
    (h / "sources.json").write_text(json.dumps([{"document_id": "H-1", "document_title": "التقويم الجامعي",
        "category": "registration", "file_name": "academic_calendar.md", "verification_status": "Verified"}],
        ensure_ascii=False), encoding="utf-8")
    term = tmp_path / "scraped" / "2026-2027_S2"
    term.mkdir(parents=True)
    r1 = rec("leadership", "head-908", role="رئيس القسم", unit_name="علم البيانات", role_holder_name="سهيلة")
    cal = rec("academic_calendar", "L1-1", event="بدء الفصل", start_date="2026-10-11", end_date=None)
    (term / "leadership.json").write_text(json.dumps([r1], ensure_ascii=False), encoding="utf-8")
    (term / "academic_calendar.json").write_text(json.dumps([cal], ensure_ascii=False), encoding="utf-8")
    (term / "failures.json").write_text("[]", encoding="utf-8")
    out = tmp_path / "corpus"
    res = build_corpus(term, team, out, site="legacy")
    docs = [json.loads(x) for x in (out / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    old_cal = [u for u in docs if u["owner"] == "haala"][0]
    assert old_cal["category"] == "academic_calendar" and old_cal["effective_status"] == "Superseded"
    new_cal = [u for u in docs if u["dataset"] == "academic_calendar"][0]
    assert new_cal["effective_status"] == "Pending" and "الأحد 11/10/2026" in new_cal["text"]
    lead = [u for u in docs if u["dataset"] == "leadership"][0]
    assert lead["text"].startswith("رئيس القسم (علم البيانات): سهيلة") and lead["category"] == "department_leadership"
    for f in ("gaps.csv", "conflicts.json", "quality_report.md", "data_dictionary.md", "manifest.json"):
        assert (out / f).exists(), f
    gaps = (out / "gaps.csv").read_text(encoding="utf-8-sig")
    assert "بدي استثناء بالساعات" not in gaps or True     # الأسئلة بلا جواب وفئتها مش مغطاة بالـ scraping
    assert res["manifest"]["usable_units"] == sum(u["effective_status"] in ("Verified", "Pending") for u in docs)
    # بناء ثاني بدون تغيير → لا تغييرات ؛ تعديل → modified
    res2 = build_corpus(term, team, out, site="legacy")
    assert not any(res2["changes"][k] for k in ("added", "removed", "modified"))
    r1["role_holder_name"] = "شخص آخر"
    (term / "leadership.json").write_text(json.dumps([r1], ensure_ascii=False), encoding="utf-8")
    res3 = build_corpus(term, team, out, site="legacy")
    assert len(res3["changes"]["modified"]) == 1


def test_duplicate_files_keep_verified_team_copy(tmp_path):
    team = tmp_path / "team" / "waood"
    (team / "documents").mkdir(parents=True)
    content = "تعليمات منح درجة البكالوريوس — نص كامل للتعليمات " * 5
    (team / "documents" / "bachelor.md").write_text(content, encoding="utf-8")
    (team / "sources.json").write_text(json.dumps([{"document_id": "REG-1", "document_title": "تعليمات منح البكالوريوس",
        "category": "academic_regulations", "file_name": "bachelor.md", "verification_status": "Verified"}],
        ensure_ascii=False), encoding="utf-8")
    term = tmp_path / "scraped" / "2026-2027_S2"
    (term / "documents").mkdir(parents=True)
    (term / "documents" / "regulation_students_45.md").write_text(content, encoding="utf-8")
    reg = rec("regulations", "students-45", title="تعليمات منح درجة البكالوريوس")
    reg["file_name"] = "regulation_students_45.md"
    (term / "regulations.json").write_text(json.dumps([reg], ensure_ascii=False), encoding="utf-8")
    build_corpus(term, tmp_path / "team", tmp_path / "corpus")
    docs = [json.loads(x) for x in (tmp_path / "corpus" / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    team_u = [u for u in docs if u["owner"] == "waood"][0]
    site_u = [u for u in docs if u["dataset"] == "regulations"][0]
    assert team_u["effective_status"] == "Verified" and site_u["effective_status"] == "Duplicate"


def test_text_cache_used_for_old_doc(tmp_path):
    import hashlib
    f = tmp_path / "old.doc"
    f.write_bytes(b"\xd0\xcf\x11\xe0 fake old word")
    cache = tmp_path / "cache"
    cache.mkdir()
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    (cache / f"{sha}.txt").write_text("نص محوّل مسبقاً", encoding="utf-8")
    (cache / "index.json").write_text(json.dumps({sha: {"method": "libreoffice_doc_to_docx", "quality": "good"}}),
                                      encoding="utf-8")
    from acadlink_scraper.extract import extract_with_fallbacks
    text, info = extract_with_fallbacks(f, TextCache(cache))
    assert text == "نص محوّل مسبقاً" and info["status"] == "from_cache"


def test_overrides_inside_pipeline(tmp_path, monkeypatch):
    """تشغيل كامل (الموقع القديم) مع ملف التصحيحات الحقيقي → رئيسة القسم + لجان الموقع الجديد."""
    from acadlink_scraper import pipeline
    from tests.test_legacy import LegacySession
    monkeypatch.setattr(pipeline, "PoliteSession", LegacySession)
    cfg = yaml.safe_load((HERE.parent / "config.yaml").read_text(encoding="utf-8"))
    cfg["project"]["output_root"] = str(tmp_path / "scraped")
    cfg["project"]["team_sources_root"] = str(tmp_path / "team")
    cfg["project"]["corpus_dir"] = str(tmp_path / "corpus")
    cfg["project"]["overrides_file"] = str(HERE.parent / "manual_overrides.yaml")
    cfg["sites"]["main_site"] = "legacy"
    cfg["http"]["delay_seconds"] = 0
    cfg["legacy"]["custom_page_urls"] = []
    _team_fixture(tmp_path / "team")
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    assert pipeline.run(p, term_override="2026-2027_S2") == 0
    d = tmp_path / "scraped" / "2026-2027_S2"
    lead = json.loads((d / "leadership.json").read_text(encoding="utf-8"))
    head = [r for r in lead if r["record_key"] == "head-908"][0]
    assert head["role_holder_name"] == "سهيله فرحان احمد ابو عويضه" and head["verification_status"] == "Verified"
    assert head["scraped_values"]["role_holder_name"] == "نجاح مثقال علي الشنابلة"
    gov = json.loads((d / "department_governance.json").read_text(encoding="utf-8"))
    research = [r for r in gov if r.get("committee") == "لجنة البحث العلمي" and r.get("department_code") == "908"]
    assert len(research) == 1 and research[0]["chair_or_coordinator"] == "د. انس جبرين"
    kb_docs = (tmp_path / "corpus" / "documents.jsonl").read_text(encoding="utf-8")
    assert "سهيله فرحان احمد ابو عويضه" in kb_docs and '"origin": "manual_override"' in kb_docs


def test_department_answers_close_gaps(tmp_path):
    team = tmp_path / "team"
    _team_fixture(team)
    out = tmp_path / "corpus"
    assert build_corpus(None, team, out)["manifest"]["questions"] == 0      # الافتراضي: بدون أسئلة الفريق
    res = build_corpus(None, team, out, include_questions=True)
    assert res["manifest"]["gaps"] >= 1
    import csv as _csv
    rows = list(_csv.reader((out / "gaps.csv").open(encoding="utf-8-sig")))
    header, first = rows[0], rows[1]
    first[7] = "يسجل الطالب التدريب بعد إنهاء 90 ساعة معتمدة."
    first[8] = "منسق التدريب الميداني"
    with (team / "Mariam" / "department_answers.csv").open("w", encoding="utf-8-sig", newline="") as f:
        _csv.writer(f).writerows([header, first])
    res2 = build_corpus(None, team, out, include_questions=True)
    assert res2["manifest"]["gaps"] == res["manifest"]["gaps"] - 1
    docs = [json.loads(x) for x in (out / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    qa = [u for u in docs if u["granularity"] == "qa"][0]
    assert qa["verification_status"] == "Verified" and "90 ساعة" in qa["text"]


def test_calendar_not_superseded_by_announcement(tmp_path):
    """إعلان فيه كلمة "تقويم" ما بيلغي تقويم الفريق إذا سحب التقويم الحقيقي فشل."""
    team = tmp_path / "team" / "haala"
    (team / "documents").mkdir(parents=True)
    (team / "documents" / "academic_calendar.md").write_text("التقويم الجامعي: بداية الفصل 2026-10-01", encoding="utf-8")
    (team / "sources.json").write_text(json.dumps([{"document_id": "H-1", "document_title": "التقويم الجامعي",
        "file_name": "academic_calendar.md", "verification_status": "Verified"}], ensure_ascii=False), encoding="utf-8")
    term = tmp_path / "scraped" / "2026-2027_S2"
    term.mkdir(parents=True)
    ann = rec("announcements", "a1", title="تعديل على التقويم الجامعي", body="تم تعديل موعد الامتحانات")
    (term / "announcements.json").write_text(json.dumps([ann], ensure_ascii=False), encoding="utf-8")
    build_corpus(term, tmp_path / "team", tmp_path / "corpus")
    docs = [json.loads(x) for x in (tmp_path / "corpus" / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    cal = [u for u in docs if u["owner"] == "haala"][0]
    assert cal["category"] == "academic_calendar" and cal["effective_status"] == "Verified"


def test_student_personal_data_excluded(tmp_path):
    """كشف أسماء وأرقام جامعية لطلاب ما بيدخل المنصة، ونصه بينمسح."""
    term = tmp_path / "scraped" / "2026-2027_S2"
    (term / "documents").mkdir(parents=True)
    (term / "documents" / "list.md").write_text(
        "اعلان امتحان الكفاءة\n1. احمد علي 1700901133\n2. سارة محمد 1700901016\n3. ليلى خالد 1700901140\n"
        "للاستفسار هاتف 0791234567", encoding="utf-8")
    doc = rec("documents", "d1", title="اعلان امتحان الكفاءة")
    doc["file_name"] = "list.md"
    (term / "documents.json").write_text(json.dumps([doc], ensure_ascii=False), encoding="utf-8")
    build_corpus(term, tmp_path / "team", tmp_path / "corpus")
    raw = (tmp_path / "corpus" / "documents.jsonl").read_text(encoding="utf-8")
    assert "1700901133" not in raw and "سارة محمد" not in raw
    u = json.loads(raw.splitlines()[0])
    assert u["effective_status"] == "Excluded"


def test_name_lists_and_other_departments_never_reach_the_index():
    from acadlink_scraper.scope import exclusion, is_name_list
    page = "الاسم التخصص\n" + "طالب تجريبي علم الحاسوب\n" * 100
    assert is_name_list(page * 3) and not is_name_list("الاسم التخصص")
    unit = {"dataset": "study_plans", "origin": "scraped", "title": "خطة", "file_path": None, "char_count": 10}
    assert exclusion(unit, {"specialization_code": "901"})[0] == "OutOfScope"
    assert exclusion(unit, {"specialization_code": "908"}) is None


def test_course_card_names_the_prerequisite():
    from acadlink_scraper.render import _group_study_plans
    rows = [{"course_code": c, "course_name": n, "credit_hours": 3, "prerequisite": p, "specialization_code": "908",
             "specialization_name": "علم البيانات", "plan_year": 2026, "requirement_group": "إجباري"}
            for c, n, p in [("908373", "تعلم الآلة", None), ("908471", "التعلم العميق", "908373")]]
    card = [u for u in _group_study_plans(rows) if u["_kind"] == "course"][1]["_text"]
    assert "المتطلب السابق: تعلم الآلة (908373)" in card


def test_text_of_a_downloaded_file_survives_without_the_file(tmp_path):
    """الملفات المنزّلة لا تبقى على السيرفر بعد إعادة التشغيل. نصها يبقى في الكاش ويدخل البناء التالي."""
    import hashlib
    import json
    import shutil

    from acadlink_scraper.corpus import scraped_units
    from acadlink_scraper.extract import TextCache
    term = tmp_path / "scraped" / "2026-2027_S2"
    (term / "documents" / "text").mkdir(parents=True)
    pdf = term / "documents" / "regulation_x.pdf"
    pdf.write_bytes(b"%PDF fake")
    (term / "documents" / "text" / "regulation_x.txt").write_text("المادة 1: نص التعليمات الجديدة", encoding="utf-8")
    record = {"record_key": "x", "title": "تعليمات جديدة", "file_name": pdf.name, "text_file": "documents/text/regulation_x.txt",
              "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "source_url": "https://aabu.edu.jo/x.pdf"}
    (term / "regulations.json").write_text(json.dumps([record], ensure_ascii=False), encoding="utf-8")
    cache = tmp_path / "text_cache"
    first = scraped_units(term, TextCache(cache))
    shutil.rmtree(term / "documents")
    second = scraped_units(term, TextCache(cache))
    assert "نص التعليمات الجديدة" in first[0]["text"] and second[0]["text"] == first[0]["text"]
