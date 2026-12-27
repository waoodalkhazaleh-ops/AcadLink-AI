"""تنظيف الوثائق وتقطيعها: من data/corpus إلى data/chunks/chunks.jsonl.

المقطع حسب نوع الوثيقة (مرجع الفريق، صفحة 9):
    التعليمات ← مادة قانونية واحدة      التقويم ← حدث واحد
    الشعب ← شعبة واحدة                 النص العادي ← نحو 200 إلى 300 كلمة

    python -m retrieval.chunker
"""
from __future__ import annotations

import collections
import csv
import json
import re
import statistics
import sys
from pathlib import Path

from shared.contracts import TERM_ALL, Chunk

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data" / "corpus" / "documents.jsonl"
CHUNKS = ROOT / "data" / "chunks" / "chunks.jsonl"
REVIEW = ROOT / "data" / "review" / "review.csv"

MAX_WORDS = 260          # النص العادي
ARTICLE_MAX = 330        # مادة قانونية أطول من هذا تُقسم عند بنودها
OVERLAP_LINES = 1

SHORT = {"academic_calendar": "calendar", "course_schedule": "section", "study_plan": "plan", "regulations": "rule",
         "fees_financial": "fees", "faculty": "faculty", "department_leadership": "lead", "field_training": "training",
         "graduation_project": "project", "registration_admission": "form", "forms_general": "form",
         "announcements": "news", "student_services": "service", "department_info": "dept"}

# ---------------------------------------------------------------- التنظيف
_FRONT_MATTER = re.compile(r"\A\s*---\s*\n.*?\n---\s*\n", re.S)
_META_LINE = re.compile(r"(?m)^\s*(?:[-*]\s*)?\**[a-z_]{3,30}\**:\s.*$")
_PAGE_FURNITURE = re.compile(r"(?m)^\s*(?:التعليمات والأسس|\d{1,3}|[\W_]+)\s*$")
_LETTERHEAD = re.compile(      # ترويسة نماذج دائرة القبول: لا معلومة فيها، وتتكرر في كل نموذج
    r"(?mi)^.*(?:the hashemite kingdom|المملكة الأردنية الهاشمية|al al-bayt university|admission and registration|"
    r"^\s*mafraq|المفرق\s*-\s*الأردن|form no|فاكس\s*\d|الرمز البريدي|website:|e-?mail:|صفحة النماذج:).*$")
_FOOTNOTE = re.compile(r"(?m)^\s*[\d'!]\s*-\s*\(?\s*تم التعديل.*(?:\n(?!المادة|[أ-ي][.\-)]).{0,80}$)?")
_MD_MARKS = re.compile(r"(?m)^\s{0,3}(?:#{1,6}|[*+])\s+")
_MD_TABLE_RULE = re.compile(r"(?m)^\s*\|?\s*:?-{3,}.*$")


def clean(text: str) -> str:
    """يحذف ما ليس محتوى: ترويسات متكررة، أرقام صفحات، بيانات وصفية، رموز Markdown، وروابط داخل النص."""
    t = _FRONT_MATTER.sub("", text or "")
    t = _META_LINE.sub("", t)
    t = _FOOTNOTE.sub("", t)
    t = _TEAM_NOTE.sub("", t)
    t = _LETTERHEAD.sub("", t)
    t = _MD_TABLE_RULE.sub("", t)
    t = _MD_MARKS.sub("", t)
    t = re.sub(r"https?://\S+", "", t).replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"\s*\|\s*", " | ", t)
    t = _PAGE_FURNITURE.sub("", t)
    t = re.sub(r"(?m)^.*[._…]{8,}.*$", "", t)                       # خانات التعبئة الفارغة في النماذج
    t = re.sub(r"\(\s*(\d+(?:\.\d+)?)\s*%?\s*\)\s*%", r"(\1%)", t)      # (20 )% ← (20%)
    t = re.sub(r"\(\s*(\d)\s(\d)\s*\)", r"(\1\2)", t)                       # ( 1 8 ) ← (18): رقم مفصول بمسافة بالموقع
    t = re.sub(r"\(\s*(\d+(?:\.\d+)?)\s*%?\s*\)", lambda m: m[0].replace(" ", ""), t)
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip(" |\n")


# ---------------------------------------------------------------- التقطيع
_ARTICLE = re.compile(r"^\s*\(?\s*(?:ال)?ماد[ةه]\s*\(?\s*(\d{1,3})\s*[:\s]*\)?\s*\)?[\s:.]*", re.M)
_CLAUSE = re.compile(r"^\s*(أولاً|ثانياً|ثالثاً|رابعاً|خامسا|سادسا|سابعا|ثامنا|تاسعا|عاشراً|حادي عشر|ثاني عشر)"
                     r"[^\u0621-\u064A\n]{0,8}", re.M)


_SECTION = re.compile(r"^\s*(القسم\s+(?:الأول|الثاني|الثالث|الرابع|الخامس|السادس)\s*:\s*[^\n]{3,160}|رابع[ًا]{1,2}\s*:\s*الشروط والبنود[^\n]*)\n", re.M)
_TEAM_NOTE = re.compile(r"(?m)^(?:نقل حرفي للأقسام|لذلك لا يوجد له رابط).*$\n?")


def _pack(lines: list[str], limit: int) -> list[str]:
    """يجمع الأسطر حتى الحد، ويكرر آخر سطر في المقطع التالي حتى لا تنقطع الفكرة."""
    out, cur, count = [], [], 0
    for line in lines:
        words = line.split()
        while len(words) > limit:                      # سطر واحد طويل جداً (نص PDF بلا فواصل)
            out.append(" ".join(words[:limit]))
            words = words[limit - 30:]
            line = " ".join(words)
        if cur and count + len(words) > limit:
            out.append("\n".join(cur))
            cur = cur[-OVERLAP_LINES:] if len(cur[-1].split()) < 60 else []
            count = sum(len(x.split()) for x in cur)
        cur.append(line)
        count += len(words)
    if cur:
        out.append("\n".join(cur))
    return out


_QUESTION = re.compile(r"^\s*السؤال\s+[^\s:]+(?:\s+[^\s:]+)?\s*:\s*([^\n]*)", re.M)


def split_questions(text: str) -> list[tuple[str, str]]:
    """صفحة أسئلة شائعة ("السؤال الرابع: ... الجواب: ...") ← مقطع لكل سؤال مع جوابه.
    بدونها كانت الأجوبة تتقطع على "أولاً/ثانياً" اللي جوّا الجواب، فيضيع السؤال عن جوابه."""
    marks = list(_QUESTION.finditer(text))
    if len(marks) < 4:
        return []
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        question = " ".join(m[1].split()[:14]).rstrip(" ?؟") + "؟"
        out.append((question, text[m.start():end].strip()))
    return out


def split_articles(text: str) -> list[tuple[str, str]]:
    """[(اسم المادة، نصها)]. فارغة إذا لم تكن الوثيقة مقسمة لمواد."""
    questions = split_questions(text)
    if questions:
        return questions
    marks, last = [], 0
    for m in _ARTICLE.finditer(text):
        n = int(m[1])
        if last < n <= last + 3:                       # إشارة إلى مادة أخرى داخل النص لا تبدأ مادة جديدة
            marks.append((m, f"المادة {n}"))
            last = n
    sections = list(_SECTION.finditer(text))
    if len(marks) < 4 and len(sections) >= 3:
        ends = [m.start() for m in sections[1:]] + [len(text)]
        return [(m[1].strip(), text[m.end():end].strip()) for m, end in zip(sections, ends)]
    if len(marks) < 4:
        marks = [(m, f"البند {m[1]}") for m in _CLAUSE.finditer(text)]
        if len(marks) < 4:
            return []
    out = []
    for i, (m, name) in enumerate(marks):
        end = marks[i + 1][0].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end].strip()
        prev = text[:m.start()].rstrip().rsplit("\n", 1)[-1].strip()      # العنوان فوق المادة مباشرة
        heading = prev if 1 < len(prev.split()) <= 7 and not re.search(r"[.؛:،\d]", prev) else ""
        out.append((name + (f": {heading}" if heading else ""), body))
    return out


def pieces(doc: dict) -> list[tuple[str, str]]:
    """وثيقة ← [(لاحقة العنوان، النص)]."""
    text = clean(doc["text"])
    if doc["granularity"] in ("record", "course", "chunk", "qa", "group") and len(text.split()) <= ARTICLE_MAX + 60:
        return [("", text)] if text else []
    out = []
    for name, body in split_articles(text) or [("", text)]:
        parts = _pack([x for x in body.split("\n") if x.strip()], ARTICLE_MAX if name else MAX_WORDS)
        for i, part in enumerate(parts, 1):
            suffix = name + (f" ({i} من {len(parts)})" if name and len(parts) > 1 else "")
            out.append((suffix, f"{name}\n{part}" if name else part))
    return out


# ---------------------------------------------------------------- البناء
def _reviewed_ids() -> set[str]:
    """ما علّمته وعود وشهد بـ"نعم" في data/review/review.csv."""
    if not REVIEW.exists():
        return set()
    with REVIEW.open(encoding="utf-8-sig", newline="") as f:
        return {r["kb_id"] for r in csv.DictReader(f) if (r.get("reviewed") or "").strip() in ("نعم", "yes", "1")}


def build(corpus: Path = CORPUS, out: Path = CHUNKS) -> list[Chunk]:
    reviewed, chunks = _reviewed_ids(), []
    with corpus.open(encoding="utf-8") as f:
        docs = [json.loads(line) for line in f if line.strip()]
    for d in docs:
        if d["effective_status"] not in ("Verified", "Pending"):
            continue
        term = (d["term"] or TERM_ALL).replace("_", "-") if d["freshness"] == "dynamic" else TERM_ALL
        event = _event_dates(d["text"]) if d["dataset"] == "academic_calendar" else (None, None)
        for i, (suffix, text) in enumerate(pieces(d), 1):
            if len(text.split()) < 4:
                continue
            chunks.append(Chunk(
                chunk_id=f"{SHORT.get(d['category'], 'doc')}-{d['kb_id'][3:9].lower()}-{i}",
                text=text, title=" — ".join(x for x in (d["title"], suffix) if x), category=d["category"], term=term,
                source_url=d["source_url"], collected_at=d["collection_date"] or d["last_updated"],
                reviewed=d["verification_status"] == "Verified" or d["kb_id"] in reviewed,
                starts_on=event[0], ends_on=event[1]))
    ids = collections.Counter(c.chunk_id for c in chunks)
    assert max(ids.values()) == 1, f"رقم مقطع مكرر: {ids.most_common(1)}"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for c in chunks:
            row = {k: v for k, v in c.to_dict().items() if k != "score" and not (k.endswith("_on") and v is None)}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return chunks


def _event_dates(text: str) -> tuple[str | None, str | None]:
    dates = [f"{y}-{m}-{d}" for d, m, y in re.findall(r"(\d\d)/(\d\d)/(\d{4})", text)]
    return (dates[0], dates[-1]) if dates else (None, None)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    chunks = build()
    words = [len(c.text.split()) for c in chunks]
    print(f"{len(chunks)} مقطع. طول المقطع: الوسيط {statistics.median(words):.0f} كلمة، والأقصى {max(words)}")
    print(f"بلا رابط: {sum(not c.source_url for c in chunks)}. تمت مراجعتها: {sum(c.reviewed for c in chunks)}")
    for cat, n in collections.Counter(c.category for c in chunks).most_common():
        print(f"  {cat:<24}{n}")


if __name__ == "__main__":
    main()
