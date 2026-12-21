"""Tests for Part 4 (run from the agent folder: python -m unittest -v)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentic import (AccessDenied, AcademicAgent, Action, AgentConfig, ChairService,
                     GeneratedAnswer, InquiryStatus as S, InquiryStore, Intent,
                     InvalidTransition, QueryAnalysis, RetrievedChunk)
from agentic.baselines import ExtractiveGenerator, KeywordAnalyzer, KeywordRetriever
from agentic.text import coverage, normalize

CHUNKS = [
    {"chunk_id": "M:TR#0", "document_title": "تعليمات التدريب الميداني",
     "category": "field_training", "verification_status": "Verified",
     "text": "مدة التدريب الميداني 40 يوم عمل، ويقدم الطالب أربعة تقارير خلال فترة التدريب."},
    {"chunk_id": "M:TR#1", "document_title": "نموذج تقييم التدريب",
     "category": "field_training", "verification_status": "Conflicting",
     "text": "يسلم الطالب ستة ملفات في نهاية التدريب الميداني مختومة من جهة التدريب."},
    {"chunk_id": "S:SP#0", "document_title": "الخطة الدراسية",
     "category": "study_plans", "verification_status": "Verified",
     "text": "مشروع تخرج 1 رقمه 908497 وله ساعة معتمدة واحدة ومتطلبه السابق إتمام 90 ساعة معتمدة وموافقة القسم."},
]


class FakeGenerator:
    """Controllable Part 3: answers from the first chunk, or abstains."""

    def __init__(self, abstain=False, cite_unknown=False):
        self.abstain, self.cite_unknown = abstain, cite_unknown

    def generate(self, question, chunks):
        if self.abstain or not chunks:
            return GeneratedAnswer("", abstained=True)
        cid = "not-retrieved" if self.cite_unknown else chunks[0].chunk_id
        return GeneratedAnswer(chunks[0].text, citations=[cid])


def make_agent(generator=None, chunks=CHUNKS, config=None):
    store = InquiryStore()
    config = config or AgentConfig()
    agent = AcademicAgent(KeywordAnalyzer(config), KeywordRetriever(chunks),
                          generator or FakeGenerator(), store, config)
    return agent, ChairService(store, config), store


class RoutingTests(unittest.TestCase):
    def test_greeting_creates_no_inquiry(self):
        agent, _, store = make_agent()
        r = agent.handle("s1", "مرحبا")
        self.assertEqual(r.action, Action.SMALL_TALK)
        self.assertEqual(store.all(), [])

    def test_greeting_with_question_is_a_question(self):
        agent, _, _ = make_agent()
        r = agent.handle("s1", "مرحبا، كم مدة التدريب الميداني؟")
        self.assertEqual(r.action, Action.ANSWER)

    def test_verified_answer(self):
        agent, _, _ = make_agent()
        r = agent.handle("s1", "كم مدة التدريب الميداني؟")
        self.assertEqual(r.action, Action.ANSWER)
        self.assertEqual(r.status, S.ANSWERED)
        self.assertEqual(r.citations[0].chunk_id, "M:TR#0")

    def test_conflicting_source_gets_caveat_and_chair_check(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", "كم ملف بسلم بنهاية التدريب الميداني؟")
        self.assertEqual(r.action, Action.ANSWER_WITH_CAVEAT)
        self.assertIn("متعارضة", r.message)
        self.assertIn("needs_chair_check", r.flags)
        self.assertEqual([i.id for i in chair.answers_to_check()], [r.inquiry_id])

    def test_personal_request_is_escalated(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", "بدي استثناء من شرط ال90 ساعة عشان ظرف خاص")
        self.assertEqual(r.action, Action.ESCALATE)
        self.assertEqual(r.status, S.UNDER_REVIEW)
        self.assertIn("human_decision", r.flags)
        self.assertEqual(len(chair.review_queue()), 1)

    def test_question_about_the_chair_is_not_escalated(self):
        agent, _, _ = make_agent(chunks=CHUNKS + [{
            "chunk_id": "W:HEAD#0", "document_title": "رئيسة القسم",
            "category": "department_information", "verification_status": "Verified",
            "text": "رئيسة قسم علم البيانات والذكاء الاصطناعي هي الدكتورة فلانة."}])
        r = agent.handle("s1", "مين رئيسة القسم؟")
        self.assertEqual(r.action, Action.ANSWER)

    def test_missing_information_is_a_knowledge_gap(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", "متى بتنزل علامات مشروع التخرج على البوابة؟")
        self.assertEqual(r.action, Action.ESCALATE)
        self.assertIn("knowledge_gap", r.flags)
        self.assertEqual(len(chair.knowledge_gaps()), 1)

    def test_generator_abstains_then_escalate(self):
        agent, _, _ = make_agent(FakeGenerator(abstain=True))
        r = agent.handle("s1", "كم مدة التدريب الميداني؟")
        self.assertEqual(r.action, Action.ESCALATE)
        self.assertIn("ungrounded", r.flags)

    def test_citation_not_retrieved_is_rejected(self):
        agent, _, _ = make_agent(FakeGenerator(cite_unknown=True))
        r = agent.handle("s1", "كم مدة التدريب الميداني؟")
        self.assertEqual(r.action, Action.ESCALATE)

    def test_out_of_scope_is_declined_and_closed(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", "شو سعر الدولار اليوم")
        self.assertEqual(r.action, Action.DECLINE)
        self.assertEqual(r.status, S.CLOSED)
        self.assertEqual(chair.review_queue(), [])


class ClarificationTests(unittest.TestCase):
    def test_clarify_then_continue_same_inquiry(self):
        agent, _, store = make_agent()
        first = agent.handle("s1", "تدريب")
        self.assertEqual(first.action, Action.CLARIFY)
        self.assertEqual(first.status, S.NEW)
        second = agent.handle("s1", "كم مدته الميداني؟")
        self.assertEqual(second.inquiry_id, first.inquiry_id)
        self.assertEqual(len(store.all()), 1)

    def test_clarify_only_once_then_escalate(self):
        agent, _, _ = make_agent()
        agent.handle("s1", "تدريب")
        r = agent.handle("s1", "اه")
        self.assertIn(r.action, {Action.ESCALATE, Action.ANSWER, Action.ANSWER_WITH_CAVEAT})
        self.assertNotEqual(r.action, Action.CLARIFY)


class RefinementTests(unittest.TestCase):
    def test_category_filter_is_tried_when_evidence_is_weak(self):
        config = AgentConfig(min_coverage=0.99)
        agent, _, _ = make_agent(config=config)
        r = agent.handle("s1", "شو متطلبات التدريب الميداني بالخطة؟")
        strategies = [t.detail for t in r.trace if t.step == "retrieve"]
        self.assertEqual(strategies[0], "original")
        self.assertIn("category_filter", strategies)
        self.assertLessEqual(len(strategies), 1 + config.max_refinements)


class StatusAndPrivacyTests(unittest.TestCase):
    def test_transitions_are_enforced(self):
        store = InquiryStore()
        i = store.create("s1", "سؤال", category=None, action="x")
        store.transition(i.id, S.CLOSED, actor="agent")
        with self.assertRaises(InvalidTransition):
            store.transition(i.id, S.ANSWERED, actor="agent")

    def test_student_cannot_see_others_inquiries(self):
        agent, _, store = make_agent()
        r = agent.handle("s1", "بدي استثناء عشان ظرف خاص")
        with self.assertRaises(AccessDenied):
            store.get_for_student(r.inquiry_id, "s2")
        with self.assertRaises(AccessDenied):
            agent.not_helpful("s2", r.inquiry_id)

    def test_status_report_only_shows_own_inquiries(self):
        agent, _, _ = make_agent()
        agent.handle("s1", "بدي استثناء عشان ظرف خاص")
        agent.handle("s2", "كم مدة التدريب الميداني؟")
        r = agent.handle("s1", "شو صار بطلبي؟")
        self.assertEqual(r.action, Action.STATUS_REPORT)
        self.assertIn("استثناء", r.message)
        self.assertNotIn("مدة التدريب", r.message)

    def test_chair_reply_reaches_student(self):
        agent, chair, store = make_agent()
        r = agent.handle("s1", "بدي استثناء عشان ظرف خاص")
        chair.reply(r.inquiry_id, "تمت الموافقة بشرط تقديم الأوراق.")
        self.assertEqual(store.get(r.inquiry_id).status, S.ANSWERED)
        report = agent.handle("s1", "شو صار بطلبي؟")
        self.assertIn("تمت الموافقة", report.message)
        events = [e["to_status"] for e in store.events(r.inquiry_id)]
        self.assertEqual(events, ["new", "under_review", "answered"])

    def test_not_helpful_reopens_answered_inquiry(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", "كم مدة التدريب الميداني؟")
        again = agent.not_helpful("s1", r.inquiry_id, "بدي أعرف إذا بتشمل السبت")
        self.assertEqual(again.status, S.UNDER_REVIEW)
        self.assertIn("reopened", again.flags)
        self.assertEqual(len(chair.review_queue()), 1)

    def test_overdue_follow_up(self):
        agent, chair, store = make_agent(config=AgentConfig(review_sla_hours=48))
        r = agent.handle("s1", "بدي استثناء عشان ظرف خاص")
        later = datetime.now(timezone.utc) + timedelta(hours=49)
        self.assertEqual([i.id for i in chair.overdue(now=later)], [r.inquiry_id])
        self.assertEqual(chair.overdue(), [])


class DashboardTests(unittest.TestCase):
    def test_frequent_questions_and_stats(self):
        agent, chair, _ = make_agent()
        for s in ("s1", "s2", "s3"):
            agent.handle(s, "كم مدة التدريب الميداني؟")
        agent.handle("s4", "بدي استثناء عشان ظرف خاص")
        groups = chair.frequent_questions()
        self.assertEqual(groups[0]["count"], 3)
        stats = chair.stats()
        self.assertEqual(stats["total_inquiries"], 4)
        self.assertEqual(stats["escalated"], 1)
        self.assertEqual(stats["auto_answer_rate"], 0.75)


class LearningTests(unittest.TestCase):
    """The chair answers a new question once; later students get it directly."""

    GAP = "متى بتنزل علامات مشروع التخرج على البوابة؟"
    ANSWER = "بتنزل بعد اعتماد لجنة المناقشة، عادة خلال أسبوع."

    def test_chair_answer_is_reused_for_next_student(self):
        agent, chair, _ = make_agent()
        first = agent.handle("s1", self.GAP)
        self.assertIn("knowledge_gap", first.flags)
        chair.reply(first.inquiry_id, self.ANSWER)
        self.assertEqual(len(chair.learned_answers()), 1)

        later = agent.handle("s2", "امتى بتنزل علامات المشروع عالبوابة؟")
        self.assertEqual(later.action, Action.ANSWER)
        self.assertIn("learned_answer", later.flags)
        self.assertIn(self.ANSWER, later.message)
        self.assertEqual(chair.review_queue(), [])
        self.assertEqual(chair.learned_answers()[0]["times_used"], 1)

    def test_different_question_is_not_matched(self):
        agent, chair, _ = make_agent()
        first = agent.handle("s1", self.GAP)
        chair.reply(first.inquiry_id, self.ANSWER)
        other = agent.handle("s2", "كيف بتنحسب علامات مشروع التخرج؟")
        self.assertNotIn("learned_answer", other.flags)

    def test_same_open_question_is_linked_not_duplicated(self):
        agent, chair, store = make_agent()
        first = agent.handle("s1", self.GAP)
        second = agent.handle("s2", "امتى بتنزل علامات المشروع عالبوابة؟")
        self.assertIn("duplicate", second.flags)
        self.assertEqual([i.id for i in chair.review_queue()], [first.inquiry_id])
        self.assertEqual(chair.linked_students(first.inquiry_id), ["s2"])
        chair.reply(first.inquiry_id, self.ANSWER)
        self.assertEqual(store.get(second.inquiry_id).status, S.ANSWERED)
        self.assertEqual(store.get(second.inquiry_id).chair_answer, self.ANSWER)

    def test_personal_decision_is_not_learned(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", "بدي استثناء من شرط ال90 ساعة عشان ظرف خاص")
        chair.reply(r.inquiry_id, "تمت الموافقة على طلبك.")
        self.assertEqual(chair.learned_answers(), [])
        again = agent.handle("s2", "بدي استثناء من شرط ال90 ساعة عشان ظرف خاص")
        self.assertEqual(again.action, Action.ESCALATE)

    def test_chair_can_force_or_skip_learning(self):
        agent, chair, _ = make_agent()
        r = agent.handle("s1", self.GAP)
        chair.reply(r.inquiry_id, self.ANSWER, add_to_knowledge=False)
        self.assertEqual(chair.learned_answers(), [])

    def test_chair_manages_knowledge(self):
        agent, chair, _ = make_agent()
        entry = chair.add_knowledge("هل في تدريب عن بعد؟", "لا، التدريب حضوري فقط.",
                                    category="field_training")
        r = agent.handle("s1", "هل في تدريب عن بعد اونلاين؟")
        self.assertIn("حضوري", r.message)
        chair.edit_knowledge(entry["id"], "نعم بموافقة القسم.")
        self.assertIn("بموافقة", agent.handle("s2", "هل في تدريب عن بعد؟").message)
        chair.remove_knowledge(entry["id"])
        self.assertNotIn("learned_answer", agent.handle("s3", "هل في تدريب عن بعد؟").flags)

    def test_export_in_chunks_format(self):
        import json, tempfile
        _, chair, _ = make_agent()
        chair.add_knowledge(self.GAP, self.ANSWER, category="graduation_projects")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "learned_chunks.jsonl"
            self.assertEqual(chair.export_knowledge(path), 1)
            chunk = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(chunk["chunk_id"], "learned:LA-001#000")
        self.assertEqual(chunk["verification_status"], "Verified")
        self.assertIn(self.ANSWER, chunk["text"])
        # Part 2 can load it like any other chunk
        hits = KeywordRetriever([chunk]).search("علامات مشروع التخرج البوابة")
        self.assertEqual(hits[0].chunk_id, chunk["chunk_id"])

    def test_learning_survives_restart(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            db = str(Path(d) / "inq.db")
            store = InquiryStore(db)
            agent = AcademicAgent(KeywordAnalyzer(), KeywordRetriever(CHUNKS),
                                  FakeGenerator(), store)
            r = agent.handle("s1", self.GAP)
            ChairService(store).reply(r.inquiry_id, self.ANSWER)
            store.conn.close()
            store2 = InquiryStore(db)
            agent2 = AcademicAgent(KeywordAnalyzer(), KeywordRetriever(CHUNKS),
                                   FakeGenerator(), store2)
            self.assertIn("learned_answer", agent2.handle("s2", self.GAP).flags)
            store2.conn.close()


class ContractTests(unittest.TestCase):
    """Any Part 1/2/3 component that follows interfaces.py plugs in."""

    def test_custom_components(self):
        class MyAnalyzer:
            def analyze(self, text):
                return QueryAnalysis(text, Intent.ACADEMIC_QUESTION, category="x")

        class MyRetriever:
            def search(self, query, top_k=5, filters=None):
                return [RetrievedChunk("c1", "مدة التدريب الميداني 40 يوم عمل", 12.5,
                                       "تعليمات", "x", "Verified")]

        agent = AcademicAgent(MyAnalyzer(), MyRetriever(), FakeGenerator())
        r = agent.handle("s1", "كم مدة التدريب الميداني؟")
        self.assertEqual(r.action, Action.ANSWER)


class TextTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("إِدارةُ الأنظمــة"), "اداره الانظمه")

    def test_coverage(self):
        self.assertEqual(coverage("مدة التدريب", "مدة التدريب 40 يوم"), 1.0)
        self.assertEqual(coverage("مدة التدريب", "رسوم الساعة"), 0.0)


@unittest.skipUnless(
    (Path(__file__).resolve().parents[2] / "preprocessing/output/chunks.jsonl").exists(),
    "preprocessing output not available")
class RealKnowledgeBaseTests(unittest.TestCase):
    def test_end_to_end_on_chunks_jsonl(self):
        path = Path(__file__).resolve().parents[2] / "preprocessing/output/chunks.jsonl"
        agent = AcademicAgent(KeywordAnalyzer(), KeywordRetriever.from_jsonl(path),
                              ExtractiveGenerator())
        r = agent.handle("s1", "شو شروط جهة التدريب الميداني؟")
        self.assertIn(r.action, {Action.ANSWER, Action.ANSWER_WITH_CAVEAT})
        self.assertTrue(r.citations)


if __name__ == "__main__":
    unittest.main()
