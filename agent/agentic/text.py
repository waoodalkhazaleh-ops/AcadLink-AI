"""Small Arabic text helpers used by the agent's policies.

These are deliberately lightweight: they are only used for matching
rules, measuring evidence coverage and grouping similar questions.
The full cleaning pipeline lives in the preprocessing stage.
"""

from __future__ import annotations

import re
import unicodedata

_TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_TATWEEL = "\u0640"
_NON_WORD = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")

# Common Arabic (MSA + Jordanian dialect) function words that carry no
# meaning for retrieval coverage.
STOPWORDS = {
    "في", "من", "على", "الى", "عن", "مع", "او", "ثم", "ما", "ماذا", "هل",
    "كيف", "كم", "متى", "اين", "وين", "شو", "ايش", "ليش", "لماذا", "هو",
    "هي", "هم", "انا", "انت", "انتي", "احنا", "نحن", "هذا", "هذه", "هاد",
    "هاي", "هدول", "ذلك", "تلك", "التي", "الذي", "الذين", "كان", "كانت",
    "يكون", "تكون", "بدي", "بدنا", "لازم", "يجب", "ممكن", "بقدر", "اقدر",
    "عند", "عندي", "عنا", "لل", "ال", "و", "ف", "ب", "ل", "ك", "يا", "اذا",
    "لو", "ان", "انه", "انو", "بس", "كل", "اي", "اشي", "شي", "شيء", "مش",
    "لا", "لم", "لن", "قد", "تم", "the", "a", "an", "of", "to", "is", "in",
}

_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")


def normalize(text: str) -> str:
    """Normalize Arabic text for matching (not for display)."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _TASHKEEL.sub("", text).replace(_TATWEEL, "")
    text = re.sub("[إأآٱ]", "ا", text)
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.lower()
    text = _NON_WORD.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def _stem(token: str) -> str:
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            return token[len(prefix):]
    if token.startswith(("و", "ب", "ف")) and len(token) >= 5:
        return token[1:]
    return token


def content_terms(text: str) -> list[str]:
    """Meaningful, lightly stemmed terms of a text, in order."""
    terms = []
    for token in normalize(text).split():
        if token in STOPWORDS or len(token) < 2:
            continue
        stem = _stem(token)
        if stem not in STOPWORDS:
            terms.append(stem)
    return terms


def coverage(query: str, evidence: str) -> float:
    """Share of the query's content terms that appear in the evidence."""
    q_terms = set(content_terms(query))
    if not q_terms:
        return 0.0
    e_terms = set(content_terms(evidence))
    return len(q_terms & e_terms) / len(q_terms)


def jaccard(a: str, b: str) -> float:
    """Jaccard similarity between the content-term sets of two texts."""
    sa, sb = set(content_terms(a)), set(content_terms(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def contains_any(text: str, phrases) -> str | None:
    """Return the first phrase (normalized) found in the text, or None."""
    norm = f" {normalize(text)} "
    for phrase in phrases:
        p = normalize(phrase)
        if not p:
            continue
        # Single words must match a whole word; longer phrases may match
        # anywhere (they are specific enough).
        if (" " in p and p in norm) or f" {p} " in norm:
            return phrase
    return None
