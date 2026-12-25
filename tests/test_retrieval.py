import json

from retrieval.arabic import concepts, light_stem, normalize, tokens
from retrieval.bm25 import BM25
from retrieval.chunker import CHUNKS, clean, split_articles


def test_same_processing_for_question_and_document():
    assert normalize("الآلةُ إلى ٢٠٢٦") == "الاله الي 2026"
    assert tokens("ايميلها") == tokens("إيميل") and tokens("قاعتها") == tokens("القاعة")
    assert tokens("رئيسة القسم") == tokens("رئيس قسم")
    assert light_stem("تدريب") != light_stem("مدرب")


def test_glossary_bridges_student_words():
    assert any({"منتصف", "فصل"} <= alt for alts in concepts("متى الميد؟") for alt in alts)


def test_bm25_prefers_rare_words():
    index = BM25([["رسوم", "فصل"], ["فصل", "تدريب"], ["فصل"]])
    scores = index.scores({"تدريب": 1.0, "فصل": 1.0})
    assert max(scores, key=scores.get) == 1


def test_articles_are_chunks_and_references_are_not():
    text = "\n".join(["المادة (1:)", "يستثنى من ذلك ما ورد في", "المادة (24) من هذه التعليمات", "المادة (2:)", "نص ثان.",
                      "المادة (3:)", "نص.", "المادة (4:)", "نص"])
    names = [n for n, _ in split_articles(text)]
    assert names == ["المادة 1", "المادة 2", "المادة 3", "المادة 4"]


def test_clean_keeps_percentages():
    assert "(20%)" in clean("إذا غاب أكثر من (20 )% من الساعات")


def test_every_chunk_follows_the_contract():
    rows = [json.loads(x) for x in CHUNKS.open(encoding="utf-8")]
    assert len({r["chunk_id"] for r in rows}) == len(rows) > 900
    for r in rows:
        assert {"chunk_id", "text", "title", "category", "term", "source_url", "collected_at", "reviewed"} <= set(r)
        assert r["text"].strip() and r["term"]


def test_no_student_lists_or_old_calendar_in_the_index():
    text = CHUNKS.read_text(encoding="utf-8")
    assert "الاسم التخصص" not in text and "الاسمالتخصص" not in text
    assert "2021/2022" not in "".join(json.loads(x)["title"] for x in text.splitlines())


def test_right_term_wins(searcher):
    assert searcher.search("متى الامتحانات النهائية؟")[0].term.endswith("S1")
    assert searcher.search("متى الامتحانات النهائية بالفصل الثاني؟")[0].term.endswith("S2")
    top = searcher.search("متى السحب والاضافة؟", category="academic_calendar")[0]
    assert "14/02/2027" in top.text              # فترة الفصل الأول انتهت، فالقادمة أولاً
