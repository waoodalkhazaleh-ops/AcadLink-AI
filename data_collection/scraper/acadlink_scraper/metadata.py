"""Metadata لكل سجل — بنفس حقول sources.json عند الفريق (data_collection/README.md)
+ حقول إضافية خاصة بالجمع الآلي (record_key, content_hash, term, ...).

قاعدة: أي شيء يُجمع آلياً يأخذ verification_status = "Pending".
وأي معلومة غير متوفرة = null (ما بنخمّن).
"""
from __future__ import annotations

import datetime as dt
import hashlib

from .text import content_hash, slugify_en

TEAM_FIELDS = [
    "document_id", "document_title", "category", "source_url", "source_authority",
    "publication_date", "last_updated", "collection_date", "academic_year", "language",
    "file_name", "verification_status", "notes",
]

DATASET_PREFIX = {
    "departments": "DEP",
    "course_schedule": "SCH",
    "academic_calendar": "CAL",
    "faculty_members": "FAC",
    "leadership": "LEAD",
    "department_governance": "GOV",
    "course_descriptions": "CRS",
    "study_plans": "PLAN",
    "announcements": "ANN",
    "custom_pages": "PAGE",
    "broken_links_check": "LINK",
    "student_forms": "FORM",
    "department_pages": "DPAGE",
    "regulations": "REG",
    "fees": "FEE",
}


def make_document_id(prefix: str, record_key: str) -> str:
    """معرّف ثابت وفريد. إذا المفتاح فيه عربي، نضيف 8 خانات من hash حتى ما يتكرر."""
    ascii_part = slugify_en(record_key, 70).upper()
    if not record_key.isascii() or ascii_part.lower() != record_key.lower().replace("-", "_"):
        ascii_part += "-" + hashlib.sha1(record_key.encode("utf-8")).hexdigest()[:8].upper()
    return f"SCR-{prefix}-{ascii_part}"


def make_record(*, dataset: str, record_key: str, data: dict, title: str, category: str,
                source_url: str, term, source_authority: str, language: str = "ar",
                file_name: str | None = None, publication_date: str | None = None,
                last_updated: str | None = None, notes: str | None = None,
                academic_year: str | None = "__term__") -> dict:
    """ينشئ سجلاً كاملاً: حقول الفريق أولاً، ثم البيانات، ثم حقول التتبع."""
    prefix = DATASET_PREFIX.get(dataset, "SCR")
    rec = {
        "document_id": make_document_id(prefix, record_key),
        "document_title": title,
        "category": category,
        "source_url": source_url,
        "source_authority": source_authority,
        "publication_date": publication_date,
        "last_updated": last_updated,
        "collection_date": dt.date.today().isoformat(),
        "academic_year": term.academic_year if academic_year == "__term__" else academic_year,
        "language": language,
        "file_name": file_name,
        "verification_status": "Pending",
        "notes": notes,
    }
    rec.update(data)
    rec["record_key"] = record_key
    rec["term"] = term.folder
    rec["collection_method"] = "automated_scraper"
    rec["content_hash"] = content_hash(data)
    return rec
