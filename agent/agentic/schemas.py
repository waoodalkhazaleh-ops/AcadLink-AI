"""Data contracts between the agent and the other parts of the system.

Part 1 (Query Understanding) -> QueryAnalysis
Part 2 (BM25 Retrieval)      -> list[RetrievedChunk]
Part 3 (RAG Generation)      -> GeneratedAnswer
Part 4 (this package)        -> AgentResponse, Inquiry
Part 5 (Backend / UI)        <- AgentResponse, Inquiry, ChairService
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


# ---------------------------------------------------------------- Part 1
class Intent(str, Enum):
    ACADEMIC_QUESTION = "academic_question"   # answer from the knowledge base
    HUMAN_REQUEST = "human_request"           # needs a decision / the chair
    INQUIRY_STATUS = "inquiry_status"         # "what happened to my request?"
    GREETING = "greeting"
    THANKS = "thanks"
    OUT_OF_SCOPE = "out_of_scope"


@dataclass
class QueryAnalysis:
    text: str
    intent: Intent = Intent.ACADEMIC_QUESTION
    category: str | None = None               # same values as chunk "category"
    entities: dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0                   # 0..1 confidence of the intent
    needs_clarification: bool = False
    clarification_question: str | None = None


# ---------------------------------------------------------------- Part 2
@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    score: float
    document_title: str = ""
    category: str | None = None
    verification_status: str | None = None    # Verified / Pending / Conflicting / Outdated
    source_url: str | None = None
    last_updated: str | None = None
    academic_year: str | None = None
    needs_review: bool = False

    @classmethod
    def from_chunk(cls, chunk: dict, score: float) -> "RetrievedChunk":
        """Build from one line of preprocessing/output/chunks.jsonl."""
        return cls(
            chunk_id=chunk["chunk_id"],
            text=chunk.get("text", ""),
            score=score,
            document_title=chunk.get("document_title", ""),
            category=chunk.get("category"),
            verification_status=chunk.get("verification_status"),
            source_url=chunk.get("source_url"),
            last_updated=chunk.get("last_updated"),
            academic_year=chunk.get("academic_year"),
            needs_review=bool(chunk.get("needs_review", False)),
        )


# ---------------------------------------------------------------- Part 3
@dataclass
class GeneratedAnswer:
    text: str
    citations: list[str] = field(default_factory=list)   # chunk_ids used
    abstained: bool = False                               # "I don't know"


# ---------------------------------------------------------------- Part 4
class Action(str, Enum):
    ANSWER = "answer"                          # grounded, reliable answer
    ANSWER_WITH_CAVEAT = "answer_with_caveat"  # answered, sources need care
    CLARIFY = "clarify"                        # ask the student a follow-up
    ESCALATE = "escalate"                      # forwarded to the chair
    STATUS_REPORT = "status_report"            # report the student's requests
    SMALL_TALK = "small_talk"
    DECLINE = "decline"                        # out of scope


class InquiryStatus(str, Enum):
    NEW = "new"                    # جديد
    UNDER_REVIEW = "under_review"  # قيد المراجعة (عند رئيسة القسم)
    ANSWERED = "answered"          # تمت الإجابة
    CLOSED = "closed"              # مغلق


STATUS_LABELS_AR = {
    InquiryStatus.NEW: "جديد",
    InquiryStatus.UNDER_REVIEW: "قيد المراجعة",
    InquiryStatus.ANSWERED: "تمت الإجابة",
    InquiryStatus.CLOSED: "مغلق",
}


@dataclass
class TraceStep:
    step: str
    detail: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Citation:
    chunk_id: str
    document_title: str
    verification_status: str | None
    source_url: str | None
    last_updated: str | None


@dataclass
class AgentResponse:
    action: Action
    message: str
    inquiry_id: int | None = None
    status: InquiryStatus | None = None
    citations: list[Citation] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["action"] = self.action.value
        data["status"] = self.status.value if self.status else None
        return data


@dataclass
class Inquiry:
    id: int
    student_id: str
    question: str
    status: InquiryStatus
    category: str | None
    action: str
    bot_answer: str | None
    chair_answer: str | None
    escalation_reason: str | None
    flags: list[str]
    created_at: str
    updated_at: str
    answered_at: str | None
    parent_id: int | None = None
