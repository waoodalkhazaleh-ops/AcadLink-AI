"""Preprocessing لطبقة الداتا → مقاطع جاهزة للـ BM25.

التشغيل (من مجلد المشروع الرئيسي):
    python data_collection/preprocessing/preprocess.py

المدخل:  data_collection/corpus/documents.jsonl
المخرجات بمجلد data_collection/preprocessed/:
    chunks.jsonl          كل سطر مقطع: النص الأصلي للعرض + الكلمات (tokens) للـ BM25 + المصدر والتاريخ
    preprocess_report.md  ملخص الأرقام
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
from pathlib import Path

from arabic_text import preprocess

USABLE = {"Verified", "Pending"}
MAX_WORDS = 300      # أقصى طول للمقطع
OVERLAP = 50         # كلمات مشتركة بين كل مقطع واللي بعده عشان ما تنقطع المعلومة بالنص
MIN_TOKENS = 3       # مقطع أقل من هيك ما إله فايدة بالبحث

KEEP_FIELDS = ("kb_id", "title", "category", "category_ar", "subcategory", "granularity", "dataset", "origin",
               "owner", "source_url", "source_authority", "last_updated", "term", "verification_status",
               "effective_status", "freshness", "text_quality")


# كلمات بيستخدمها الطلاب بأسئلتهم بس مش مكتوبة بنص الوثيقة نفسه. بتنضاف للـ tokens بس (مش للنص المعروض).
# مثال: سجل الشعبة ما فيه كلمة "محاضرة"، بس الطالب بيسأل "متى محاضرة تعلم الآلة".
CATEGORY_HINTS = {
    "course_schedule": "جدول محاضرة موعد وقت دوام قاعة شعبة مدرس دكتور",
    "faculty": "دكتور استاذ ايميل بريد تواصل مكتب",
    "department_leadership": "تواصل ايميل بريد مسؤول",
    "fees_financial": "رسوم سعر تكلفة دفع ساعة",
    "academic_calendar": "تقويم موعد تاريخ بداية نهاية فصل امتحانات",
    "study_plan": "خطة مادة مساق متطلب ساعات معتمدة",
}


# ------------------------------------------------------------------ 1) تنظيف النص
_FRONT_MATTER = re.compile(r"^\s*---\s*\n.*?\n---\s*\n", re.S)          # ترويسة YAML بملفات md الفريق
_MD = re.compile(r"(^|\n)\s{0,3}(#{1,6}|[-*+]|\d+[.)])\s+")              # عناوين وقوائم markdown
_URL = re.compile(r"https?://\S+")
_PIPES = re.compile(r"\s*\|\s*")                                      # جداول markdown
_SPACES = re.compile(r"[ \t\u00a0]+")
_BLANKS = re.compile(r"\n{3,}")


_META_LINE = re.compile(r"(?m)^\s*[a-z_]{3,30}:\s.*$")              # سطور زي "file_name: ..." و "sha256: ..."
_META_INLINE = re.compile(r"\b(document_title|file_name|record_type|original_file_name|source_url|source_ids|"
                          r"source_authority|collection_date|language|verification_status|sha256|content_type|"
                          r"downloaded_at|page_url):\s*\S*")


def clean(text: str) -> str:
    t = _FRONT_MATTER.sub("", text or "")
    t = _META_LINE.sub("", t)
    t = _META_INLINE.sub(" ", t)
    t = _URL.sub(" ", t)
    t = _MD.sub(r"\1", t)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"\n\s*\|?\s*:?-{3,}.*", "", t)                          # سطور |---|---|
    t = _PIPES.sub(" | ", t)
    t = _SPACES.sub(" ", t)
    return _BLANKS.sub("\n\n", t).strip()


# ------------------------------------------------------------------ 2) التقطيع (chunking)
def chunk(text: str) -> list[str]:
    """بنقسم على الفقرات، وبنجمّع فقرات لحد ~300 كلمة. فقرة أطول من هيك بتنقسم بالكلمات مع تداخل."""
    words_total = len(text.split())
    if words_total <= MAX_WORDS:
        return [text]
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\S)", text) if p.strip()]
    pieces: list[str] = []
    for p in paras:                                   # فقرة طويلة جداً → شرائح بالكلمات
        w = p.split()
        if len(w) <= MAX_WORDS:
            pieces.append(p)
        else:
            step = MAX_WORDS - OVERLAP
            pieces += [" ".join(w[i:i + MAX_WORDS]) for i in range(0, len(w), step) if w[i:i + MAX_WORDS]]
    chunks, cur, cur_n = [], [], 0
    for p in pieces:
        n = len(p.split())
        if cur and cur_n + n > MAX_WORDS:
            chunks.append("\n".join(cur))
            tail = " ".join("\n".join(cur).split()[-OVERLAP:])    # تداخل مع المقطع اللي قبل
            cur, cur_n = [tail], len(tail.split())
        cur.append(p)
        cur_n += n
    if cur:
        chunks.append("\n".join(cur))
    return chunks


# ------------------------------------------------------------------ التشغيل
def main() -> None:
    root = Path(__file__).resolve().parent.parent          # data_collection/
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(root / "corpus" / "documents.jsonl"))
    ap.add_argument("--out", default=str(root / "preprocessed"))
    ap.add_argument("--no-stem", action="store_true", help="بدون تجذيع خفيف")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    docs = [json.loads(line) for line in Path(args.input).open(encoding="utf-8") if line.strip()]
    stats = collections.Counter()
    by_cat = collections.Counter()
    lengths = []
    skipped = []

    with (out_dir / "chunks.jsonl").open("w", encoding="utf-8") as f:
        for d in docs:
            stats["units_total"] += 1
            if d.get("effective_status") not in USABLE:
                stats["skipped_status_" + str(d.get("effective_status"))] += 1
                continue
            body = clean(d.get("text") or "")
            title = clean(d.get("title") or "")
            parts = chunk(body) if body else []
            if len(parts) > 1:
                stats["units_split"] += 1
            for i, part in enumerate(parts, 1):
                # العنوان بنضيفه للكلمات (بيقوّي البحث) بس مش للنص المعروض
                tokens = preprocess(f"{title}\n{part}", stem=not args.no_stem)
                tokens += preprocess(CATEGORY_HINTS.get(d.get("category"), ""), stem=not args.no_stem)
                if len(tokens) < MIN_TOKENS:
                    skipped.append(d["kb_id"])
                    stats["skipped_too_short"] += 1
                    continue
                rec = {"chunk_id": f"{d['kb_id']}#{i}", "chunk_index": i, "chunk_count": len(parts)}
                rec.update({k: d.get(k) for k in KEEP_FIELDS})
                rec["text"] = part
                rec["tokens"] = tokens
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                stats["chunks"] += 1
                by_cat[d.get("category_ar") or d.get("category")] += 1
                lengths.append(len(tokens))

    report = [
        "# تقرير الـ preprocessing", "",
        f"- الوحدات بالـ corpus: **{stats['units_total']}**",
        f"- المقاطع الجاهزة للـ BM25: **{stats['chunks']}**",
        f"- وحدات طويلة انقسمت لأكتر من مقطع: {stats['units_split']}",
        f"- مقاطع انشالت لأنها قصيرة جداً (< {MIN_TOKENS} كلمات): {stats['skipped_too_short']}",
        f"- طول المقطع بالكلمات بعد المعالجة: الوسيط {statistics.median(lengths) if lengths else 0}، "
        f"الأقصى {max(lengths) if lengths else 0}",
        f"- التجذيع الخفيف: {'لا' if args.no_stem else 'نعم'}", "",
        "## وحدات ما دخلت (حسب الحالة)", "",
        *[f"- {k.replace('skipped_status_', '')}: {v}" for k, v in sorted(stats.items()) if k.startswith("skipped_status_")],
        "", "## المقاطع حسب الفئة", "", "| الفئة | المقاطع |", "|---|---|",
        *[f"| {c} | {n} |" for c, n in by_cat.most_common()],
    ]
    (out_dir / "preprocess_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report[:8]))
    print(f"\n→ {out_dir / 'chunks.jsonl'}")


if __name__ == "__main__":
    main()
