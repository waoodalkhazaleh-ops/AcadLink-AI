from acadlink_scraper.diff import diff_records, highlights
from acadlink_scraper.metadata import make_document_id, make_record
from acadlink_scraper.term import Term, parse_term, term_from_date
from acadlink_scraper.text import clean_text, content_hash, normalize_ar, slugify_en

T = Term(2026, 2027, "S2", "manual")


def rec(key, **data):
    return make_record(dataset="faculty_members", record_key=key, data=data, title=key, category="x",
                       source_url="u", term=T, source_authority="a")


def test_clean_and_normalize():
    assert clean_text("  د.\xa0انس   جبرينـ ") == "د. انس جبرين"
    assert clean_text("<b>نص</b> <i>عربي</i>") == "نص عربي"
    assert clean_text("   ") is None
    assert normalize_ar("سهيلة أبو عويضة") == normalize_ar("سهيله ابو عويضه")
    assert normalize_ar("د. انس") == "انس"
    assert content_hash({"a": "إدارة"}) == content_hash({"a": "اداره "})


def test_record_metadata_fields():
    r = rec("dsai-2717", name="انس")
    for f in ("document_id", "source_url", "collection_date", "academic_year", "language", "verification_status"):
        assert f in r
    assert r["verification_status"] == "Pending"
    assert r["academic_year"] == "2026/2027" and r["term"] == "2026-2027_S2"
    assert r["publication_date"] is None  # لا تخمين


def test_document_ids_unique_for_arabic_keys():
    a = make_document_id("GOV", "dsai-committee-لجنه البحث")
    b = make_document_id("GOV", "dsai-committee-لجنه الدراسات")
    assert a != b and a.isascii()
    assert make_document_id("FAC", "dsai-2717") == "SCR-FAC-DSAI_2717"


def test_diff_added_removed_modified():
    old = [rec("1", name="أ", position="استاذ مساعد"), rec("2", name="ب", position="استاذ")]
    new = [rec("1", name="أ", position="استاذ مشارك"), rec("3", name="ج", position="محاضر")]
    d = diff_records(old, new)
    assert [r["record_key"] for r in d["added"]] == ["3"]
    assert [r["record_key"] for r in d["removed"]] == ["2"]
    assert d["modified"][0]["fields"] == {"position": ("استاذ مساعد", "استاذ مشارك")}
    hl = highlights("faculty_members", d)
    assert any("جديد" in h for h in hl) and any("رتبة" in h for h in hl)


def test_whitespace_only_change_is_not_a_change():
    d = diff_records([rec("1", name="انس  جبرين")], [rec("1", name="انس جبرين")])
    assert not d["modified"]


def test_terms():
    assert parse_term("2025-2026_S3").label_ar == "الفصل الصيفي 2025/2026"
    import datetime as dt
    assert term_from_date(dt.date(2026, 12, 16)).folder == "2026-2027_S1"
    assert term_from_date(dt.date(2027, 3, 1)).folder == "2026-2027_S2"
    assert slugify_en("Final Evaluation Form (2026).docx") == "final_evaluation_form_2026_docx"


def test_pdf_text_tidy_arabic_presentation_forms():
    from acadlink_scraper.extract import _tidy
    assert _tidy("ﻛﻠﯿﺔ اﻻﻣﯿﺮ") == "كلية الامير"
