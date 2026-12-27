"""وكيل الفهم: ما نوع السؤال؟ وكيف نصوغه للبحث؟

التحية تُعرف بالقواعد مباشرة (توفيراً لطلبات Gemini). الباقي لـ Gemini، وإذا تعطل نبحث بالسؤال الأصلي.
"""
from __future__ import annotations

import logging
import re

from agent.routing import OWNERS, owner_of
from llm.gemini import ModelError
from llm.prompts import UNDERSTAND_SCHEMA, UNDERSTAND_SYSTEM
from retrieval.arabic import expand, normalize, tokens
from shared.contracts import Understanding

log = logging.getLogger(__name__)

GREETING_REPLY = ("أهلاً وسهلاً! أنا AcadLink، المساعد الأكاديمي لقسم علم البيانات والذكاء الاصطناعي في جامعة آل البيت. "
                  "اسألني عن المواعيد أو الشعب أو الخطة أو التعليمات، وبعطيك الجواب مع مصدره.")
THANKS_REPLY = "على الرحب والسعة."
ABOUT_REPLY = ("أنا AcadLink، المساعد الأكاديمي لقسم علم البيانات والذكاء الاصطناعي في جامعة آل البيت. "
               "بجاوب من وثائق الجامعة الرسمية عن التقويم، والشعب، والخطة، والتعليمات، والرسوم، والتدريب، ومشروع التخرج، "
               "ومع كل جواب مصدره. واللي مش موجود بالوثائق وبخص القسم، بوصّله لرئيسة القسم.")
# نفس أسماء فريق التطوير وأدوارهم بصفحة الدخول (app/templates/login.html)
DEVELOPERS_REPLY = ("طوّرني فريق من طالبات قسم علم البيانات والذكاء الاصطناعي في جامعة آل البيت:\n"
                    "- وعود الخزاعلة: جمع البيانات، ومعالجة العربية، والبحث\n"
                    "- شهد غفار: واجهة المستخدم، وقاعدة البيانات\n"
                    "- مريم غزاوي: فهم السؤال، وتنسيق الخطوات، والتحويل\n"
                    "- هالة أبو شندي: صياغة الجواب، والتحقق منه، والتقييم")
# سؤال عن مين طوّر المساعد، بعد normalize
_DEVELOPERS = re.compile(r"مين (?:اللي )?(?:طور|عمل|برمج|صمم|سوا|بنا|صنع|اخترع)(?:ك|كي|وك|كم)(?!\w)|"
                         r"(?:مين|من) (?:هم |هو )?(?:المطور|المطورين|مطورين|مطوري|فريق التطوير|صاحب)|فريق التطوير|من طورك")
# سؤال عن المساعد نفسه ("مين حضرتك؟")، بعد normalize
_ABOUT = re.compile(r"^(?:\w+ )?(?:مين|من|شو|ايش|مين هو) (?:حضرت+ك|انت|انتي|انتو)(?:\W|$)|عرف(?:نا|ني)? (?:عن )?(?:حالك|نفسك)"
                    r"|^شو (?:بتقدر|بتعرف) (?:تعمل|تساعد)|^(?:انت|انتي) (?:مين|شو)\W*$")
SCOPE_REPLY = ("هذا خارج ما أعرفه. أجيب فقط عن الدراسة في قسم علم البيانات والذكاء الاصطناعي: "
               "التقويم، والشعب، والخطة، والتعليمات، والتدريب، ومشروع التخرج.")

_GREET = {normalize(w) for w in """السلام عليكم ورحمة الله وبركاته وعليكم مرحبا مرحبتين اهلا اهلين هلا هاي هلو سلام
صباح مساء الخير النور كيفك كيف حالك الحال شلونك اخبارك شو يسعد صباحك مساك hi hello hey""".split()}
_THANKS = {normalize(w) for w in "شكرا شكراً يسلمو يسلموا مشكور مشكورة تسلم تسلمي يعطيك العافية الف جزيلا كثير thanks".split()}

# طلب قرار: فعل موجّه لصاحب صلاحية، أو كلمة استثناء. السؤال عن إجراء ("كيف أعترض") ليس طلباً.
_PERSONAL = [re.compile(p) for p in (
    r"استثنا|تستثن|موافقه ا?تدرب|اعطوني|اعطيني موافق|وافقو|توافقو|توافقي|وافقي|بتقبلو|تقبلو[^ا]|اقابل|موعد مع|وضعي|حالتي|مشكلتي",
    r"تسمحيلي|تسمحولي|اسمحيلي|اسمحولي|بتسمحيلي|بتسمحولي|ممكن اسجل \d+ ساع",
    r"تفتحو|افتحو|فتح شعبه|زيدو|توسعو|رفع سقف|تعارض(?:ت)? معي",
    r"علامتي .*(?:غلط|خطا|ظلم)|(?:غلط|خطا) .*علامتي|راجعو|يراجعها|ساعدوني|دخلوني|سجلوني|ضيفوني")]
_HOW = re.compile(r"^(?:كيف|شو الاجراء|شو الخطوات|ما هي اجراءات|شو شروط|ما شروط)")
_OUTSIDE = re.compile(
    r"(?<!\w)(?:و|ب|ل|ع)?(?:ال|ل)?(?:سينما|طقس|كاس العالم|مباراه|كره القدم|انتخابات(?! مجلس)|وصفه|طبخ|مقلوبه|نكته|اغنيه|فيلم|مسلسل|سعر الذهب|دولار|"
    r"برجي|حل(?:ي)?لي|اكتبلي|اكتب لي|اعمل(?:ي|لي)? (?:كود|برنامج|تقرير)|ترجملي|زواج)(?!\w)")
_FOLLOW_UP = re.compile(r"^(?:و(?!ين|قتيش)\w|طيب|طب|يعني)|(?<!\w)(?:هاي|هاد|فيها|فيه|الها|تبعها|تبعه|نفسها|نفسه)(?!\w)|\w{3,}ها(?!\w)")

_CATEGORY_RULES = [
    ("fees_financial", r"رسوم|سعر الساعه|كم .*الساعه|بتكلف|موازي|ادفع|دينار"),
    ("faculty", r"ايميل|بريد"),
    ("course_schedule", r"شعبه|شعب |قاعه|محاضر|مين (?:بدرس|بيدرس|بعطي)|وقتيش|مطروح"),
    ("study_plan", r"متطلب|ركويست|خطه|كم ساعه .*(?:التخصص|القسم)|اختياري"),
    ("academic_calendar", r"^(?:متي|ايمتي|امتي)|موعد|اخر يوم|اخر موعد|بتبلش|ببلش|عطله|تاريخ"),
    ("field_training", r"تدريب|اتدرب"),
    ("graduation_project", r"مشروع|مشاريع"),
    ("regulations", r"غياب|انحرم|انذار|معدل|علام[هة]|اعترض|انسحب|تاجيل|اجل الفصل|عقوبه|لائحه الشرف"),
]


class UnderstandingAgent:
    def __init__(self, model=None):
        self.model = model

    def run(self, question: str, history: list[str] = ()) -> Understanding:
        """history: آخر رسالتين للطالب، لفهم أسئلة المتابعة مثل "وين قاعتها؟"."""
        direct = self._small_talk(question)
        if direct:
            return direct
        rules = self._by_rules(question, list(history))
        if self.model is None:
            return rules
        context = "\n".join(f"- {h}" for h in history) or "- لا يوجد"
        try:
            out = self.model.json(UNDERSTAND_SYSTEM, f"رسائل الطالب السابقة:\n{context}\n\n<سؤال>{question}</سؤال>",
                                  UNDERSTAND_SCHEMA)
        except ModelError as e:
            log.warning("وكيل الفهم رجع للقواعد: %s", e)
            return rules
        intent = out.get("intent", "academic")
        category = out.get("category")
        return Understanding(
            intent=intent, search_query=out.get("search_query") or question,
            broader_query=out.get("broader_query") or rules.broader_query,
            category=None if category in (None, "none") else category,
            owner=out["owner"] if out.get("owner") in OWNERS else rules.owner,
            parts=clean_parts(out.get("parts")),
            reply=self._model_reply(intent, out.get("about"), question))

    @staticmethod
    def _model_reply(intent: str, about: str | None, question: str) -> str:
        """الرد المباشر لما Gemini يصنّف السؤال تحية: تعريف، أو فريق التطوير، أو ترحيب."""
        if intent == "out_of_scope":
            return SCOPE_REPLY
        if intent != "greeting":
            return ""
        if about == "developers":
            return DEVELOPERS_REPLY
        if about == "assistant":
            return ABOUT_REPLY
        thanks = bool(set(re.findall(r"\w+", normalize(question))) & _THANKS)
        return THANKS_REPLY if thanks else GREETING_REPLY

    # ------------------------------------------------------------ القواعد
    @staticmethod
    def _small_talk(question: str) -> Understanding | None:
        if _DEVELOPERS.search(normalize(question).strip()):
            return Understanding("greeting", "", reply=DEVELOPERS_REPLY)
        if _ABOUT.search(normalize(question).strip()):
            return Understanding("greeting", "", reply=ABOUT_REPLY)
        words = re.findall(r"\w+", normalize(question))
        if not words:
            return Understanding("greeting", "", reply=GREETING_REPLY)
        if len(words) <= 8 and set(words) <= _GREET | _THANKS | {"يا", "جميعا", "عليكم", "لك", "لكم", "كتير"}:
            thanks = bool(set(words) & _THANKS)
            return Understanding("greeting", "", reply=THANKS_REPLY if thanks else GREETING_REPLY)
        return None

    @staticmethod
    def _by_rules(question: str, history: list[str]) -> Understanding:
        norm = normalize(question).strip()
        if not _HOW.search(norm) and any(p.search(norm) for p in _PERSONAL):
            return Understanding("personal", question)
        if _OUTSIDE.search(norm):
            return Understanding("out_of_scope", question, reply=SCOPE_REPLY)
        query = question
        history = [h for h in history if not UnderstandingAgent._small_talk(h)]
        if history and len(tokens(question)) <= 4 and _FOLLOW_UP.search(norm):
            query = f"{history[-1]} {question}"
        category = next((c for c, p in _CATEGORY_RULES if re.search(p, normalize(query))), None)
        return Understanding("academic", query, broader_query=broaden(query), category=category,
                             owner=owner_of(question), parts=split_departments(query))


_TWO = re.compile(r"^(.*?(?:قسم|تخصص)\s+)(.+?)\s+و\s*(?:قسم\s+|تخصص\s+)?(.+?)[\s؟?]*$")
_DEPARTMENTS = [("علم البيانات والذكاء الاصطناعي", r"داتا|بيانات|ذكاء"), ("الأمن السيبراني", r"سايبر|سيبر"),
                ("علم الحاسوب", r"حاسوب|كمبيوتر"), ("نظم المعلومات", r"نظم")]


def clean_parts(parts) -> list[str]:
    parts = [p.strip() for p in parts or [] if isinstance(p, str) and p.strip()][:3]
    return parts if len(parts) > 1 else []


def split_departments(question: str) -> list[str]:
    """بلا نموذج نقسم حالة واحدة واضحة: السؤال نفسه عن قسمين، مثل "مين رئيس قسم الداتا والسايبر"."""
    m = _TWO.match(question)
    if not m:
        return []
    named = [name for name, pattern in _DEPARTMENTS if re.search(pattern, normalize(m[2] + " " + m[3]))]
    return [f"{m[1]}{name}؟" for name in named] if len(named) > 1 else []


def broaden(question: str) -> str:
    """صياغة أوسع بلا نموذج: المصطلحات الرسمية من القاموس، ثم كلمات السؤال الأطول (الأدل على الموضوع)."""
    words = sorted(re.findall(r"\w{4,}", question), key=len, reverse=True)[:3]
    official = expand(question)[len(question):].strip()
    return f"{official} {' '.join(words)}".strip() or question
