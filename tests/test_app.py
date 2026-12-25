import re

import pytest

from agent.orchestrator import Orchestrator
from app.server import create_app
from tests.conftest import TODAY


@pytest.fixture
def web(store, searcher):
    app = create_app(store, Orchestrator(store, searcher, None, TODAY))
    app.testing = True
    return app


def enter(app, username, password):
    c = app.test_client()
    c.token = re.search(r'name="csrf" value="([^"]+)"', c.get("/login").text)[1]
    r = c.post("/login", data={"csrf": c.token, "username": username, "password": password})
    page = c.get("/", follow_redirects=True).text
    c.token = re.search(r'name="csrf" value="([^"]+)"', page)[1]
    return c, r


def ask(c, q):
    return c.post("/api/ask", json={"question": q}, headers={"X-CSRF": c.token})


def test_every_sample_question_on_the_first_screen_has_an_answer(web):
    c, _ = enter(web, "mariam", "secret-1")
    samples = re.findall(r'data-ask="([^"]+)"', c.get("/ask").text)
    assert len(samples) == 6
    for q in samples:
        assert 'class="entry is-answer"' in ask(c, q).json["html"], q


def test_pages_need_login_and_the_right_role(web):
    assert web.test_client().get("/ask").status_code == 302
    student, _ = enter(web, "mariam", "secret-1")
    assert student.get("/desk").status_code == 403 and student.get("/desk/replies").status_code == 403
    chair, _ = enter(web, "chair", "secret-3")
    assert chair.get("/ask").status_code == 403 and chair.get("/desk").status_code == 200


def test_wrong_password_then_lock(web):
    for _ in range(6):
        assert enter_fail(web).status_code == 401
    assert "محاولات كثيرة" in enter_fail(web).text


def enter_fail(app):
    c = app.test_client()
    token = re.search(r'name="csrf" value="([^"]+)"', c.get("/login").text)[1]
    return c.post("/login", data={"csrf": token, "username": "mariam", "password": "no"})


def test_post_without_csrf_is_refused(web):
    c, _ = enter(web, "mariam", "secret-1")
    assert c.post("/api/ask", json={"question": "متى السحب والإضافة؟"}).status_code == 400


def test_full_circle_question_reply_and_reuse(web):
    student, _ = enter(web, "mariam", "secret-1")
    assert "is-escalate" in ask(student, "في ورشة بايثون للقسم هالشهر؟").json["html"]
    chair, _ = enter(web, "chair", "secret-3")
    assert "ورشة بايثون" in chair.get("/desk").text
    r = chair.post("/desk/1", data={"csrf": chair.token, "text": "نعم، يوم الثلاثاء.", "scope": "public",
                                    "expires_on": "2099-01-01"}, follow_redirects=True)
    assert "وحُفظ للأسئلة المشابهة" in r.text
    assert "نعم، يوم الثلاثاء." in student.get("/requests").text
    other, _ = enter(web, "hala", "secret-2")
    assert "نعم، يوم الثلاثاء." in ask(other, "هل في ورشة بايثون بالقسم؟").json["html"]
    assert "نعم" not in other.get("/requests").text


def test_student_text_is_escaped(web):
    c, _ = enter(web, "mariam", "secret-1")
    html = ask(c, "<script>alert(1)</script> في ورشة؟").json["html"]
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_limits(web):
    c, _ = enter(web, "mariam", "secret-1")
    assert ask(c, "").status_code == 400 and ask(c, "س" * 501).status_code == 400
    assert [ask(c, "مرحبا").status_code for _ in range(13)][-1] == 429


def test_student_can_forward_only_own_answer(web):
    c, _ = enter(web, "mariam", "secret-1")
    mid = int(re.search(r'data-forward="(\d+)"', ask(c, "متى السحب والإضافة؟").json["html"])[1])
    other, _ = enter(web, "hala", "secret-2")
    assert other.post("/api/forward", json={"message": mid}, headers={"X-CSRF": other.token}).status_code == 404
    assert "بناءً على طلبك" in c.post("/api/forward", json={"message": mid}, headers={"X-CSRF": c.token}).json["text"]
