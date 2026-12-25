from llm.verifier import facts, verify
from shared.contracts import Answer, Chunk
from tests.conftest import TODAY


def chunk(text, cid="c1"):
    return Chunk(cid, text, "عنوان", "academic_calendar", "2026-2027-S2", "https://x", None, True)


CAL = chunk("الموعد: من الأحد 14/02/2027 إلى الخميس 18/02/2027\nالوقت: من 2:30 مساءً. الرسوم 75 دينار، ونسبة (20%)")


def ok(text, *chunks):
    return verify(Answer("answered", text), list(chunks or [CAL]), TODAY).accepted


def test_accepts_supported_facts_in_any_format():
    assert ok("السحب والإضافة من 14 شباط 2027 إلى 18/2/2027 [1].")
    assert ok("تبدأ المحاضرة 2:30 [1]، والساعة بـ 75 ديناراً [1].")
    assert ok("- نسبة الغياب 20% [1]\n- الرسوم ٧٥ ديناراً [1]")


def test_rejects_invented_numbers_dates_and_sources():
    assert not ok("السحب والإضافة يوم 15/02/2027 [1].")
    assert not ok("الرسوم 80 ديناراً [1].")
    assert not ok("السحب والإضافة في شباط [4].")
    assert not ok("السحب والإضافة قريباً.")
    assert not ok("راسلها على someone@aabu.edu.jo [1].")


def test_number_must_be_in_the_chunk_it_cites():
    other = chunk("القاعة 109", "c2")
    assert ok("القاعة 109 [2] والرسوم 75 [1].", CAL, other)
    assert not ok("القاعة 109 [1].", CAL, other)


def test_facts_after_the_last_marker_are_rejected():
    assert not ok("الموعد 14/02/2027 [1]. والرسوم 75 ديناراً.")


def test_today_is_not_a_claim():
    assert ok("اليوم 25/12/2026، والموعد القادم 14/02/2027 [1].")


def test_number_words_match_digits():
    assert ok("خلال 3 أيام [1].", chunk("خلال ثلاثة أيام من زوال العذر"))
    assert facts("٢٥/١٢/٢٠٢٦") == facts("2026-12-25")
