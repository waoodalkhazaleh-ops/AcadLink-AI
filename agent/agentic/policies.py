"""Decision rules of the agent.

All rules are explicit and deterministic so every decision can be
explained in the trace and tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import AgentConfig
from .schemas import QueryAnalysis, RetrievedChunk
from .text import content_terms, contains_any, coverage


# ------------------------------------------------------------------ routing
def needs_human(analysis: QueryAnalysis, config: AgentConfig) -> str | None:
    """Return the reason a human decision is needed, or None (FR-07)."""
    from .schemas import Intent
    if analysis.intent is Intent.HUMAN_REQUEST:
        return "طلب يحتاج قرارًا أو تدخلًا من رئيسة القسم"
    phrase = contains_any(analysis.text, config.human_phrases)
    if phrase:
        return f"السؤال يتضمن طلبًا شخصيًا ({phrase})"
    return None


def needs_clarification(analysis: QueryAnalysis, config: AgentConfig) -> bool:
    if analysis.needs_clarification:
        return True
    return len(content_terms(analysis.text)) < config.min_question_terms


# ------------------------------------------------------------------ evidence
@dataclass
class Evidence:
    sufficient: bool
    best_coverage: float
    best_score: float
    caution: list[str] = field(default_factory=list)   # flags for caveats
    reason: str = ""


def assess_evidence(question: str, chunks: list[RetrievedChunk],
                    config: AgentConfig) -> Evidence:
    """Decide whether the retrieved chunks can support an answer (FR-05)."""
    if not chunks:
        return Evidence(False, 0.0, 0.0, reason="لم تُسترجع أي معلومات")

    best_cov = max(coverage(question, c.text + " " + c.document_title)
                   for c in chunks)
    best_score = max(c.score for c in chunks)
    sufficient = best_cov >= config.min_coverage and best_score >= config.min_score
    reason = (f"أفضل تغطية لكلمات السؤال {best_cov:.0%}"
              f" (الحد الأدنى {config.min_coverage:.0%})")
    return Evidence(sufficient, best_cov, best_score,
                    caution=source_cautions(chunks, config), reason=reason)


def source_cautions(chunks: list[RetrievedChunk], config: AgentConfig) -> list[str]:
    """Flags about the reliability of the sources used (FR-06)."""
    flags = []
    statuses = {c.verification_status for c in chunks}
    for status in config.caution_statuses:
        if status in statuses:
            flags.append(f"source_{status.lower()}")
    if any(c.needs_review for c in chunks):
        flags.append("source_needs_review")
    return flags


CAVEAT_TEXT = {
    "source_conflicting": "بعض المصادر المستخدمة فيها معلومات متعارضة مع وثائق أخرى",
    "source_pending": "بعض المصادر المستخدمة لم يُتحقق منها رسميًا بعد",
    "source_outdated": "بعض المصادر المستخدمة قديمة وقد تكون استُبدلت",
    "source_needs_review": "بعض النصوص المستخدمة مستخرجة آليًا وتحتاج مراجعة",
}


def caveat_message(flags: list[str]) -> str:
    parts = [CAVEAT_TEXT[f] for f in flags if f in CAVEAT_TEXT]
    if not parts:
        return ""
    return ("⚠️ تنبيه: " + "، و".join(parts)
            + ". يُفضّل التأكد من رئيسة القسم قبل الاعتماد عليها.")
