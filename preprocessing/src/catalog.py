"""Step 1 — Unified metadata catalog.

Members use different ID schemes (REG-001, GP-A, doc_001, SYL-NLP...) and slightly
different sources.json fields. This step gives every knowledge document a global
`doc_uid` = "<member>:<document_id>" and one schema, while keeping the original ID.
"""
import json
from pathlib import Path

import yaml

from . import config

CORE_FIELDS = ["document_title", "source_url", "source_authority", "publication_date", "last_updated",
               "collection_date", "academic_year", "language", "verification_status", "notes"]


def _md_front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.index("\n---", 3)
        return yaml.safe_load(text[3:end]) or {}
    return {}


def _md_title(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def build(inventory: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (catalog of included documents, list of excluded documents with reasons)."""
    sources = {}
    for member in config.MEMBERS:
        for sj in (config.DATA_DIR / member).rglob("sources.json"):
            for r in json.loads(sj.read_text(encoding="utf-8")):
                sources[(member, r["document_id"])] = r

    catalog, excluded = [], []
    for row in inventory:
        if row["class"] != "knowledge" and not (row["class"] == "excluded" and row["document_ids"]):
            continue
        member = row["member"]
        path = config.DATA_DIR / row["path"]
        rel = row["path"]

        if row["type"] == "md" and "department_information" in rel:
            # Department pages: one Markdown file = one document, sources listed in front-matter.
            fm = _md_front_matter(path)
            src_ids = fm.get("source_ids", [])
            recs = [sources[(member, s)] for s in src_ids if (member, s) in sources]
            doc_id = "DEPT-" + path.stem
            meta = {
                "document_title": _md_title(path),
                "source_url": fm.get("source_url") or (fm.get("source_urls") or [None])[0],
                "source_urls": fm.get("source_urls") or ([fm["source_url"]] if fm.get("source_url") else []),
                "source_authority": fm.get("source_authority"),
                "publication_date": None, "last_updated": None,
                "collection_date": str(fm.get("collection_date")) if fm.get("collection_date") else None,
                "academic_year": None, "language": fm.get("language", "ar"),
                "verification_status": fm.get("verification_status"),
                "notes": " ".join(r["notes"] for r in recs if r.get("notes")) or None,
                "source_record_ids": src_ids,
            }
            category = "department_information"
            subcategory = recs[0].get("subcategory") if recs else None
            audience = None
        elif not row["document_ids"]:
            # a file with no record in sources.json: never guess its metadata — report and skip
            excluded.append({"doc_uid": f"{member}:?", "source_file": rel, "verification_status": None,
                             "reason": "ملف بلا سجل في sources.json — لم يُعالج (أضيفي له سجلًا ثم أعيدي التشغيل)"})
            continue
        else:
            doc_id = row["document_ids"][0]
            r = sources[(member, doc_id)]
            meta = {k: r.get(k) for k in CORE_FIELDS}
            meta["source_urls"] = [r["source_url"]] if r.get("source_url") else []
            meta["source_record_ids"] = [doc_id]
            category = config.CATEGORY_MAP.get(r.get("category"), r.get("category"))
            subcategory = r.get("subcategory") or r.get("document_type")
            audience = r.get("audience")

        uid = f"{member}:{doc_id}"
        entry = {
            "doc_uid": uid, "document_id": doc_id, "source_member": member, **meta,
            "category": category, "subcategory": subcategory, "audience": audience,
            "issuing_department": "university" if member == "waood" and category == "university_regulations"
            else ("data_science_ai" if category == "department_information" else config.ISSUING_DEPARTMENT.get(uid)),
            "source_file": rel, "file_type": row["type"],
            "page_count": row.get("pages"),
            "extraction_method": row.get("extraction_method"),
            "method_evidence": row.get("method_evidence"),
        }
        reason = None
        if row["class"] == "excluded":
            reason = row["reason"]
        elif uid in config.EXCLUDED_DOCS:
            reason = config.EXCLUDED_DOCS[uid]
        # (the duplicated study plan is resolved later, in Step 7 — dedup — where it is measured)
        if reason:
            excluded.append({"doc_uid": uid, "source_file": rel, "verification_status": entry["verification_status"],
                             "reason": reason})
        else:
            catalog.append(entry)
    return catalog, excluded


def main(inventory: list[dict]):
    catalog, excluded = build(inventory)
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (config.OUTPUT_DIR / "documents_catalog.json").write_text(
        json.dumps({"documents": catalog, "excluded": excluded}, ensure_ascii=False, indent=2), encoding="utf-8")
    return catalog, excluded
