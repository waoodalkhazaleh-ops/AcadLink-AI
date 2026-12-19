"""Step 8 — Quality validation of the final outputs.

Hard checks (pipeline fails if any is violated) + review report for humans.
"""
import json
import random
from collections import Counter

from . import config

REQUIRED = ["chunk_id", "doc_uid", "document_id", "source_member", "document_title", "category", "section_path",
            "article_number", "chunk_index", "text", "text_normalized", "word_count", "page_start", "page_end",
            "source_file", "source_url", "academic_year", "last_updated", "verification_status", "audience",
            "extraction_method", "ocr_confidence", "needs_review"]


def check(chunks: list[dict], catalog: dict) -> list[str]:
    docs = {d["doc_uid"]: d for d in catalog["documents"]}
    excluded = {d["doc_uid"] for d in catalog["excluded"]}
    errors = []
    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)):
        errors.append("duplicate chunk_id")
    for c in chunks:
        cid = c.get("chunk_id")
        missing = [k for k in REQUIRED if k not in c]
        if missing:
            errors.append(f"{cid}: missing fields {missing}")
        body = c["text"].split("\n", 1)[1] if "\n" in c["text"] else ""
        if not body.strip():
            errors.append(f"{cid}: empty body")
        if c["doc_uid"] not in docs:
            errors.append(f"{cid}: doc_uid not in catalog")
        if c["doc_uid"] in excluded:
            errors.append(f"{cid}: chunk from an excluded document")
        if c["verification_status"] in config.EXCLUDED_STATUSES:
            errors.append(f"{cid}: status {c['verification_status']}")
        if any(p in c["source_file"] for p in config.QUESTION_PATTERNS):
            errors.append(f"{cid}: chunk from a question file")
        if c["word_count"] > config.CHUNK_HARD_MAX + config.CHUNK_OVERLAP:
            errors.append(f"{cid}: {c['word_count']} words > hard max")
    return errors


def review_report(chunks: list[dict], catalog: dict, ocr_info: dict) -> str:
    L = ["# تقرير المراجعة البشرية — Review Report", "",
         "> مولَّد تلقائيًا بواسطة `src/validate.py`. كل بند هنا لم يُصحَّح آليًا عمدًا: النص يبقى كما استُخرج،",
         "> ويجب مقارنته بالوثيقة الأصلية قبل الاعتماد عليه في الإجابة.", ""]
    flagged = [c for c in chunks if c["needs_review"]]
    L += [f"**عدد الأجزاء التي تحتاج مراجعة:** {len(flagged)} من {len(chunks)}", ""]
    L += ["## 1. صفحات OCR ومتوسط الثقة", "", "| الوثيقة | الصفحات | أقل ثقة | متوسط الثقة | صفحات تحت العتبة |", "|---|---|---|---|---|"]
    for uid, info in ocr_info.items():
        pc = info["page_confidence"]
        if not pc:
            continue
        vals = list(pc.values())
        low = [str(p) for p, v in pc.items() if v < config.OCR_REVIEW_THRESHOLD]
        L.append(f"| `{uid}` | {len(vals)} | {min(vals)} | {round(sum(vals) / len(vals), 1)} | {', '.join(low) or '—'} |")
    L += ["", "## 2. الأجزاء المعلَّمة `needs_review`", "", "| chunk_id | الصفحات | السبب |", "|---|---|---|"]
    for c in flagged:
        pages = f"{c['page_start']}–{c['page_end']}" if c["page_start"] else "—"
        L.append(f"| `{c['chunk_id']}` | {pages} | {'؛ '.join(c['review_reasons'])} |")
    L += ["", "## 3. وثائق مُدخلة بحالة غير `Verified`", "",
          "هذه الوثائق مُدخلة حسب القرار 2، وحالتها موجودة في كل جزء ليتمكن النظام من التنبيه أو الفلترة:", "",
          "| الوثيقة | الحالة |", "|---|---|"]
    for d in catalog["documents"]:
        if d["verification_status"] != "Verified":
            L.append(f"| `{d['doc_uid']}` — {d['document_title']} | `{d['verification_status']}` |")
    L += ["", "## 4. الوثائق المستبعدة", "", "| الوثيقة | السبب |", "|---|---|"]
    L += [f"| `{d['doc_uid']}` | {d['reason']} |" for d in catalog["excluded"]]
    return "\n".join(L) + "\n"


def sample(chunks: list[dict], k: int = 10, seed: int = 42) -> list[dict]:
    return random.Random(seed).sample(chunks, min(k, len(chunks)))


def stats(chunks: list[dict], catalog: dict) -> dict:
    wc = sorted(c["word_count"] for c in chunks)
    buckets = Counter()
    for w in wc:
        buckets["<40" if w < 40 else "40-99" if w < 100 else "100-199" if w < 200 else
                "200-499" if w < 500 else "500-700" if w <= 700 else ">700"] += 1
    return {
        "documents_included": len(catalog["documents"]),
        "documents_excluded": len(catalog["excluded"]),
        "chunks": len(chunks),
        "words_total": sum(wc),
        "words_per_chunk": {"min": wc[0], "median": wc[len(wc) // 2], "mean": round(sum(wc) / len(wc), 1), "max": wc[-1]},
        "length_distribution": {k: buckets.get(k, 0) for k in ["<40", "40-99", "100-199", "200-499", "500-700", ">700"]},
        "chunks_by_member": dict(Counter(c["source_member"] for c in chunks)),
        "chunks_by_category": dict(Counter(c["category"] for c in chunks)),
        "chunks_by_status": dict(Counter(c["verification_status"] for c in chunks)),
        "chunks_by_extraction": dict(Counter(c["extraction_method"] for c in chunks)),
        "chunks_needing_review": sum(c["needs_review"] for c in chunks),
    }
