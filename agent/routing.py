"""التوجيه: لم نجد الجواب، فمن المسؤول عنه؟ كود عادي بلا نموذج.

ليس كل ما لا نعرفه يخص رئيسة القسم. نحوّل إليها ما يقرره القسم فقط، وندل الطالب على الجهة الصحيحة في الباقي.
وكيل الفهم (مع Gemini) يقترح الجهة، والقواعد هنا تعمل بلا مفتاح.

    department   → رئيسة القسم (طلب جديد)
    registration → دائرة القبول والتسجيل
    it_college   → الكلية: أقسامها الأخرى وعمادتها
    university   → باقي الكليات والدوائر
    unknown      → لا نخمّن: الطالب يقرر إن كان يريد التحويل
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from retrieval.arabic import expand, normalize
from shared.contracts import Chunk

CONTACTS = json.loads(Path(__file__).with_name("contacts.json").read_text(encoding="utf-8"))
OWNERS = ("department", "registration", "it_college", "university", "unknown")
OWNER_NAMES = {"department": "القسم", "unknown": "غير واضحة", **{k: v["name"] for k, v in CONTACTS.items()}}

_HEAD = r"(?:عميد|عماده|رييس|رييسه|قسم|كليه|تخصص|سكرتير)"
_RULES = [
    ("it_college", rf"{_HEAD}.*(?:سيبر|سايبر|الحاسوب|نظم المعلومات|تكنولوجيا المعلومات)|عميد (?:الكليه|كليتنا)|عميدنا"),
    ("department", r"(?:رييس|رييسه|قسم|تخصص).*(?:علم البيانات|الذكاء|داتا)"),
    ("university", rf"{_HEAD}\w* ?(?:ال)?(?:شريعه|قانون|حقوق|اداب|علوم|تمريض|هندسه|اعمال|تربيه|تربويه|اثار|سياحه|طب|صيدله)|"
                   r"عميد|عماده|رييس الجامعه|سكن|مواصلات|باص|مكتبه|كافتيريا|عياده|منحه|منح |قرض|تامين صحي"),
    ("registration", r"بواب[هة]|كلمه (?:السر|المرور)|(?:اسجل|تسجيل|بسجل|نسجل) (?:ال)?(?:مواد|ماده|ساعات)|كشف (?:ال)?علامات|"
                     r"اثبات طالب|مصدقه|شهاده|هويه جامعيه|قبول|تجسير|انتقال|رسوم|ادفع|دفع"),
    ("department", r"قسم|ماده|مساق|شعبه|مشروع|مشاريع|تدريب|ورشه|خطه|تخصص|دكتور|مشرف|ارشاد|متطلب|امتحان|محاضر|نتائج|علامات|مطروح"),
]
_COORDINATORS = [(r"مشروع|مشاريع", "منسق مشاريع التخرج"), (r"تدريب|اتدرب", "لجنة التدريب الميداني")]

# أسئلة الوصول إلى مدرّس بالاسم: جوابها وسيلة تواصل، وليس طلباً عند رئيسة القسم
_REACH = re.compile(r"ساعات? (?:ال)?مكتبيه|بريك|فاضي|متفرغ|وين مكتب|مكتب (?:ال)?(?:د|دكتور)|(?:ا|ب|ن)شوف|(?:ا|ن)قابل|الاقي|"
                    r"احكي مع|اتواصل|رقم|موبايل|تلفون|متواجد|موجود|شو بت?درس|شو بت?عطي")
_PRIVATE = re.compile(r"مكتبيه|بريك|فاضي|متفرغ|مكتب|شوف|قابل|الاقي|رقم|موبايل|تلفون|متواجد|موجود")
_TITLE = re.compile(r"(?<!\w)(?:د|دكتور|دكتوره|الدكتور|الدكتوره|للدكتور|للدكتوره|استاذ|الاستاذ|الاستاذه)(?!\w)")


def owner_of(question: str) -> str:
    q = normalize(expand(question))
    return next((owner for owner, pattern in _RULES if re.search(pattern, q)), "unknown")


def coordinator(question: str, chunks: list[Chunk]) -> str:
    """المنسق المسمّى في القسم لهذا الموضوع، حتى يعرف الطالب من يسأل ريثما يصل الرد."""
    q = normalize(question)
    for pattern, title in _COORDINATORS:
        if re.search(pattern, q):
            for c in chunks:
                if c.category == "department_leadership" and c.title.startswith(title):
                    name = re.search(r"المنسق: (.+)", c.text)
                    return f"{title}: {name[1].strip()}." if name else ""
    return ""


class Directory:
    """دليل المدرّسين: من هو، وكيف نصل إليه، ومتى محاضراته المنشورة."""

    def __init__(self, chunks: list[Chunk]):
        self.people = [(self._name(c), c) for c in chunks if c.category == "faculty" and self._name(c)]
        self.sections = [c for c in chunks if c.category == "course_schedule"]
        self.calendar = [c for c in chunks if c.ends_on]
        self.heads = [c for c in chunks if c.category == "department_leadership" and "الرقم الفرعي" in c.text]

    @staticmethod
    def _name(c: Chunk) -> str:
        m = re.search(r"عضو هيئة تدريس: (.+)", c.text)
        return m[1].strip() if m else ""

    def asked_for(self, question: str) -> list[tuple[str, Chunk]]:
        """المدرّس المقصود إذا كان السؤال عن الوصول إليه. أكثر من نتيجة = اسم مشترك، ولا نخمّن صاحبه."""
        q = normalize(question)
        if not (_REACH.search(q) and _TITLE.search(q)):
            return []
        said = set(re.findall(r"\w{3,}", q))
        found = []
        for name, c in self.people:
            parts = normalize(name).split()
            hits = [i for i, p in enumerate(parts) if len(p) > 2 and (p in said or f"ال{p}" in said)]
            if hits and (0 in hits or len(parts) - 1 in hits):
                found.append(((len({parts[i] for i in hits}), 0 in hits), name, c))
        best = max((f[0] for f in found), default=None)
        top = {name: (name, c) for score, name, c in found if score == best}
        return sorted(top.values(), key=lambda x: "القسم: علم البيانات" not in x[1].text)

    def card(self, name: str, person: Chunk, question: str, today: dt.date) -> tuple[str, list[Chunk]]:
        used = [person]
        intro = ("الساعات المكتبية ورقم الهاتف الشخصي غير متوفرين في الوثائق. هذه وسائل التواصل المنشورة:"
                 if _PRIVATE.search(normalize(question)) else "المنشور على موقع الجامعة:")
        lines = [intro, f"المدرّس: {name} [1]"]
        email = re.search(r"[\w.+-]+@[\w.-]+\w", person.text)
        if email:
            lines.append(f"البريد الإلكتروني: {email[0]} [1]")
        head = next((c for c in self.heads if name in c.text), None)
        if head:
            used.append(head)
            lines.append(f"الرقم الفرعي: {re.search(r'الرقم الفرعي: *([0-9]+)', head.text)[1]} [{len(used)}]")
        text = "\n".join(lines)
        own = [c for c in self.sections if f"المدرّس: {name}" in c.text][:4]
        if own:
            rows = []
            for c in own:
                used.append(c)
                get = lambda k: (re.search(rf"{k}: (.+)", c.text) or [0, ""])[1]
                rows.append(f"- {c.title.split(' - ')[0].split(' ', 1)[1]}: {get('الأيام')}، {get('الوقت')}، القاعة {get('القاعة')} [{len(used)}]")
            term = re.search(r"الفصل: (.+)", own[0].text)
            ahead = own[0].term > min((c.term for c in self.calendar if c.ends_on >= today.isoformat()), default="")
            text += (f"\n\nالمحاضرات في {term[1] if term else 'الفصل القادم'}"
                     f"{' (جدول الفصل الحالي ليس في الوثائق)' if ahead else ''}:\n" + "\n".join(rows))
        return text, used
