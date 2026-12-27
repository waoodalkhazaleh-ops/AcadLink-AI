"""المنسّق: يشغّل الوكلاء بالترتيب ويقرر الخطوة التالية (مرجع الفريق، صفحة 11).

    سؤال ← الفهم ← رد محفوظ؟ ← البحث ← الجواب ← التحقق ← جواب مع المصدر
              │                    ↑        │ غير كافٍ        │ مرفوض
              │                    └────────┘ مرة واحدة       ↓
              │                                   التوجيه: من المسؤول؟
              │                                    │ القسم        │ جهة أخرى
              └── قرار شخصي ──────────────────→ التحويل       ندل الطالب عليها، بلا طلب
              تحية أو خارج النطاق ← رد مباشر       عطل Gemini ← اعتذار بلا تحويل

كود عادي بلا ذكاء اصطناعي: كل انتقال هنا سطر يمكن شرحه واختباره.
"""
from __future__ import annotations

import datetime as dt
import re
import logging
import time

from agent.escalation import Escalation
from agent.routing import CONTACTS, OWNER_NAMES, Directory, coordinator, owner_of
from agent.similarity import best_match
from agent.understanding import UnderstandingAgent
from database.store import Store
from llm.answer_agent import MARKER, AnswerAgent
from llm.gemini import connect, redact
from llm.verifier import verify
from retrieval.search import CHAIR_PREFIX, Searcher
from shared.contracts import TERM_ALL, Chunk, Result, Understanding

log = logging.getLogger(__name__)
APOLOGY = "تعذّر الوصول إلى خدمة صياغة الجواب الآن. لم نحوّل سؤالك إلى أحد. جرّب مرة أخرى بعد دقيقة."
UNKNOWN = ("لم أجد جواباً مؤكداً في الوثائق. جرّب صياغة أوضح، مثل اسم المادة أو الفصل. "
           "وإذا كان السؤال يخص القسم، حوّله بالزر أدناه.")


# اقتراح التحويل (confirm_escalation): الطالب بيشوف رسالته تحت، بيعدّلها إذا بده، وبيقرر يبعتها أو لا
OFFER = {
    "personal": "هذا طلب بيحتاج قرار من رئيسة القسم، وأنا ما بقدر أقرر فيه. إذا بدك، ببعتلها إياه.",
    "insufficient": "ما لقيت جواب هالسؤال بالوثائق المنشورة، وهو من شغل القسم. إذا بدك، ببعته لرئيسة القسم وبيوصلك ردها بصفحة طلباتي.",
    "unverified": "لقيت إشي قريب، بس ما قدرت أتأكد منه من المصدر، فما رح أعطيك جواب ممكن يكون غلط. إذا بدك، ببعت سؤالك لرئيسة القسم.",
}


class Orchestrator:
    def __init__(self, store: Store, searcher: Searcher | None = None, model=None, today: dt.date | None = None,
                 confirm_escalation: bool = False):
        self.store = store
        # True بالموقع: بدل ما نحوّل فوراً، بنقترح التحويل والطالب يراجع رسالته ويقرر (app/server.py → /api/forward)
        self.confirm_escalation = confirm_escalation
        self.searcher = searcher or Searcher(today=today)
        self.model = model
        self.fixed_today = today
        self.understanding = UnderstandingAgent(model)
        self.answering = AnswerAgent(model, self.searcher.index)
        self.escalation = Escalation(store)
        self.directory = Directory(self.searcher.chunks)

    def refresh_notes(self) -> int:
        """يدخّل معلومات رئيسة القسم (الفعّالة) بالبحث، ومعها نص الملف المرفق مقسّم لمقاطع.
        بتنادى عند التشغيل وبعد كل إضافة أو تعديل."""
        from app.file_text import parts
        extra = []
        today = self.fixed_today or dt.date.today()
        self._notes_day = today
        for n in self.store.notes(active_only=True, today=today):
            url = n["source_url"] or (f"/files/{n['file_id']}" if n.get("file_id") else None)
            pieces = ([n["text"]] if n["text"].strip() else []) + parts(n.get("file_text") or "")
            for k, piece in enumerate(pieces, 1):
                extra.append(Chunk(chunk_id=f"{CHAIR_PREFIX}{n['id']}-{k}", text=piece, title=n["title"],
                                   category=n["category"], term=TERM_ALL, source_url=url,
                                   collected_at=n["updated_at"][:10], reviewed=True))
        self.searcher.refresh(extra)
        self.answering.index = self.searcher.index
        return len(extra)

    @classmethod
    def from_env(cls, store: Store) -> "Orchestrator":
        return cls(store, model=connect(), confirm_escalation=True)

    def ask(self, user_id: int, question: str) -> Result:
        """نقطة الدخول الوحيدة. لا ترفع استثناء: أي خطأ غير متوقع يصبح اعتذاراً مسجّلاً."""
        steps: list[dict] = []
        started = time.perf_counter()
        if getattr(self, "_notes_day", None) not in (None, self.fixed_today or dt.date.today()):
            self.refresh_notes()          # يوم جديد: المعلومات اللي انتهى تاريخها بتطلع من البحث
        history = self.store.recent_questions(user_id)
        self.store.add_message(user_id, "student", question)
        try:
            result = self._run(user_id, question, history, steps)
        except Exception:
            log.exception("خطأ غير متوقع أثناء الإجابة")
            steps.append({"name": "المنسّق", "note": "خطأ غير متوقع، سُجّل للفريق"})
            result = Result("error", APOLOGY)
        result.steps = steps
        self.store.add_message(user_id, "assistant", result.message, action=result.action, sources=result.sources,
                               steps=steps, request_id=result.request_id)
        log.info("action=%s steps=%d ms=%d", result.action, len(steps), (time.perf_counter() - started) * 1000)
        return result

    # ------------------------------------------------------------ القرار
    def _run(self, user_id: int, question: str, history: list[str], steps: list[dict]) -> Result:
        today = self.fixed_today or dt.date.today()
        name = (self.store.user(user_id) or {}).get("name", "")
        private = (name, *name.split())
        safe = redact(question, private)

        people = self.directory.asked_for(question)
        if len(people) > 1:
            names = "\n".join(f"- {name}" for name, _ in people[:8])
            steps.append({"name": "وكيل الفهم", "note": "الاسم مشترك بين أكثر من مدرّس"})
            return Result("reply", f"يوجد أكثر من مدرّس بهذا الاسم. أعد السؤال بالاسم الكامل:\n{names}")
        if people:
            person = people[0]
            steps.append({"name": "وكيل الفهم", "note": f"يريد الوصول إلى {person[0]}"})
            text, used = self.directory.card(*person, question, today)
            steps.append({"name": "دليل المدرّسين", "note": "وسائل التواصل والمحاضرات المنشورة"})
            return self._answer(text, used)

        u = self.understanding.run(safe, [redact(h, private) for h in history])
        steps.append({"name": "وكيل الفهم", "note": {
            "academic": f"سؤال أكاديمي. صياغة البحث: {u.search_query}", "greeting": "تحية", "personal": "يحتاج قراراً",
            "out_of_scope": "خارج النطاق"}[u.intent]})

        if u.intent in ("greeting", "out_of_scope"):
            return Result("reply", u.reply)
        if u.intent == "personal":
            # قرار شخصي بس عند جهة ثانية بالجامعة (سكن، منح، مواصلات...): ما إله دخل برئيسة القسم
            if owner_of(question) == "university":
                return self._route(user_id, question, "university", "personal", steps)
            return self._escalate(user_id, question, "personal", steps)
        # كلمة وحدة بدون سياق (بالقواعد): بنسأل الطالب يوضّح. مع Gemini وكيل الفهم بيوسّع السؤال لحاله
        if self.model is None and not history and len(re.findall(r"\w+", question)) == 1:
            steps.append({"name": "وكيل الفهم", "note": "السؤال كلمة وحدة، طلبنا توضيح"})
            return Result("reply", f"شو بدك تعرف عن \"{question.strip(' ؟?')}\" بالزبط؟ "
                                   "مثلاً: الشروط، أو المواعيد، أو المتطلبات، أو مين المسؤول.")

        replies = self.store.public_replies(today)
        saved = best_match(question, replies) or best_match(u.search_query, replies)
        steps.append({"name": "الردود المحفوظة", "note": "وُجد رد لرئيسة القسم" if saved else "لا يوجد رد مشابه"})
        if saved:
            return Result("answer", f"{saved['text']} [1]", [{
                "n": 1, "title": "رد رئيسة القسم", "url": None,
                "excerpt": f"عن السؤال: {saved['question']}", "date": saved["created_at"][:10]}])

        if u.parts:
            return self._parts(user_id, question, u, today, steps)
        wording = safe if not history else u.search_query
        state, text, chunks = self._solve(safe, wording, u.search_query, u.broader_query or question, u.category, today, steps)
        if state == "error":
            return Result("error", APOLOGY)
        if state == "answered":
            return self._answer(text, chunks)
        return self._route(user_id, question, u.owner, state, steps)

    def _solve(self, first: str, second: str, query: str, broader: str, category: str | None, today: dt.date,
               steps: list[dict]) -> tuple[str, str, list[Chunk]]:
        """بحث ← جواب ← تحقق، وبحث ثانٍ مرة واحدة. الحالة: answered / insufficient / unverified / error."""
        for attempt, q in enumerate((query, broader), 1):
            chunks = self.searcher.search(q, category=category if attempt == 1 else None)
            steps.append({"name": "البحث" if attempt == 1 else "إعادة البحث بصياغة أوسع",
                          "note": "؛ ".join(c.title for c in chunks[:3]) or "لا نتائج"})
            answer = self.answering.run(first if attempt == 1 else second, chunks, today)
            if answer.status == "error":
                steps.append({"name": "وكيل الجواب", "note": f"تعطل Gemini ({answer.error})"})
                return "error", "", []
            steps.append({"name": "وكيل الجواب", "note": "المقاطع كافية" if answer.status == "answered" else "المقاطع غير كافية"})
            if answer.status == "answered":
                verdict = verify(answer, chunks, today)
                steps.append({"name": "التحقق", "note": "المصادر والأرقام مطابقة" if verdict.accepted
                              else "مرفوض: " + "؛ ".join(verdict.reasons)})
                return ("answered", answer.answer, chunks) if verdict.accepted else ("unverified", "", [])
        return "insufficient", "", []

    def _parts(self, user_id: int, question: str, u: Understanding, today: dt.date, steps: list[dict]) -> Result:
        """سؤال مركّب: نجيب عمّا وجدناه، ونقول بوضوح ما لم نجده ومن المسؤول عنه."""
        texts, used, missing = [], [], []
        for part in u.parts:
            steps.append({"name": "جزء من السؤال", "note": part})
            state, text, chunks = self._solve(part, part, part, part, u.category, today, steps)
            if state == "error":
                return Result("error", APOLOGY)
            if state == "answered":
                shift = len(used)
                texts.append(MARKER.sub(lambda m: f"[{int(m[1]) + shift}]", text))
                used += chunks
            else:
                missing.append(part)
        if not texts:
            return self._route(user_id, question, u.owner, "insufficient", steps)
        result = self._answer("\n\n".join(texts), used)
        for part in missing:
            result.message += f"\n\nلم أجد في الوثائق جواب: {part}"
            owner = owner_of(part)
            if owner in CONTACTS:
                n = len(result.sources) + 1
                result.message += "\n" + self._contact(owner, n)
                result.sources.append(self._contact_source(owner, n))
        return result

    # ------------------------------------------------------------ لم نجد الجواب
    def _route(self, user_id: int, question: str, owner: str, reason: str, steps: list[dict]) -> Result:
        steps.append({"name": "التوجيه", "note": f"الجهة المسؤولة عن الجواب: {OWNER_NAMES[owner]}"})
        if owner == "department":
            result = self._escalate(user_id, question, reason, steps)
            hint = coordinator(question, self.searcher.chunks)
            if hint:
                result.message += f"\n\nيمكنك أيضاً سؤال {hint}"
            return result
        if owner == "unknown":
            return Result("reply", UNKNOWN)
        return Result("reply", f"لم أجد الجواب في الوثائق المتوفرة لدي، وهذا ليس من عمل القسم، فلم أحوّله. "
                               f"{self._contact(owner, 1)}", [self._contact_source(owner, 1)])

    @staticmethod
    def _contact(owner: str, n: int) -> str:
        c = CONTACTS[owner]
        return f"اسأل {c['name']}: {c['email']}، هاتف {c['phone']} [{n}]"

    @staticmethod
    def _contact_source(owner: str, n: int) -> dict:
        c = CONTACTS[owner]
        return {"n": n, "title": f"اتصل بنا — {c['name']}", "url": c["url"], "date": c["checked"],
                "excerpt": f"{c['email']}\n{c['phone']}"}

    def _escalate(self, user_id: int, question: str, reason: str, steps: list[dict]) -> Result:
        if self.confirm_escalation:
            known = self.escalation.existing(user_id, question, reason)
            if known:
                steps.append({"name": "التحويل", "note": f"السؤال موجود من قبل بطلب رقم {known[0]}"})
                return Result("escalate", known[1], request_id=known[0])
            steps.append({"name": "التحويل", "note": "اقترحت التحويل لرئيسة القسم، والقرار للطالب", "reason": reason})
            return Result("offer", OFFER.get(reason, OFFER["insufficient"]))
        request_id, message = self.escalation.run(user_id, question, reason)
        steps.append({"name": "التحويل", "note": f"طلب رقم {request_id} عند رئيسة القسم"})
        return Result("escalate", message, request_id=request_id)

    @staticmethod
    def _answer(text: str, chunks: list[Chunk]) -> Result:
        """يعيد ترقيم المصادر حسب ظهورها، ويرسل المستعمل منها فقط."""
        order = list(dict.fromkeys(int(n) for n in MARKER.findall(text)))
        renumber = {old: new for new, old in enumerate(order, 1)}
        text = MARKER.sub(lambda m: f"[{renumber[int(m[1])]}]", text)
        sources = [{"n": renumber[i], "title": chunks[i - 1].title, "url": chunks[i - 1].source_url,
                    "excerpt": chunks[i - 1].text[:700], "date": chunks[i - 1].collected_at} for i in order]
        return Result("answer", text, sources)
