"""The academic agent: decides what happens to every student message.

Workflow of one message:

    1. UNDERSTAND   Part 1 analyses the question (intent, category, entities)
    2. ROUTE        small talk / status check / out of scope / human request
                    / unclear question / knowledge-base question
    2b. LEARNED     has the chair already answered this question? reuse it
    3. RETRIEVE     Part 2 searches the knowledge base
    4. ASSESS       is the evidence enough? are the sources reliable?
    5. REFINE       if not enough: retry with a category filter, then with
                    the question expanded by its entities (max N times)
    6. GENERATE     Part 3 writes a grounded answer with citations
    7. VERIFY       did the generator abstain? did it cite real chunks?
    8. DECIDE       answer / answer with caveat / clarify / escalate
    9. RECORD       store the inquiry, its status and the trace

Every step is written to the response trace, so the decision can be
shown in the dashboard and explained in the report.
"""

from __future__ import annotations

from .config import AgentConfig
from .knowledge import LearnedKnowledge
from .interfaces import AnswerGenerator, QueryAnalyzer, Retriever
from .policies import (assess_evidence, caveat_message, needs_clarification,
                       needs_human, source_cautions)
from .schemas import (STATUS_LABELS_AR, Action, AgentResponse, Citation,
                      Intent, Inquiry, InquiryStatus, QueryAnalysis,
                      RetrievedChunk, TraceStep)
from .store import InquiryStore

MSG_GREETING = "أهلًا بك! أنا المساعد الأكاديمي لقسم علم البيانات والذكاء الاصطناعي. اكتب سؤالك وسأساعدك."
MSG_THANKS = "العفو! إذا عندك أي سؤال ثاني أنا جاهز."
MSG_OUT_OF_SCOPE = ("أستطيع المساعدة فقط في الأمور الأكاديمية الخاصة بقسم علم البيانات "
                    "والذكاء الاصطناعي، مثل التسجيل والخطة الدراسية والتدريب ومشاريع التخرج.")
MSG_CLARIFY = "ممكن توضّح سؤالك أكثر؟ مثلًا: عن أي مساق أو إجراء تسأل؟"
MSG_ESCALATED = ("حوّلت استفسارك إلى رئيسة القسم لأنه {reason}. رقم طلبك {id}، "
                 "وحالته الآن «قيد المراجعة». سيصلك الرد هنا في نفس المحادثة.")
MSG_NO_INQUIRIES = "ما عندك أي طلبات سابقة."
MSG_LEARNED_NOTE = "(هذه إجابة معتمدة من رئيسة القسم على سؤال مشابه سابق.)"
MSG_DUPLICATE = ("نفس هذا السؤال وصل لرئيسة القسم من طالب آخر وهو قيد المراجعة، "
                 "فربطت طلبك به (رقم طلبك {id}). أول ما ترد، يصلك الرد هنا مباشرة.")


class AcademicAgent:
    def __init__(self, analyzer: QueryAnalyzer, retriever: Retriever,
                 generator: AnswerGenerator, store: InquiryStore | None = None,
                 config: AgentConfig | None = None):
        self.analyzer = analyzer
        self.retriever = retriever
        self.generator = generator
        self.store = store or InquiryStore()
        self.config = config or AgentConfig()
        self.knowledge = LearnedKnowledge(self.store, self.config)

    # ================================================================ public
    def handle(self, student_id: str, text: str) -> AgentResponse:
        """Process one student message and return what to show them."""
        trace: list[TraceStep] = []

        # A reply to the agent's clarification question continues the
        # same inquiry instead of opening a new one.
        pending = self._awaiting_clarification(student_id)
        if pending:
            text = f"{pending.question} {text}"
            trace.append(TraceStep("continue", "رد على سؤال توضيحي سابق",
                                   {"inquiry_id": pending.id}))

        # 1. UNDERSTAND
        analysis = self.analyzer.analyze(text)
        trace.append(TraceStep("understand", "تحليل السؤال", {
            "intent": analysis.intent.value, "category": analysis.category,
            "entities": analysis.entities, "confidence": analysis.confidence}))

        # 2. ROUTE
        if analysis.intent is Intent.GREETING:
            return self._reply(Action.SMALL_TALK, MSG_GREETING, trace)
        if analysis.intent is Intent.THANKS:
            return self._reply(Action.SMALL_TALK, MSG_THANKS, trace)
        if analysis.intent is Intent.INQUIRY_STATUS:
            return self._status_report(student_id, trace)
        if analysis.intent is Intent.OUT_OF_SCOPE:
            trace.append(TraceStep("route", "خارج نطاق النظام"))
            return self._reply(Action.DECLINE, MSG_OUT_OF_SCOPE, trace)

        if pending:
            inquiry = self.store.update_fields(
                pending.id, question=text, category=analysis.category,
                action="processing")
        else:
            inquiry = self.store.create(student_id, text,
                                        category=analysis.category,
                                        action="processing")

        reason = needs_human(analysis, self.config)
        if reason:
            trace.append(TraceStep("route", "يحتاج تدخل بشري", {"reason": reason}))
            return self._escalate(inquiry, reason, trace, flags=["human_decision"])

        if needs_clarification(analysis, self.config):
            asked = inquiry.flags.count("clarify")
            if asked < self.config.max_clarifications:
                trace.append(TraceStep("route", "السؤال غير واضح، طلب توضيح"))
                self.store.update_fields(inquiry.id, action=Action.CLARIFY.value,
                                         flags=[*inquiry.flags, "clarify"])
                msg = analysis.clarification_question or MSG_CLARIFY
                return self._reply(Action.CLARIFY, msg, trace, inquiry.id,
                                   InquiryStatus.NEW)
            trace.append(TraceStep("route", "ما زال غير واضح بعد التوضيح"))
            return self._escalate(inquiry, "السؤال ما زال غير واضح بعد طلب التوضيح",
                                  trace, flags=["unclear"])

        # 2b. LEARNED: the chair already answered a similar question
        learned = self.knowledge.match(text)
        if learned:
            trace.append(TraceStep("learned", "سؤال مشابه أجابت عنه رئيسة القسم", {
                "learned_id": learned.entry["id"],
                "similar_question": learned.entry["question"],
                "similarity": learned.similarity}))
            return self._answer_from_learned(inquiry, learned, trace)
        trace.append(TraceStep("learned", "لا يوجد رد سابق مشابه"))

        # Same question already failed and is waiting for the chair: the
        # documents did not answer it then, so link instead of guessing.
        parent = self._open_duplicate(inquiry)
        if parent:
            trace.append(TraceStep("route", "نفس السؤال قيد المراجعة عند رئيسة القسم",
                                   {"linked_to": parent.id}))
            return self._escalate(inquiry, "المعلومة غير متوفرة في الوثائق المعتمدة",
                                  trace, flags=["knowledge_gap"])

        # 3-5. RETRIEVE, ASSESS, REFINE
        chunks, evidence = self._retrieve_with_refinement(analysis, trace)
        if (not evidence.sufficient and analysis.category is None
                and evidence.best_coverage < self.config.out_of_scope_coverage):
            # Nothing academic in the question and almost nothing in the
            # knowledge base: decline instead of bothering the chair.
            trace.append(TraceStep("decide", Action.DECLINE.value,
                                   {"reason": "probably out of scope"}))
            self.store.transition(inquiry.id, InquiryStatus.CLOSED, actor="agent",
                                  detail="out of scope", action=Action.DECLINE.value,
                                  flags=[*inquiry.flags, "out_of_scope"])
            return self._reply(Action.DECLINE, MSG_OUT_OF_SCOPE, trace,
                               inquiry.id, InquiryStatus.CLOSED)
        if not evidence.sufficient:
            return self._escalate(
                inquiry, "المعلومة غير متوفرة في الوثائق المعتمدة", trace,
                flags=["knowledge_gap"])

        # 6. GENERATE
        answer = self.generator.generate(text, chunks)
        trace.append(TraceStep("generate", "توليد الإجابة", {
            "abstained": answer.abstained, "citations": answer.citations}))

        # 7. VERIFY
        known = {c.chunk_id: c for c in chunks}
        used = [known[cid] for cid in answer.citations if cid in known]
        if answer.abstained or not answer.text.strip() or not used:
            why = ("المولّد لم يجد إجابة في المصادر" if answer.abstained
                   else "الإجابة غير مدعومة بمصادر مسترجعة")
            trace.append(TraceStep("verify", why))
            return self._escalate(inquiry, "المعلومة غير متوفرة في الوثائق المعتمدة",
                                  trace, flags=["knowledge_gap", "ungrounded"])
        trace.append(TraceStep("verify", "الإجابة مدعومة بمصادر",
                               {"used": [c.chunk_id for c in used]}))

        # 8. DECIDE
        cautions = source_cautions(used, self.config)
        message = answer.text.strip()
        action = Action.ANSWER
        if cautions:
            action = Action.ANSWER_WITH_CAVEAT
            message = f"{message}\n\n{caveat_message(cautions)}"
        trace.append(TraceStep("decide", action.value, {"cautions": cautions}))

        # 9. RECORD
        flags = [*cautions]
        if cautions:
            flags.append("needs_chair_check")   # shown to the chair for review
        updated = self.store.transition(
            inquiry.id, InquiryStatus.ANSWERED, actor="agent",
            detail=action.value, action=action.value, bot_answer=message,
            flags=list(dict.fromkeys([*inquiry.flags, *flags])))
        return AgentResponse(action, message, updated.id, updated.status,
                             citations=[self._citation(c) for c in used],
                             flags=updated.flags, trace=trace)

    def not_helpful(self, student_id: str, inquiry_id: int,
                    comment: str | None = None) -> AgentResponse:
        """Student says the agent's answer did not help: send it to the chair."""
        inquiry = self.store.get_for_student(inquiry_id, student_id)
        reason = "الطالب أفاد أن إجابة المساعد لم تكن كافية"
        if comment:
            reason += f": {comment}"
        trace = [TraceStep("feedback", "إعادة فتح الطلب", {"inquiry_id": inquiry_id})]
        return self._escalate(inquiry, reason, trace, flags=["reopened"])

    def close(self, student_id: str, inquiry_id: int) -> Inquiry:
        self.store.get_for_student(inquiry_id, student_id)
        return self.store.transition(inquiry_id, InquiryStatus.CLOSED,
                                     actor="student", detail="closed by student")

    # ================================================================ steps
    def _retrieve_with_refinement(self, analysis: QueryAnalysis,
                                  trace: list[TraceStep]):
        """Search; if the evidence is weak, change strategy and retry."""
        strategies = [("original", analysis.text, None)]
        if analysis.category:
            strategies.append(("category_filter", analysis.text,
                               {"category": analysis.category}))
        expansion = " ".join(str(v) for v in analysis.entities.values() if v)
        if expansion:
            strategies.append(("entity_expansion",
                               f"{analysis.text} {expansion}", None))
        strategies = strategies[: 1 + self.config.max_refinements]

        best_chunks: list[RetrievedChunk] = []
        best_evidence = None
        for name, query, filters in strategies:
            chunks = self.retriever.search(query, self.config.top_k, filters)
            evidence = assess_evidence(analysis.text, chunks, self.config)
            trace.append(TraceStep("retrieve", name, {
                "query": query, "filters": filters, "hits": len(chunks),
                "coverage": round(evidence.best_coverage, 2),
                "sufficient": evidence.sufficient,
                "top": [c.chunk_id for c in chunks[:3]]}))
            if best_evidence is None or evidence.best_coverage > best_evidence.best_coverage:
                best_chunks, best_evidence = chunks, evidence
            if evidence.sufficient:
                return chunks, evidence
        return best_chunks, best_evidence

    def _answer_from_learned(self, inquiry: Inquiry, learned,
                             trace: list[TraceStep]) -> AgentResponse:
        self.store.count_learned_use(learned.entry["id"])
        message = f"{learned.entry['answer']}\n\n{MSG_LEARNED_NOTE}"
        trace.append(TraceStep("decide", Action.ANSWER.value, {"source": "learned"}))
        updated = self.store.transition(
            inquiry.id, InquiryStatus.ANSWERED, actor="agent",
            detail=f"learned answer {learned.entry['id']}",
            action=Action.ANSWER.value, bot_answer=message,
            flags=list(dict.fromkeys([*inquiry.flags, "learned_answer"])))
        chunk = learned.as_chunk()
        return AgentResponse(Action.ANSWER, message, updated.id, updated.status,
                             citations=[self._citation(chunk)],
                             flags=updated.flags, trace=trace)

    def _open_duplicate(self, inquiry: Inquiry) -> Inquiry | None:
        """An earlier knowledge-gap inquiry with the same question, still open."""
        best, best_sim = None, 0.0
        for other in self.store.list_by_status(InquiryStatus.UNDER_REVIEW):
            if other.id == inquiry.id or other.parent_id or "knowledge_gap" not in other.flags:
                continue
            sim = self.config.question_similarity(inquiry.question, other.question)
            if sim > best_sim:
                best, best_sim = other, sim
        if best_sim >= self.config.duplicate_escalation_threshold:
            return best
        return None

    def _escalate(self, inquiry: Inquiry, reason: str, trace: list[TraceStep],
                  flags: list[str]) -> AgentResponse:
        if "knowledge_gap" in flags:
            parent = self._open_duplicate(inquiry)
            if parent:
                self.store.update_fields(inquiry.id, parent_id=parent.id)
                updated = self.store.transition(
                    inquiry.id, InquiryStatus.UNDER_REVIEW, actor="agent",
                    detail=f"linked to inquiry {parent.id}",
                    action=Action.ESCALATE.value, escalation_reason=reason,
                    flags=list(dict.fromkeys([*inquiry.flags, *flags, "duplicate"])))
                trace.append(TraceStep("decide", Action.ESCALATE.value, {
                    "reason": reason, "linked_to": parent.id}))
                return AgentResponse(Action.ESCALATE, MSG_DUPLICATE.format(id=updated.id),
                                     updated.id, updated.status, flags=updated.flags,
                                     trace=trace)
        updated = self.store.transition(
            inquiry.id, InquiryStatus.UNDER_REVIEW, actor="agent", detail=reason,
            action=Action.ESCALATE.value, escalation_reason=reason,
            flags=list(dict.fromkeys([*inquiry.flags, *flags])))
        trace.append(TraceStep("decide", Action.ESCALATE.value, {"reason": reason}))
        message = MSG_ESCALATED.format(reason=reason, id=updated.id)
        return AgentResponse(Action.ESCALATE, message, updated.id, updated.status,
                             flags=updated.flags, trace=trace)

    def _status_report(self, student_id: str, trace: list[TraceStep]) -> AgentResponse:
        hidden = {Action.CLARIFY.value, Action.DECLINE.value}
        inquiries = [i for i in self.store.list_for_student(student_id)
                     if i.action not in hidden][:5]
        trace.append(TraceStep("route", "استعلام عن حالة الطلبات",
                               {"count": len(inquiries)}))
        if not inquiries:
            return self._reply(Action.STATUS_REPORT, MSG_NO_INQUIRIES, trace)
        lines = ["حالة آخر طلباتك:"]
        for i in inquiries:
            line = f"• طلب رقم {i.id}: «{i.question[:60]}» — {STATUS_LABELS_AR[i.status]}"
            if i.chair_answer:
                line += f"\n  رد رئيسة القسم: {i.chair_answer}"
            lines.append(line)
        return self._reply(Action.STATUS_REPORT, "\n".join(lines), trace)

    # ================================================================ helpers
    def _awaiting_clarification(self, student_id: str) -> Inquiry | None:
        for inquiry in self.store.list_for_student(student_id):
            if (inquiry.status is InquiryStatus.NEW
                    and inquiry.action == Action.CLARIFY.value):
                return inquiry
        return None

    @staticmethod
    def _citation(c: RetrievedChunk) -> Citation:
        return Citation(c.chunk_id, c.document_title, c.verification_status,
                        c.source_url, c.last_updated)

    @staticmethod
    def _reply(action: Action, message: str, trace: list[TraceStep],
               inquiry_id: int | None = None,
               status: InquiryStatus | None = None) -> AgentResponse:
        return AgentResponse(action, message, inquiry_id, status, trace=trace)
