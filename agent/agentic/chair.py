"""What the department chair (and her dashboard) can do with inquiries.

Covers FR-11, FR-12, FR-16, FR-17, FR-18 on the agent side; the
dashboard UI itself is Part 5.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from statistics import mean

from .config import AgentConfig
from .schemas import Inquiry, InquiryStatus as S
from .store import InquiryStore
from .text import jaccard


class ChairService:
    def __init__(self, store: InquiryStore, config: AgentConfig | None = None):
        self.store = store
        self.config = config or AgentConfig()

    # -------------------------------------------------------------- queue
    def review_queue(self) -> list[Inquiry]:
        """Inquiries waiting for the chair, oldest first (US-08)."""
        return self.store.list_by_status(S.UNDER_REVIEW)

    def answers_to_check(self) -> list[Inquiry]:
        """Agent answers that used Pending/Conflicting/Outdated sources."""
        return [i for i in self.store.list_by_status(S.ANSWERED)
                if "needs_chair_check" in i.flags]

    def overdue(self, now: datetime | None = None) -> list[Inquiry]:
        return self.store.overdue(self.config.review_sla_hours, now)

    # -------------------------------------------------------------- actions
    def reply(self, inquiry_id: int, answer: str,
              at: datetime | None = None) -> Inquiry:
        """Answer an inquiry; it is linked to its student by id (FR-11)."""
        if not answer.strip():
            raise ValueError("answer is empty")
        inquiry = self.store.get(inquiry_id)
        flags = [f for f in inquiry.flags if f != "needs_chair_check"]
        if inquiry.status is S.ANSWERED:
            # Correcting / confirming an agent answer: reopen then answer,
            # so the history shows both steps.
            self.store.transition(inquiry_id, S.UNDER_REVIEW, actor="chair",
                                  detail="chair reviewing agent answer", at=at)
        return self.store.transition(inquiry_id, S.ANSWERED, actor="chair",
                                     detail="chair replied", at=at,
                                     chair_answer=answer.strip(), flags=flags)

    def confirm_agent_answer(self, inquiry_id: int) -> Inquiry:
        """The chair checked a cautious agent answer and agrees with it."""
        inquiry = self.store.get(inquiry_id)
        flags = [f for f in inquiry.flags if f != "needs_chair_check"]
        self.store.note(inquiry_id, "chair", "agent answer confirmed")
        return self.store.update_fields(inquiry_id, flags=flags)

    def close(self, inquiry_id: int) -> Inquiry:
        return self.store.transition(inquiry_id, S.CLOSED, actor="chair",
                                     detail="closed by chair")

    # -------------------------------------------------------------- insight
    def knowledge_gaps(self) -> list[Inquiry]:
        """Questions the knowledge base could not answer (FR-16, US-12)."""
        return [i for i in self.store.all() if "knowledge_gap" in i.flags]

    def frequent_questions(self, min_count: int = 2) -> list[dict]:
        """Group similar questions (FR-17, US-13)."""
        groups: list[dict] = []
        for inquiry in self.store.all():
            for g in groups:
                if jaccard(inquiry.question, g["question"]) >= self.config.similar_question_threshold:
                    g["count"] += 1
                    g["inquiry_ids"].append(inquiry.id)
                    break
            else:
                groups.append({"question": inquiry.question, "count": 1,
                               "category": inquiry.category,
                               "inquiry_ids": [inquiry.id]})
        groups = [g for g in groups if g["count"] >= min_count]
        return sorted(groups, key=lambda g: -g["count"])

    def stats(self) -> dict:
        """Numbers for the dashboard (FR-18, US-14)."""
        inquiries = self.store.all()
        by_status = Counter(i.status.value for i in inquiries)
        by_action = Counter(i.action for i in inquiries)
        by_category = Counter(i.category or "غير مصنف" for i in inquiries)
        escalated = [i for i in inquiries if i.escalation_reason]
        chair_times = []
        for i in inquiries:
            if not i.chair_answer:
                continue
            events = self.store.events(i.id)
            sent = next((e["created_at"] for e in events
                         if e["to_status"] == S.UNDER_REVIEW.value), None)
            done = next((e["created_at"] for e in reversed(events)
                         if e["actor"] == "chair" and e["to_status"] == S.ANSWERED.value), None)
            if sent and done:
                delta = datetime.fromisoformat(done) - datetime.fromisoformat(sent)
                chair_times.append(delta.total_seconds() / 3600)
        total = len(inquiries)
        auto = by_action.get("answer", 0) + by_action.get("answer_with_caveat", 0)
        return {
            "total_inquiries": total,
            "by_status": dict(by_status),
            "by_action": dict(by_action),
            "by_category": dict(by_category),
            "escalated": len(escalated),
            "auto_answer_rate": round(auto / total, 3) if total else 0.0,
            "knowledge_gaps": len(self.knowledge_gaps()),
            "avg_chair_response_hours": round(mean(chair_times), 2) if chair_times else None,
        }
