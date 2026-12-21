"""Learned knowledge: answers approved by the department chair.

When the chair answers a question the documents did not cover, the
answer is saved here. The next student who asks the same question gets
the approved answer immediately instead of being sent to the chair
again. Learned answers can also be exported in the chunks.jsonl format
so Part 2 can add them to its index (FR-14).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import AgentConfig
from .schemas import RetrievedChunk
from .store import InquiryStore
from .text import normalize

LEARNED_TITLE = "رد معتمد من رئيسة القسم"


@dataclass
class LearnedMatch:
    entry: dict
    similarity: float

    @property
    def chunk_id(self) -> str:
        return f"learned:LA-{self.entry['id']:03d}#000"

    def as_chunk(self) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=self.chunk_id,
            text=self.entry["answer"],
            score=self.similarity,
            document_title=LEARNED_TITLE,
            category=self.entry["category"],
            verification_status="Verified",
            last_updated=self.entry["updated_at"][:10],
        )


class LearnedKnowledge:
    def __init__(self, store: InquiryStore, config: AgentConfig | None = None):
        self.store = store
        self.config = config or AgentConfig()

    def match(self, question: str) -> LearnedMatch | None:
        """Best active learned answer for this question, if similar enough."""
        best: LearnedMatch | None = None
        for entry in self.store.list_learned(active_only=True):
            sim = self.config.question_similarity(question, entry["question"])
            if best is None or sim > best.similarity:
                best = LearnedMatch(entry, sim)
        if best and best.similarity >= self.config.learned_match_threshold:
            return best
        return None

    def add(self, question: str, answer: str, *, category: str | None = None,
            source_inquiry_id: int | None = None) -> dict:
        """Save a chair-approved answer. Updates it if the question exists."""
        for entry in self.store.list_learned(active_only=True):
            if normalize(entry["question"]) == normalize(question):
                return self.store.update_learned(entry["id"], answer=answer,
                                                 category=category or entry["category"])
        return self.store.add_learned(question, answer, category=category,
                                      source_inquiry_id=source_inquiry_id)

    def export_jsonl(self, path: str | Path) -> int:
        """Write active learned answers as chunks (same fields as chunks.jsonl)."""
        entries = self.store.list_learned(active_only=True)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            for e in entries:
                doc = f"LA-{e['id']:03d}"
                text = f"[{LEARNED_TITLE}]\nسؤال: {e['question']}\nجواب: {e['answer']}"
                chunk = {
                    "chunk_id": f"learned:{doc}#000", "doc_uid": f"learned:{doc}",
                    "document_id": doc, "source_member": "chair",
                    "document_title": f"{LEARNED_TITLE}: {e['question']}",
                    "category": e["category"], "subcategory": "learned_answer",
                    "section_path": [LEARNED_TITLE], "article_number": None,
                    "chunk_index": 0, "text": text,
                    "text_normalized": normalize(text),
                    "word_count": len(text.split()), "page_start": None,
                    "page_end": None, "source_file": None, "source_url": None,
                    "academic_year": None, "last_updated": e["updated_at"][:10],
                    "verification_status": "Verified", "audience": "students",
                    "issuing_department": "data_science_ai",
                    "extraction_method": "chair_answer", "segmentation_mode": "qa",
                    "ocr_confidence": None, "needs_review": False, "review_reasons": [],
                }
                f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
        return len(entries)
