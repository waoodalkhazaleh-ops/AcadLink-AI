"""هل السؤالان يسألان عن الشيء نفسه؟ يُستعمل للرد المحفوظ وللسؤال المكرر.

نفضّل ألا نربط سؤالين متشابهين على أن نعطي طالباً جواب سؤال آخر، فالشروط متشددة.
"""
from __future__ import annotations

import re

from retrieval.arabic import expand, normalize, tokens

THRESHOLD = 0.6
_KINDS = {"when": r"متي|امتي|ايمتي|وقتيش|موعد|تاريخ", "how": r"كيف|شلون|طريقه", "where": r"وين|اين|مكان",
          "count": r"كم|قديش|اديش|عدد", "who": r"مين|من هو|من هي"}
_FILLER = {"قسم", "طالب", "طلب", "ماد", "يوجد", "وجد", "فصل", "جامع", "شهر", "يوم", "حاب", "اعرف", "سؤال", "سوال"}


def _kind(text: str) -> str | None:
    n = normalize(text)
    return next((k for k, p in _KINDS.items() if re.search(rf"(?<!\w)(?:{p})(?!\w)", n)), None)


def _terms(text: str) -> set[str]:
    words = set(tokens(expand(text)))
    return (words - _FILLER) or words


def same_question(a: str, b: str) -> float:
    """من 0 إلى 1. صفر إذا اختلفت أداة السؤال أو الأرقام (شعبة 1 ليست شعبة 2)."""
    ta, tb = _terms(a), _terms(b)
    if not ta or not tb:
        return 0.0
    if {w for w in ta if w.isdigit()} != {w for w in tb if w.isdigit()}:
        return 0.0
    ka, kb = _kind(a), _kind(b)
    if ka and kb and ka != kb:
        return 0.0
    shared = len(ta & tb)
    if shared < min(2, len(ta), len(tb)):
        return 0.0
    return shared / len(ta | tb) * 0.5 + shared / min(len(ta), len(tb)) * 0.5


def best_match(question: str, items: list[dict]) -> dict | None:
    scored = [(same_question(question, it["question"]), it) for it in items]
    score, item = max(scored, key=lambda x: x[0], default=(0.0, None))
    return item if score >= THRESHOLD else None
