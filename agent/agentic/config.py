"""Tunable settings of the agent (thresholds, limits, rule phrases)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentConfig:
    # Retrieval
    top_k: int = 5
    max_refinements: int = 2          # extra retrieval attempts per question

    # Evidence is "sufficient" when the best chunk covers enough of the
    # question's content terms. Coverage does not depend on the scale of
    # the retriever's score, so it works for BM25, dense or hybrid.
    min_coverage: float = 0.5
    min_score: float = 0.0            # optional absolute floor on the score
    # No academic category and coverage below this -> out of scope
    out_of_scope_coverage: float = 0.34

    # Clarification
    min_question_terms: int = 2       # fewer meaningful words -> ask to clarify
    max_clarifications: int = 1       # after that, escalate instead

    # Follow-up of escalated inquiries
    review_sla_hours: int = 48        # under-review longer than this = overdue

    # Grouping repeated questions (FR-17)
    similar_question_threshold: float = 0.6

    # Statuses of sources that need a caveat in the answer (FR-06)
    caution_statuses: tuple[str, ...] = ("Pending", "Conflicting", "Outdated")

    # Phrases that mean the student needs a human decision (FR-07).
    # They describe a personal request, not a question about a rule:
    # "مين رئيسة القسم؟" is information, "بدي احكي مع رئيسة القسم" is not.
    human_phrases: list[str] = field(default_factory=lambda: [
        "استثناء", "استثنائي", "ظرف خاص", "ظروف خاصة", "ظرفي", "حالتي",
        "وضعي", "تظلم", "اعتراض على", "بدي اعترض", "شكوى", "بدي اشتكي",
        "مشكلة مع", "احكي مع رئيسة القسم", "احكي مع الدكتورة",
        "اتواصل مع رئيسة القسم", "حولني", "حوليني", "حول سؤالي",
        "موافقة خاصة", "توافقي", "تسمحيلي", "اسمحيلي", "احكي مع حدا",
        "احكي مع انسان", "مراجعة علامتي",
    ])

    # Phrases that mean "what happened to my request?"
    status_phrases: list[str] = field(default_factory=lambda: [
        "حالة طلبي", "شو صار بطلبي", "شو صار بسؤالي", "شو صار باستفساري",
        "حالة استفساري", "وين وصل طلبي", "ردت علي", "رد على طلبي",
        "اجا رد", "في رد",
    ])

    greeting_phrases: list[str] = field(default_factory=lambda: [
        "مرحبا", "مرحبتين", "السلام عليكم", "اهلا", "اهلين", "صباح الخير",
        "مساء الخير", "hello", "hi",
    ])

    thanks_phrases: list[str] = field(default_factory=lambda: [
        "شكرا", "يعطيك العافية", "يسلمو", "مشكور", "مشكورة", "thanks",
        "thank you",
    ])
