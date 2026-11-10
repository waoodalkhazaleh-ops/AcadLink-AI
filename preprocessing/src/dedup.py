"""Step 7 — Deduplication.

Three levels, all reported in reports/dedup_report.md:
  1. Document level — Jaccard similarity of word 5-gram shingles between every pair of
     documents. Known duplicate (DSAI study plan held by haala and shahd) is resolved by the
     owner's decision in config.PREFERRED_DUPLICATE; its differences are listed.
  2. Exact chunk duplicates — same SHA-1 of the normalized body (context line excluded).
  3. Near chunk duplicates — Jaccard >= NEAR_DUP_THRESHOLD between chunks of different docs.
     >= 0.95 is treated as a duplicate; 0.85–0.95 is only reported (forms of different
     departments look alike but differ in the details that matter).
Within every duplicate group, the kept chunk is chosen by: verification status
(Verified > Conflicting > Pending), then the more recent / more complete document.
"""
import hashlib
import re
from itertools import combinations

from . import clean, config

STATUS_RANK = {"Verified": 0, "Conflicting": 1, "Pending": 2}


def shingles(text: str, n: int = 5) -> set:
    toks = re.findall(r"\w+", text)
    return {" ".join(toks[i:i + n]) for i in range(max(1, len(toks) - n + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def body(chunk: dict) -> str:
    return clean.normalize(chunk["text"].split("\n", 1)[1] if "\n" in chunk["text"] else chunk["text"])


def priority(chunk: dict, doc_order: dict) -> tuple:
    return (STATUS_RANK.get(chunk["verification_status"], 9), -chunk["word_count"], doc_order[chunk["doc_uid"]])


def run(chunks: list[dict], doc_texts: dict) -> tuple[list[dict], dict]:
    report = {"doc_pairs": [], "preferred": None, "exact_groups": [], "near_pairs": [], "removed": []}
    doc_order = {uid: i for i, uid in enumerate(doc_texts)}

    # 1. document level
    sh = {uid: shingles(clean.normalize(t)) for uid, t in doc_texts.items()}
    for a, b in combinations(doc_texts, 2):
        j = jaccard(sh[a], sh[b])
        if j >= 0.3:
            report["doc_pairs"].append({"a": a, "b": b, "jaccard": round(j, 3)})
    pd = config.PREFERRED_DUPLICATE
    if pd["drop"] in doc_texts and pd["keep"] in doc_texts:
        codes = lambda t: set(re.findall(r"\b\d{6,7}\b", t))
        ca, cb = codes(doc_texts[pd["keep"]]), codes(doc_texts[pd["drop"]])
        report["preferred"] = {**pd, "jaccard": round(jaccard(sh[pd["keep"]], sh[pd["drop"]]), 3),
                               "codes_only_in_keep": sorted(ca - cb), "codes_only_in_drop": sorted(cb - ca)}
        dropped = [c for c in chunks if c["doc_uid"] == pd["drop"]]
        report["removed"] += [{"chunk_id": c["chunk_id"], "reason": "وثيقة مكررة — القرار 4", "kept": pd["keep"]} for c in dropped]
        chunks = [c for c in chunks if c["doc_uid"] != pd["drop"]]

    # 2. exact chunk duplicates
    groups = {}
    for c in chunks:
        groups.setdefault(hashlib.sha1(body(c).encode()).hexdigest(), []).append(c)
    remove = set()
    for g in groups.values():
        if len(g) > 1:
            g = sorted(g, key=lambda c: priority(c, doc_order))
            report["exact_groups"].append({"kept": g[0]["chunk_id"], "removed": [c["chunk_id"] for c in g[1:]]})
            others = sorted({c["doc_uid"] for c in g[1:]} - {g[0]["doc_uid"]})
            if others:   # same text in another document: keep the link so no document loses it
                g[0]["also_in_documents"] = sorted(set(g[0].get("also_in_documents", [])) | set(others))
            for c in g[1:]:
                remove.add(c["chunk_id"])
                report["removed"].append({"chunk_id": c["chunk_id"], "reason": "مطابق حرفيًا", "kept": g[0]["chunk_id"]})
    chunks = [c for c in chunks if c["chunk_id"] not in remove]

    # 3. near duplicates across documents
    csh = {c["chunk_id"]: shingles(body(c)) for c in chunks}
    by_id = {c["chunk_id"]: c for c in chunks}
    for a, b in combinations(chunks, 2):
        if a["doc_uid"] == b["doc_uid"] or min(a["word_count"], b["word_count"]) < 15:
            continue
        j = jaccard(csh[a["chunk_id"]], csh[b["chunk_id"]])
        if j >= config.NEAR_DUP_THRESHOLD:
            keep, drop = sorted([a, b], key=lambda c: priority(c, doc_order))
            action = "removed" if j >= 0.95 else "reported"
            report["near_pairs"].append({"a": a["chunk_id"], "b": b["chunk_id"], "jaccard": round(j, 3),
                                         "action": action, "kept": keep["chunk_id"] if action == "removed" else None})
            if action == "removed":
                remove.add(drop["chunk_id"])
                if drop["doc_uid"] != keep["doc_uid"]:
                    keep["also_in_documents"] = sorted(set(keep.get("also_in_documents", [])) | {drop["doc_uid"]})
                report["removed"].append({"chunk_id": drop["chunk_id"], "reason": f"شبه مطابق (Jaccard {j:.2f})",
                                          "kept": keep["chunk_id"]})
    chunks = [c for c in chunks if c["chunk_id"] not in remove]
    return chunks, report


def write_report(report: dict, path) -> None:
    L = ["# تقرير إزالة التكرار — الخطوة 7 | Deduplication Report", "",
         "> مولَّد تلقائيًا بواسطة `src/dedup.py`.", "",
         "## 1. التشابه على مستوى الوثائق (Jaccard ≥ 0.30)", "", "| الوثيقة أ | الوثيقة ب | Jaccard |", "|---|---|---|"]
    L += [f"| `{p['a']}` | `{p['b']}` | {p['jaccard']} |" for p in sorted(report["doc_pairs"], key=lambda x: -x["jaccard"])] or ["| — | — | — |"]
    p = report["preferred"]
    if p:
        L += ["", "## 2. الخطة الدراسية المكررة (القرار 4)", "",
              f"- **المعتمدة:** `{p['keep']}` · **المستبعدة:** `{p['drop']}` · Jaccard = {p['jaccard']}",
              f"- **السبب:** {p['reason']}",
              f"- **أرقام مساقات في المعتمدة فقط:** {', '.join(p['codes_only_in_keep']) or '—'}",
              f"- **أرقام مساقات في المستبعدة فقط:** {', '.join(p['codes_only_in_drop']) or '—'}",
              "- هذه الفروقات تحتاج مراجعة بشرية للتأكد من أن النسخة المعتمدة هي الأحدث فعلًا."]
    L += ["", "## 3. أجزاء مطابقة حرفيًا", ""]
    L += [f"- أُبقي `{g['kept']}` وحُذف: " + "، ".join(f"`{x}`" for x in g["removed"]) for g in report["exact_groups"]] or ["- لا يوجد."]
    L += ["", f"## 4. أجزاء شبه مطابقة بين وثائق مختلفة (Jaccard ≥ {config.NEAR_DUP_THRESHOLD})", "",
          "| الجزء أ | الجزء ب | Jaccard | الإجراء |", "|---|---|---|---|"]
    L += [f"| `{n['a']}` | `{n['b']}` | {n['jaccard']} | {'حُذف المكرر وأُبقي `' + n['kept'] + '`' if n['action'] == 'removed' else 'للمراجعة فقط'} |"
          for n in report["near_pairs"]] or ["| — | — | — | — |"]
    L += ["", f"## 5. المجموع: حُذف {len(report['removed'])} جزءًا", ""]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
