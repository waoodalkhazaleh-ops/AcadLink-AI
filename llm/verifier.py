"""التحقق: كود عادي بلا ذكاء اصطناعي. يرفض أي جواب فيه مصدر وهمي أو رقم ليس في مصدره.

لكل جزء من الجواب: كل تاريخ ووقت ونسبة ورقم وإيميل فيه يجب أن يكون موجوداً في المقطع الذي يشير إليه الجزء نفسه.
"""
from __future__ import annotations

import datetime as dt
import re

from llm.answer_agent import MARKER
from retrieval.arabic import normalize
from shared.contracts import Answer, Chunk, Verdict

_DATE = re.compile(r"(?<!\d)(\d{1,4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,4})(?!\d)")
_TIME = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")
_NUMBER = re.compile(r"(?<![\d.])\d+(?:\.\d+)?")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LIST_NUMBER = re.compile(r"(?m)^\s*\d{1,2}\s*[.)\-]\s+")
_GROUPS = re.compile(r"((?:\[\d{1,2}\]\s*)+)")
_MONTHS = {m: i for i, names in enumerate(
    [("كانون الثاني", "يناير"), ("شباط", "فبراير"), ("اذار", "مارس"), ("نيسان", "ابريل"), ("ايار", "مايو"),
     ("حزيران", "يونيو"), ("تموز", "يوليو"), ("اب", "اغسطس"), ("ايلول", "سبتمبر"), ("تشرين الاول", "اكتوبر"),
     ("تشرين الثاني", "نوفمبر"), ("كانون الاول", "ديسمبر")], 1) for m in names}
_NAMED_DATE = re.compile(r"(\d{1,2})\s+(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")(?:\s+(\d{4}))?(?!\w)")
_WORDS = {"واحد": 1, "واحده": 1, "اسبوع": 1, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
          "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثماني": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10,
          "عشرين": 20, "عشرون": 20, "ثلاثين": 30, "ثلاثون": 30, "خمسين": 50, "خمسون": 50}


def facts(text: str) -> set[tuple]:
    """كل القيم القابلة للفحص، بصيغة موحّدة: 14/02/2027 و14 شباط 2027 و2027-02-14 قيمة واحدة."""
    t = normalize(text)
    found: set[tuple] = set()

    def date(m):
        a, b, c = (int(x) for x in m.groups())
        d, y = (c, a) if a > 31 else (a, c)
        if not (1 <= b <= 12 and 1 <= d <= 31):
            return m[0]
        found.add(("date", d, b))
        if y > 31:
            found.add(("year", y))
        return " "

    def named(m):
        found.add(("date", int(m[1]), _MONTHS[m[2]]))
        if m[3]:
            found.add(("year", int(m[3])))
        return " "

    def keep(kind):
        def add(m):
            found.add((kind, m[0]) if kind == "email" else (kind, int(m[1]) % 12, int(m[2])))
            return " "
        return add

    t = _EMAIL.sub(keep("email"), t)
    t = _TIME.sub(keep("time"), t)
    t = _DATE.sub(date, t)
    t = _NAMED_DATE.sub(named, t)
    for n in _NUMBER.findall(t):
        value = float(n)
        found.add(("year", int(value)) if 1990 <= value <= 2100 else ("number", value))
    return found


def _allowed(chunk: Chunk) -> set[tuple]:
    source = f"{chunk.title}\n{chunk.text}"
    out = facts(source)
    out |= {("number", float(_WORDS[w])) for w in normalize(source).split() if w in _WORDS}
    # 72 مقابل "72 %" أو وقت كُتب 2:30 ثم 2.30: القيمة نفسها
    out |= {("number", float(v[1])) for v in out if v[0] == "year"}
    return out


def verify(answer: Answer, chunks: list[Chunk], today: dt.date | None = None) -> Verdict:
    today = today or dt.date.today()
    free = {("date", today.day, today.month), ("year", today.year)}      # "اليوم 25/12" ليست معلومة من مصدر
    reasons: list[str] = []
    text = _LIST_NUMBER.sub("- ", answer.answer)
    numbers = [int(n) for n in MARKER.findall(text)]
    if not numbers:
        return Verdict(False, ["الجواب بلا رقم مصدر"])
    for n in sorted(set(numbers)):
        if not 1 <= n <= len(chunks):
            reasons.append(f"المصدر [{n}] غير موجود")
    if reasons:
        return Verdict(False, reasons)

    pieces = _GROUPS.split(text)                    # [نص, "[1][2]", نص, "[3]", ...]
    for body, marks in zip(pieces[::2], pieces[1::2] + [""]):
        claims = facts(body) - free
        if not claims:
            continue
        if not marks:
            reasons.append(f"أرقام بلا مصدر: {_show(claims)}")
            continue
        allowed = set().union(*(_allowed(chunks[int(n) - 1]) for n in MARKER.findall(marks)))
        missing = claims - allowed
        if missing:
            reasons.append(f"ليست في {marks.strip()}: {_show(missing)}")
    return Verdict(not reasons, reasons)


def _show(values: set[tuple]) -> str:
    def one(v):
        if v[0] == "date":
            return f"{v[1]}/{v[2]}"
        if v[0] == "time":
            return f"{v[1] or 12}:{v[2]:02d}"
        return str(v[1]).removesuffix(".0")
    return "، ".join(sorted(one(v) for v in values))
