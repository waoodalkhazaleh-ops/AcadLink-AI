"""تجهيز النص العربي للبحث: تطبيع، ثم كلمات، ثم تجذيع خفيف.

نفس الدوال تُطبَّق على الوثيقة وعلى السؤال، وإلا فلن تتطابق الكلمات.
النص الأصلي يبقى كما هو للعرض؛ هذه النسخة للبحث فقط.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

_TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي",
                          **{c: str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")},
                          **{c: str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")}})
_TOKEN = re.compile(r"[\u0621-\u064A]+|[a-z]+|\d+")


def normalize(text: str) -> str:
    """توحيد الكتابة: أ إ آ ← ا، ة ← ه، ى ← ي، حذف التشكيل، وأرقام موحّدة."""
    text = _TASHKEEL.sub("", unicodedata.normalize("NFKC", text or ""))
    return text.translate(_LETTERS).lower()


# كلمات لا تفيد البحث، فصحى ولهجة. تُكتب بأي شكل وتُطبَّع هنا.
STOPWORDS = frozenset(normalize("""
في من الى على عن مع او ثم حتى اذا ان انه انها كان كانت يكون تكون هو هي هم هن انا نحن انت انتم
هذا هذه ذلك تلك هؤلاء الذي التي الذين ما ماذا لماذا كيف متى اين هل لا لم لن قد كل بعض اي ايضا لكن بل اما
عند لدى بين خلال حول ضمن الا اذ منذ لقد سوف وما وقد فان وان بان لان يا عليه عليها فيه فيها منه منها به بها
له لها لهم هناك هنا يتم تم عنده عندي عندنا علي الي
مين شو ايش وين فين كم ليش ليه بدي بدنا بدك بده عشان علشان مشان هيك هاد هاي هاض هدول هسا هسه هلا هلق اله الها
بتطلع بيطلع بوخذ باخذ بصير بيصير ببلش بتبلش بيبلش بلش بتبدا بيبدا بدها بتكون بيكون برجعلي بترجعلي بعمل اعمل نعمل اسوي
الي تبع تبعها تبعه تبعهم اللي يلي هون هناك عنا عندك عندكم انحط بنحط اجيب جيب بجيب نزل بنزل ضايل لسا لسه كمان برضو برضه حدا حد واحد
بالزبط بالضبط تقريبا اصلا طيب طب خلص اعرف بعرف بدري هاظ هالشهر هالفصل هالسنه
رح راح يعني ممكن بقدر بنقدر اقدر لو سمحت رجاء مرحبا السلام عليكم شكرا قديش اديش ايمتى امتى وقتيش لازم اشي شي مش بس
the an of to in on for and or is are be by with at from as this that it what when how who
""").split())

_PREFIXES = ("وال", "بال", "كال", "فال", "عال", "لل", "ال")


def light_stem(token: str) -> str:
    """حذف الزوائد الشائعة فقط، على طريقة Light10. التجذيع القوي يخلط معاني مختلفة (تدريب، مدرب، درب)."""
    if not "\u0621" <= token[0] <= "\u064A":
        return token
    if len(token) >= 5 and token[0] == "ب" and token[1] in "يتن":
        token = token[1:]                      # باء مضارع اللهجة: بيدرس، بتبدأ، بنسجل
    for p in _PREFIXES:
        if token.startswith(p) and len(token) - len(p) >= 2:
            token = token[len(p):]
            break
    else:
        if token[0] == "ل" and len(token) >= 5:
            token = token[1:]
        elif token[0] == "و" and len(token) >= 6:
            token = token[1:]
    for group in (("ها", "هم"), ("ات", "ين", "ون", "يه", "ه", "ي")):       # ضمير متصل، ثم جمع أو تأنيث أو نسبة
        for s in group:
            if token.endswith(s) and len(token) - len(s) >= 3:
                token = token[: -len(s)]
                if s in ("ها", "هم") and token.endswith("ت") and not token.endswith("ات") and len(token) >= 4:
                    token = token[:-1]          # تاء مربوطة انفتحت: قاعتها ← قاعة
                break
    return token


def tokens(text: str) -> list[str]:
    """نص ← كلمات جاهزة للبحث."""
    out = []
    for t in _TOKEN.findall(normalize(text)):
        if t in STOPWORDS or (t[0] == "و" and t[1:] in STOPWORDS) or (len(t) == 1 and not t.isascii()):
            continue
        out.append(light_stem(t))
    return out


@lru_cache(maxsize=1)
def _glossary() -> list[tuple[re.Pattern, str]]:
    raw = json.loads((Path(__file__).parent / "glossary.json").read_text(encoding="utf-8"))
    pairs = [(normalize(k), v) for k, v in raw.items()]
    return [(re.compile(rf"(?<!\w)(?:و|ف)?(?:ب|ل|ع)?(?:ال|ل)?{re.escape(k)}(?:ها|هم|ه|ي|ك|نا)?(?!\w)"), v) for k, v in sorted(pairs, key=lambda p: -len(p[0]))]


def concepts(question: str) -> list[list[set[str]]]:
    """السؤال كقائمة مفاهيم. كل مفهوم بدائل: كلام الطالب، أو المصطلح الرسمي المقابل له.

    "كم رسوم الموازي" ← [[{رسوم}], [{موازي}, {برنامج، موازي}]]
    """
    left, out = normalize(question), []
    for pattern, official in _glossary():
        m = pattern.search(left)
        if m:
            out.append([set(tokens(m[0])), set(tokens(official))])
            left = left[:m.start()] + " " + left[m.end():]
    return [[a for a in alternatives if a] for alternatives in out if any(alternatives)] + [
        [{w}] for w in dict.fromkeys(tokens(left))]


def expand(question: str) -> str:
    """يضيف للسؤال المصطلح الرسمي المقابل لكلام الطلبة: "الميد" ← "امتحان منتصف الفصل"."""
    norm = normalize(question)
    extra = [official for pattern, official in _glossary() if pattern.search(norm)]
    return " ".join([question, *extra])
