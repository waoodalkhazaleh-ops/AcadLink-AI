import pytest

from agent.orchestrator import APOLOGY, Orchestrator
from agent.similarity import same_question
from llm.gemini import redact
from tests.conftest import DOWN, INSUFFICIENT, TODAY, FakeModel, understood


def make(store, searcher, *replies):
    model = FakeModel(*replies) if replies else None
    return Orchestrator(store, searcher, model, TODAY), model


# ---------------------------------------------------------------- المسارات (مرجع الفريق، صفحة 11)
def test_greeting_gets_a_direct_reply_without_model_or_request(store, searcher):
    o, model = make(store, searcher, "لا يجب أن يُستدعى")
    r = o.ask(store.mariam, "السلام عليكم")
    assert r.action == "reply" and not model.sent and not store.queue()


def test_answer_with_official_source(store, searcher):
    o, _ = make(store, searcher, understood("موعد الانسحاب والإضافة الفصل الثاني", category="academic_calendar"),
                {"status": "answered", "answer": "السحب والإضافة من 14/02/2027 إلى 18/02/2027 [1]."})
    r = o.ask(store.mariam, "ايمتى السحب والاضافة؟")
    assert r.action == "answer" and r.sources[0]["url"].startswith("https://aabu.edu.jo")
    assert [s["name"] for s in r.steps] == ["وكيل الفهم", "الردود المحفوظة", "البحث", "وكيل الجواب", "التحقق"]


def test_personal_request_escalates_before_any_search(store, searcher):
    o, _ = make(store, searcher, understood("", intent="personal"))
    r = o.ask(store.mariam, "بدي استثناء من المتطلب")
    assert r.action == "escalate" and store.queue()[0]["reason"] == "personal"
    assert "البحث" not in [s["name"] for s in r.steps]


def test_search_repeats_exactly_once_then_escalates(store, searcher):
    o, _ = make(store, searcher, understood("ورشة بايثون"), INSUFFICIENT, INSUFFICIENT)
    r = o.ask(store.mariam, "في ورشة بايثون للقسم؟")
    names = [s["name"] for s in r.steps]
    assert r.action == "escalate" and names.count("البحث") == 1 and names.count("إعادة البحث بصياغة أوسع") == 1


def test_rejected_answer_escalates_and_is_never_shown(store, searcher):
    o, _ = make(store, searcher, understood("موعد الامتحانات النهائية"),
                {"status": "answered", "answer": "الامتحانات يوم 03/03/2030 [1]."})
    r = o.ask(store.mariam, "متى الفاينل؟")
    assert r.action == "escalate" and "2030" not in r.message
    assert store.queue()[0]["reason"] == "unverified"


def test_model_outage_apologises_and_creates_no_request(store, searcher):
    o, _ = make(store, searcher, DOWN, DOWN)
    r = o.ask(store.mariam, "متى الفاينل؟")
    assert r.action == "error" and r.message == APOLOGY and not store.queue()


def test_unexpected_bug_becomes_an_apology(store, searcher):
    o, _ = make(store, searcher, understood("x"), {"status": "answered", "answer": None})
    o.answering.run = lambda *a, **k: 1 / 0
    assert o.ask(store.mariam, "متى الفاينل؟").action == "error"


def test_sources_are_renumbered_and_unused_ones_dropped(store, searcher):
    o, _ = make(store, searcher, understood("متى الامتحانات النهائية"), {"status": "answered", "answer": "جواب [3] ثم [1]."})
    r = o.ask(store.mariam, "سؤال")
    assert r.message == "جواب [1] ثم [2]." and [s["n"] for s in r.sources] == [1, 2]


# ---------------------------------------------------------------- الردود المحفوظة والمكرر
def test_public_reply_serves_similar_question_private_does_not(store, searcher):
    o, _ = make(store, searcher)
    store.reply(o.ask(store.mariam, "في ورشة بايثون للقسم هالشهر؟").request_id, "نعم، الثلاثاء.", public=True,
                expires_on="2027-02-01")
    again = o.ask(store.hala, "هل يوجد ورشة بايثون للقسم؟")
    assert again.action == "answer" and "الثلاثاء" in again.message and again.sources[0]["title"] == "رد رئيسة القسم"

    store.reply(o.ask(store.mariam, "متى بتنزل نتائج مشاريع التخرج؟").request_id, "خاص بك", public=False)
    other = o.ask(store.hala, "متى بتنزل نتائج مشاريع التخرج؟")
    assert other.action == "escalate" and "خاص بك" not in other.message


def test_expired_public_reply_is_ignored(store, searcher):
    o, _ = make(store, searcher)
    store.reply(o.ask(store.mariam, "في ورشة بايثون للقسم؟").request_id, "كانت أمس", public=True, expires_on="2026-12-24")
    assert o.ask(store.hala, "في ورشة بايثون للقسم؟").action == "escalate"


def test_duplicate_question_links_to_the_open_request(store, searcher):
    o, _ = make(store, searcher)
    first = o.ask(store.mariam, "في ورشة بايثون للقسم هالشهر؟").request_id
    second = o.ask(store.hala, "هل في ورشة بايثون بالقسم؟").request_id
    assert store.request(second)["linked_to"] == first
    queue = store.queue()
    assert len(queue) == 1 and queue[0]["askers"] == 2
    assert store.reply(first, "نعم", public=True, expires_on="2027-06-01") == 2
    assert store.student_requests(store.hala)[0]["reply"] == "نعم"


def test_same_student_asking_again_does_not_open_a_second_request(store, searcher):
    o, _ = make(store, searcher)
    a = o.ask(store.mariam, "في ورشة بايثون للقسم؟").request_id
    assert o.ask(store.mariam, "في ورشة بايثون للقسم؟").request_id == a


def test_personal_cases_of_two_students_are_never_linked(store, searcher):
    o, _ = make(store, searcher)
    o.ask(store.mariam, "بدي استثناء اسجل 21 ساعة")
    o.ask(store.hala, "بدي استثناء اسجل 21 ساعة")
    assert len(store.queue()) == 2


@pytest.mark.parametrize("a, b, same", [
    ("متى موعد ورشة بايثون؟", "ايمتى ورشة بايثون", True),
    ("متى ورشة بايثون؟", "وين ورشة بايثون؟", False),
    ("مين بدرس شعبة 1 تعلم الآلة", "مين بدرس شعبة 2 تعلم الآلة", False),
    ("متى نتائج المشروع", "متى نتائج التدريب", False)])
def test_similarity_is_strict(a, b, same):
    assert (same_question(a, b) >= 0.6) is same


# ---------------------------------------------------------------- الخصوصية
def test_name_and_number_never_reach_the_model(store, searcher):
    o, model = make(store, searcher, understood("المعدل"), INSUFFICIENT, INSUFFICIENT)
    o.ask(store.mariam, "انا مريم التجريبية ورقمي 2100908001 وايميلي m@x.com كم معدلي؟ مادة 908303")
    sent = "\n".join(model.sent)
    assert "2100908001" not in sent and "مريم" not in sent and "m@x.com" not in sent and "908303" in sent


def test_redact_reads_arabic_digits():
    assert "٢١٠٠٩٠٨٠٠١" not in redact("رقمي ٢١٠٠٩٠٨٠٠١") and "[رقم]" in redact("رقمي ٢١٠٠٩٠٨٠٠١")


def test_follow_up_uses_the_previous_question(store, searcher):
    o, _ = make(store, searcher)
    o.ask(store.mariam, "مين بيدرس التعلم العميق؟")
    r = o.ask(store.mariam, "وين قاعتها؟")
    assert r.action == "answer" and "109تم" in r.message


# ---------------------------------------------------------------- التوجيه: من المسؤول عن الجواب؟ (أسئلة من تجربة مريم)
@pytest.mark.parametrize("question, contact", [
    ("كيف اسجل مواد من البوابه", "registration@aabu.edu.jo"), ("مين عميد الشريعه", "info@aabu.edu.jo"),
    ("مين رئيس قسم السايبر", "itcollege@aabu.edu.jo"), ("في مواصلات من عمان؟", "info@aabu.edu.jo")])
def test_what_the_department_does_not_own_never_reaches_the_chair(store, searcher, question, contact):
    o, _ = make(store, searcher)
    r = o.ask(store.mariam, question)
    assert r.action == "reply" and contact in r.message and r.sources[0]["url"] and not store.queue()


def test_department_matter_reaches_the_chair_with_the_coordinator_name(store, searcher):
    o, _ = make(store, searcher)
    r = o.ask(store.mariam, "متى تسليم مشاريع التخرج لهذا الفصل ؟")
    assert r.action == "escalate" and "علاء العموش" in r.message and len(store.queue()) == 1


def test_reaching_an_instructor_gives_contact_not_a_request(store, searcher):
    o, _ = make(store, searcher)
    r = o.ask(store.mariam, "طيب متى البريك عند د. سهيله بدي اشوفها ضروري")
    assert r.action == "answer" and "suhila@aabu.edu.jo" in r.message and not store.queue()
    shared = o.ask(store.mariam, "وين مكتب د محمد")
    assert shared.action == "reply" and "أكثر من مدرّس" in shared.message


def test_two_part_question_answers_what_it_knows_and_names_the_rest(store, searcher):
    o, _ = make(store, searcher)
    r = o.ask(store.mariam, "مين رئيس قسم الداتا سينس و السايبر سكيورتي")
    assert r.action == "answer" and "سهيله" in r.message and "لم أجد" in r.message and "itcollege@" in r.message
    assert [s["n"] for s in r.sources] == [1, 2] and not store.queue()


def test_unclear_question_leaves_the_decision_to_the_student(store, searcher):
    o, _ = make(store, searcher)
    assert o.ask(store.mariam, "وين بلاقي اشي حلو").action == "reply" and not store.queue()


def test_model_can_name_the_owner_and_split_the_question(store, searcher):
    u = {**understood("x"), "owner": "registration", "parts": []}
    o, _ = make(store, searcher, u, INSUFFICIENT, INSUFFICIENT)
    assert "registration@" in o.ask(store.mariam, "سؤال").message
    u = {**understood("x"), "owner": "department", "parts": ["أ", "ب"]}
    o, _ = make(store, searcher, u, INSUFFICIENT, INSUFFICIENT, INSUFFICIENT, INSUFFICIENT)
    assert o.ask(store.mariam, "سؤال ثان").action == "escalate"


# ---------------------------------------------------------------- إضافات مريم: التعلّم من رد الدكتورة والتوجيه
@pytest.mark.parametrize("again", ["هل في ورشة بايثون للقسم هالفصل؟", "في ورشة بايثون هالفصل؟",
                                   "بدي اعرف اذا القسم عامل ورشة بايثون", "ورشة بايثون بالقسم في ولا لا؟"])
def test_after_a_public_reply_the_same_question_is_answered_without_the_chair(store, searcher, again):
    o, _ = make(store, searcher)
    first = o.ask(store.mariam, "هل في ورشة بايثون للقسم هالفصل؟")
    assert first.action == "escalate"
    store.reply(first.request_id, "آه، الورشة يوم الأحد بمختبر 3.", public=True, expires_on="2027-02-28")
    queued = len(store.queue())
    out = o.ask(store.hala, again)
    assert out.action == "answer" and "مختبر 3" in out.message and out.request_id is None
    assert len(store.queue()) == queued == 0                    # ما انعمل طلب جديد للدكتورة


def test_approval_wording_is_a_decision_for_the_chair(store, searcher):
    o, _ = make(store, searcher)
    assert o.ask(store.mariam, "ممكن توافقي اسجل 21 ساعة هالفصل؟").action == "escalate"


def test_personal_request_for_another_office_is_redirected_not_escalated(store, searcher):
    o, _ = make(store, searcher)
    out = o.ask(store.mariam, "بدي استثناء من رسوم السكن")
    assert out.action == "reply" and out.request_id is None and not store.queue()
    assert o.ask(store.hala, "بدي استثناء لتسجيل مادة مغلقة").action == "escalate"   # هاد قرار القسم


def test_one_word_question_asks_what_exactly(store, searcher):
    o, _ = make(store, searcher)
    out = o.ask(store.mariam, "تدريب")
    assert out.action == "reply" and "بالزبط" in out.message and not store.queue()
