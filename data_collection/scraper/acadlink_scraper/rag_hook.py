"""Hook لإعادة بناء فهرس RAG — تطبيقاً لـ FR-14 (تحديث الفهرس).

هذه الدالة فارغة عن قصد: فريق الـ RAG يكتب جسمها لاحقاً لما يجهز الفهرس
(Chunking → Embeddings → Vector DB). نظام الـ scraping يستدعيها تلقائياً
بعد كل تشغيل فيه تغييرات، ويمرّر لها كل ما تحتاجه لتحديث جزئي بدل إعادة بناء كاملة.
"""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger(__name__)


def on_data_updated(term_dir: Path, changed_datasets: dict[str, dict], changes_report: Path) -> None:
    """تُستدعى بعد انتهاء التحديث إذا تغيّر شيء.

    Args:
        term_dir: مجلد الفصل، مثل data_collection/scraped/2026-2027_S2
        changed_datasets: لكل dataset تغيّر:
            {"added": [record_key...], "removed": [...], "modified": [...],
             "json_path": "<path to dataset json>"}
            استخدمي record_key / document_id لتحديث الـ chunks المرتبطة فقط.
        changes_report: مسار changes_report.md

    ملاحظات للتطبيق لاحقاً (FR-14 + FR-15):
        - السجلات verification_status="Pending" لا يجب أن تدخل الفهرس الرسمي قبل المراجعة
          (أو تدخل بعلامة "غير مُتحقق منه").
        - احذفي من الفهرس chunks السجلات الموجودة في "removed".
        - خزّني content_hash مع كل chunk لتتبع النسخ (FR-15).
    """
    log.info("RAG hook: %d dataset(s) changed in %s — لم يُطبّق بعد (TODO فريق RAG)",
             len(changed_datasets), term_dir)
    # TODO(RAG team): rebuild / incrementally update the vector index here.
    return None


def on_knowledge_base_updated(kb_dir: Path, changes: dict) -> None:
    """تُستدعى بعد بناء corpus/ إذا تغيّر شيء (FR-14).

    Args:
        kb_dir: data_collection/corpus/
                documents.jsonl → وحدات المعرفة (kb_id، text، source_url، last_updated، verification_status...)
        changes: {"added": [kb_id...], "removed": [...], "modified": [...]}

    التطبيق المقترح لفريق الـ RAG:
        1) احذفي من الـ vector DB كل chunks لـ kb_id في removed + modified
        2) قطّعي (chunk) وحوّلي لـ embeddings الوحدات في added + modified وأضيفيها
        3) خزّني مع كل chunk: kb_id, source_url, last_updated, verification_status (للاقتباس وذكر المصدر)
    """
    log.info("RAG hook (KB): +%d -%d ~%d — لم يُطبّق بعد (TODO فريق RAG)",
             len(changes.get("added", [])), len(changes.get("removed", [])), len(changes.get("modified", [])))
    # TODO(RAG team): incremental index update here.
    return None
