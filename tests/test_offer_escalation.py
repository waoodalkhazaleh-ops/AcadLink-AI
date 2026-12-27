"""بالموقع: بدل التحويل الفوري، المساعد بيقترح التحويل، والطالب بيراجع رسالته ويقرر."""
import pytest

from agent.orchestrator import Orchestrator
from app.server import create_app
from tests.conftest import TODAY, FakeModel, understood
from tests.test_app import ask, enter


def test_personal_request_is_offered_not_sent(store, searcher):
    o = Orchestrator(store, searcher, FakeModel(understood("", intent="personal")), TODAY, confirm_escalation=True)
    r = o.ask(store.mariam, "بدي تخلي الدكتورة تسجلي مادة البايثون")
    assert r.action == "offer" and r.request_id is None and store.queue() == []
    assert any(s.get("reason") == "personal" for s in r.steps)


@pytest.fixture
def web(store, searcher):
    model = FakeModel(*[understood("", intent="personal")] * 3)
    app = create_app(store, Orchestrator(store, searcher, model, TODAY, confirm_escalation=True))
    app.testing = True
    return app


def test_student_edits_and_sends_the_offer(web, store):
    c, _ = enter(web, "mariam", "secret-1")
    html = ask(c, "بدي استثناء من المتطلب").json["html"]
    assert 'class="entry is-offer"' in html and "أرسلها لرئيسة القسم" in html and store.queue() == []
    message = store.messages(store.mariam, 1)[0]["id"]
    r = c.post("/api/forward", json={"message": message, "text": "بدي استثناء من المتطلب السابق لمادة التعلم العميق"},
               headers={"X-CSRF": c.token}).json
    q = store.queue()
    assert r["request_id"] == q[0]["id"] and q[0]["reason"] == "personal" and "التعلم العميق" in q[0]["question"]
    assert store.messages(store.mariam, 1)[0]["action"] == "escalate"          # ما بتظهر أزرار الإرسال مرة ثانية


def test_declining_sends_nothing(web, store):
    c, _ = enter(web, "mariam", "secret-1")
    ask(c, "بدي استثناء من المتطلب")
    assert store.queue() == []
