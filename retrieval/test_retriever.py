"""اختبارات البحث على داتا صغيرة وهمية (ما بتعتمد على الداتا الحقيقية).
التشغيل: python -m pytest retrieval -q
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from retrieval.retriever import Retriever  # noqa: E402
from arabic_text import preprocess  # noqa: E402


def _chunk(cid, title, text, cat="general", status="Pending", kb=None):
    return {"chunk_id": cid, "kb_id": kb or cid.split("#")[0], "title": title, "text": text, "category": cat,
            "category_ar": cat, "source_url": f"https://x/{cid}", "source_authority": None,
            "last_updated": "2026-12-19", "verification_status": status, "effective_status": status,
            "tokens": preprocess(f"{title}\n{text}")}


def _retriever(tmp_path, chunks):
    p = tmp_path / "chunks.jsonl"
    p.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in chunks), encoding="utf-8")
    return Retriever(chunks_path=p, index_path=tmp_path / "index.json"), p


CHUNKS = [
    _chunk("a#1", "رئيس قسم علم البيانات", "رئيسة القسم: د. سهيلة. البريد: suhila@aabu.edu.jo", "department_leadership",
           "Verified"),
    _chunk("b#1", "908303 تعلم الآلة - شعبة 1", "الوقت 10:00 الأيام الأحد والثلاثاء المدرس انس", "course_schedule"),
    _chunk("c#1", "رسوم الساعة", "رسوم الساعة المعتمدة لعلم البيانات 40 دينار", "fees_financial"),
    _chunk("c#2", "رسوم الساعة", "رسوم الساعة المعتمدة لعلم البيانات 40 دينار", "fees_financial", kb="c-copy"),
    _chunk("d#1", "نموذج A مقترح المشروع", "نموذج A هو الوصف المبدئي لمشروع التخرج", "graduation_project"),
]


def test_search_finds_right_chunk_and_cites_source(tmp_path):
    r, _ = _retriever(tmp_path, CHUNKS)
    res = r.search("مين رئيسة قسم علم البيانات")
    assert res[0]["kb_id"] == "a" and res[0]["source_url"] == "https://x/a#1"


def test_duplicates_removed_and_category_filter(tmp_path):
    r, _ = _retriever(tmp_path, CHUNKS)
    res = r.search("رسوم الساعة لعلم البيانات")
    assert sum(x["title"] == "رسوم الساعة" for x in res) == 1                 # النص المكرر طلع مرة وحدة
    only = r.search("تعلم الآلة شعبة", category="course_schedule")
    assert only and all(x["category"] == "course_schedule" for x in only)


def test_single_letter_form_names(tmp_path):
    r, _ = _retriever(tmp_path, CHUNKS)
    assert r.search("شو نموذج A")[0]["kb_id"] == "d"


def test_llm_pack_and_no_answer(tmp_path):
    r, _ = _retriever(tmp_path, CHUNKS)
    pack = r.retrieve_for_llm("مين رئيسة قسم علم البيانات")
    assert pack["context"].startswith("[1] رئيس قسم علم البيانات") and pack["sources"][0]["n"] == 1
    none = r.retrieve_for_llm("الطقس بكرا")
    assert none["has_answer"] is False and none["sources"] == []


def test_index_rebuilds_when_data_changes(tmp_path):
    r, p = _retriever(tmp_path, CHUNKS[:1])
    assert r.idx["n_chunks"] == 1
    p.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in CHUNKS), encoding="utf-8")
    assert Retriever(chunks_path=p, index_path=tmp_path / "index.json").idx["n_chunks"] == len(CHUNKS)
