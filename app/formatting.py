"""تحويل نص الجواب إلى HTML آمن: قوائم، وأسطر "الاسم: القيمة"، وأرقام المصادر."""
from __future__ import annotations

import datetime as dt
import re

from markupsafe import Markup, escape

_MARK = re.compile(r"\s*\[(\d{1,2})\]")
_PAIR = re.compile(r"^([^:：\d]{2,42}):\s+(.+)$")
_BULLET = re.compile(r"^\s*[-•]\s+")
MONTHS = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول",
          "تشرين الثاني", "كانون الأول"]


def academic_years(title: str) -> str:
    """عناوين الموقع: 2027/2026 ← 2026/2027، والشرطة السفلية فاصلة، ومسافة قبل القوس."""
    t = re.sub(r"(20\d\d)/(20\d\d)", lambda m: "/".join(sorted(m.groups())), title)
    return re.sub(r"(?<=[\u0621-\u064A])\(", " (", re.sub(r"\s*_\s*", "، ", t)).strip()


def _inline(text: str, message_id: int) -> str:
    html = str(escape(text))
    html = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", lambda m: f'<a href="mailto:{m[0]}" dir="ltr">{m[0]}</a>', html)
    return _MARK.sub(lambda m: f'<a class="cite" href="#n{message_id}-{m[1]}" aria-label="المصدر {m[1]}">{m[1]}</a>', html)


def answer_html(text: str, message_id: int = 0) -> Markup:
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        kind, group = None, []

        def close():
            if group:
                tag = {"li": "ul", "row": "dl"}.get(kind)
                out.append(f"<{tag}>{''.join(group)}</{tag}>" if tag else "".join(group))
        lines = [x.strip() for x in block.split("\n") if x.strip()]
        pairs = sum(bool(_PAIR.match(x)) for x in lines) >= 2
        marks = set(_MARK.findall(block))
        if pairs and len(marks) == 1 and not _PAIR.match(lines[0].replace("التقويم الجامعي:", "")):
            # سجل كامل من مصدر واحد: رقم المصدر بجانب عنوانه وليس بعد آخر سطر
            lines = [_MARK.sub("", x) for x in lines]
            lines[0] = f"{lines[0].removeprefix('التقويم الجامعي: ')} [{marks.pop()}]"
        for i, line in enumerate(lines):
            m = _PAIR.match(line) if pairs else None
            if _BULLET.match(line):
                new, html = "li", f"<li>{_inline(_BULLET.sub('', line), message_id)}</li>"
            elif m and i > 0:
                new, html = "row", f"<div><dt>{escape(m[1])}</dt><dd>{_inline(m[2], message_id)}</dd></div>"
            else:
                lead = ' class="lead"' if pairs and i == 0 else ""
                new, html = "p", f"<p{lead}>{_inline(academic_years(line) if lead else line, message_id)}</p>"
            if new != kind:
                close()
                kind, group = new, []
            group.append(html)
        close()
    return Markup("".join(out))


def ar_day(iso: str | None) -> str:
    """2027-02-14 → 14 شباط 2027."""
    if not iso:
        return ""
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def ar_stamp(utc: str | None) -> str:
    """وقت قاعدة البيانات (UTC) بتوقيت عمّان."""
    if not utc:
        return ""
    d = dt.datetime.fromisoformat(utc) + dt.timedelta(hours=3)
    return f"{d.day} {MONTHS[d.month - 1]}، {d:%H:%M}"


def student_number(username: str | None) -> str:
    """الرقم الجامعي من اسم المستخدم: 2300908118@st.aabu.edu.jo ← 2300908118، أو الرقم نفسه إذا الحساب بالرقم.
    حساب مش برقم (زي student1) ما إله رقم."""
    local = (username or "").split("@", 1)[0].strip()
    return local if local.isdigit() else ""


def short_name(name: str | None) -> str:
    """الاسم الأول والأخير بس: "مريم حسن محمود غزاوي" ← "مريم غزاوي"."""
    words = (name or "").split()
    return " ".join(words[:1] + words[-1:]) if len(words) > 2 else " ".join(words)


def initials(name: str | None) -> str:
    """حرفين لصورة الحساب إذا ما في صورة."""
    words = (name or "").split()
    return "".join(w[0] for w in (words[:1] + words[-1:] if len(words) > 1 else words))[:2] or "؟"


AVATAR_TYPES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}
MAX_AVATAR = 1024 * 1024


def avatar_type(data: bytes) -> str | None:
    """نوع الصورة من أول بايتات الملف نفسه (مش من اسمه): PNG أو JPEG أو WebP."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((mime for magic, mime in AVATAR_TYPES.items() if data.startswith(magic)), None)
