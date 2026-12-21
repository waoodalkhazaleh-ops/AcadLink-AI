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
    "لا", "لم", "لن", "قد", "تم", "امتى", "ايمتى", "قديش", "اديش", "مين", "the", "a", "an", "of", "to", "is", "in",
}

_PREFIXES = ("وال", "بال", "فال", "كال", "عال", "لل", "ال")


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


# Stored normalized (ى -> ي, ة -> ه ...) so they match normalized tokens.
STOPWORDS = {normalize(w) for w in STOPWORDS}


_SUFFIXES = ("ات", "ين", "ون", "ه")


def _stem(token: str) -> str:
    """Very light stemming, applied the same way to questions and documents.

    It does not need to be linguistically perfect, only consistent:
    "لمشروع" -> "مشروع", "ملفات" -> "ملف", "بنسلم"/"يسلم" -> "سلم".
    """
    if len(token) >= 5 and token[0] == "ب" and token[1] in "يتن":
        token = token[2:]            # dialect present tense: بيكون، بتنزل، بنسلم
    elif len(token) >= 4 and token[0] == "ي" and token[1] not in "اوي":
        token = token[1:]            # يسلم، يقدم
    else:
        for prefix in _PREFIXES:
            if token.startswith(prefix) and len(token) - len(prefix) >= 3:
                token = token[len(prefix):]
                break
        else:
            if token[0] in "وفبلك" and len(token) >= 4:
                token = token[1:]
            elif token[0] == "و" and token[1:] in STOPWORDS:
                return token[1:]
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            break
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


_QUESTION_TYPES = {
    "when": {"متي", "امتي", "ايمتي", "وقتيش", "موعد"},
    "how": {"كيف", "كيفيه", "شلون"},
    "where": {"وين", "اين", "مكان"},
    "how_many": {"كم", "قديش", "اديش", "كام", "عدد"},
    "who": {"مين"},
    "why": {"ليش", "لماذا", "ليه", "سبب"},
}


def question_type(text: str) -> str | None:
    """when / how / where / how_many / who / why, or None."""
    tokens = set(normalize(text).split())
    for qtype, words in _QUESTION_TYPES.items():
        if tokens & words:
            return qtype
    return None


def question_similarity(a: str, b: str) -> float:
    """How likely two questions ask the same thing (0..1).

    Jaccard punishes a paraphrase that adds a few words, so when the two
    questions share at least 3 meaningful terms we also use the overlap
    coefficient (shared / size of the shorter question), slightly
    discounted.
    """
    sa, sb = set(content_terms(a)), set(content_terms(b))
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    score = inter / len(sa | sb)
    small, large = sorted((len(sa), len(sb)))
    if inter >= 3:
        score = max(score, 0.9 * inter / small)
    elif inter == small >= 2 and large - small <= 1:
        # short question fully contained in one with a single extra word
        score = max(score, 0.8)
    # "متى بتنزل العلامات" and "كيف بتنحسب العلامات" share words but are
    # different questions: a different question word lowers the score.
    ta, tb = question_type(a), question_type(b)
    if ta and tb and ta != tb:
        score *= 0.6
    return round(score, 3)
