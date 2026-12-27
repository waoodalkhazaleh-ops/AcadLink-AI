"""سؤال عن المساعد نفسه ما بيتحوّل لرئيسة القسم، والأرقام المفصولة بمسافة بالموقع بتنصلح."""
from agent.understanding import ABOUT_REPLY, DEVELOPERS_REPLY, GREETING_REPLY, UnderstandingAgent
from retrieval.chunker import clean


def test_who_are_you_gets_direct_reply():
    for q in ("مين حضرتك", "مين حضرتتك", "من انت؟", "مين انت وشو بتعمل", "عرفني عن حالك", "شو بتقدر تعمل"):
        u = UnderstandingAgent._small_talk(q)
        assert u is not None and u.reply == ABOUT_REPLY, q


def test_academic_who_questions_are_not_about_the_bot():
    for q in ("مين رئيسة القسم", "من هو مدرس مادة الشبكات", "شو هاد المساق", "مين بيدرس انتاج الوسائط"):
        assert UnderstandingAgent._small_talk(q) is None


def test_digits_split_by_space_inside_parentheses():
    assert "(18)" in clean("الحد الأعلى للساعات ( 1 8 ) ساعة")
    assert "(21)" in clean("يتعدى إلى (21) ساعة")


def test_who_developed_you_names_the_team():
    for q in ("مين طورك؟", "مين عملك", "مين برمجك", "مين المطورين", "فريق التطوير"):
        u = UnderstandingAgent._small_talk(q)
        assert u is not None and u.reply == DEVELOPERS_REPLY, q
    assert all(n in DEVELOPERS_REPLY for n in ("وعود الخزاعله", "شهد غفار", "مريم غزاوي", "هالة أبو شندي"))


def test_greeting_introduces_the_assistant():
    u = UnderstandingAgent._small_talk("السلام عليكم")
    assert u.reply == GREETING_REPLY and "AcadLink" in GREETING_REPLY


class _FakeModel:
    def __init__(self, out):
        self.out = out

    def json(self, system, prompt, schema):
        return self.out


def _gemini_says(intent, about):
    return {"intent": intent, "about": about, "search_query": "", "broader_query": "", "category": "none",
            "owner": "unknown", "parts": []}


def test_other_phrasings_use_gemini_about_field():
    agent = UnderstandingAgent(_FakeModel(_gemini_says("greeting", "developers")))
    assert agent.run("مين ورا هالمشروع؟").reply == DEVELOPERS_REPLY
    agent = UnderstandingAgent(_FakeModel(_gemini_says("greeting", "assistant")))
    assert agent.run("انت روبوت؟").reply == ABOUT_REPLY
    agent = UnderstandingAgent(_FakeModel(_gemini_says("greeting", "none")))
    assert agent.run("يا هلا والله").reply == GREETING_REPLY
