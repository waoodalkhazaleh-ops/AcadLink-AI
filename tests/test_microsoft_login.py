"""الدخول بحساب مايكروسوفت (Firebase). التوقيع نفسه بيتأكد منه google-auth، فهون بنبدّل verify ببديل."""
import re

import pytest

from agent.orchestrator import Orchestrator
from app.microsoft_auth import MicrosoftLogin
from app.server import create_app
from tests.conftest import TODAY


def claims(email="s2020901234@aabu.edu.jo", name="طالبة تجريبية", provider="microsoft.com"):
    return {"email": email, "name": name, "firebase": {"sign_in_provider": provider}}


class FakeMicrosoft(MicrosoftLogin):
    def __init__(self, result=None, **kw):
        super().__init__(api_key="web-key", project_id="acadlink-test", auth_domain="acadlink-test.firebaseapp.com",
                         chairs=["chair@aabu.edu.jo"], **kw)
        self.result, self.tokens = result or claims(), []

    def verify(self, id_token):
        self.tokens.append(id_token)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def web(store, searcher, microsoft):
    app = create_app(store, Orchestrator(store, searcher, None, TODAY), microsoft=microsoft)
    app.testing = True
    return app


def page(app):
    c = app.test_client()
    html = c.get("/login").text
    c.token = re.search(r'name="csrf" value="([^"]+)"', html)[1]
    return c, html


def sign_in(c, token="tok"):
    return c.post("/login/microsoft", json={"id_token": token}, headers={"X-CSRF": c.token})


def test_button_hidden_and_route_off_without_firebase_settings(store, searcher):
    app = web(store, searcher, MicrosoftLogin())
    c, html = page(app)
    assert "microsoft-login" not in html
    assert sign_in(c).status_code == 404
    assert "apis.google.com" not in c.get("/login").headers["Content-Security-Policy"]


def test_university_account_becomes_a_student_and_lands_on_ask(store, searcher):
    ms = FakeMicrosoft()
    c, html = page(web(store, searcher, ms))
    assert 'id="microsoft-login"' in html and 'data-project-id="acadlink-test"' in html
    r = sign_in(c, "real-looking-token")
    assert r.status_code == 200 and r.json["next"] == "/"
    assert ms.tokens == ["real-looking-token"]
    assert c.get("/ask").status_code == 200
    user = store.login("s2020901234@aabu.edu.jo", "wrong")   # ما في كلمة مرور معروفة لهالحساب
    assert user is None


def test_same_account_twice_is_one_user(store, searcher):
    app = web(store, searcher, FakeMicrosoft())
    c1, _ = page(app); sign_in(c1)
    c2, _ = page(app); sign_in(c2)
    first = store.microsoft_user("s2020901234@aabu.edu.jo", "طالبة تجريبية", "student", "x")
    assert first["id"] == store.microsoft_user("S2020901234@aabu.edu.jo".lower(), "طالبة تجريبية", "student", "y")["id"]


def test_chair_email_opens_the_chair_desk(store, searcher):
    c, _ = page(web(store, searcher, FakeMicrosoft(claims("chair@aabu.edu.jo", "رئيسة القسم"))))
    assert sign_in(c).status_code == 200
    assert c.get("/desk").status_code == 200 and c.get("/ask").status_code == 403


@pytest.mark.parametrize("result,code", [
    (claims("someone@gmail.com"), 403),                      # مش إيميل الجامعة
    (claims(provider="google.com"), 403),                    # مش مايكروسوفت
    (claims(email=""), 403),                                 # بدون إيميل
    (ValueError("Token expired"), 401),                      # توقيع أو وقت غلط
])
def test_rejected_sign_ins_open_no_session(store, searcher, result, code):
    c, _ = page(web(store, searcher, FakeMicrosoft(result)))
    r = sign_in(c)
    assert r.status_code == code and r.json["error"]
    assert c.get("/ask").status_code == 302


def test_needs_csrf_and_a_token(store, searcher):
    c, _ = page(web(store, searcher, FakeMicrosoft()))
    assert c.post("/login/microsoft", json={"id_token": "t"}).status_code == 400          # بدون CSRF
    assert c.post("/login/microsoft", json={}, headers={"X-CSRF": c.token}).status_code == 400


def test_policy_allows_only_the_firebase_hosts(store, searcher):
    c, _ = page(web(store, searcher, FakeMicrosoft()))
    csp = c.get("/login").headers["Content-Security-Policy"]
    assert "script-src 'self' https://apis.google.com" in csp
    assert "frame-src https://acadlink-test.firebaseapp.com" in csp
    assert "connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com" in csp
    assert "default-src 'none'" in csp


def test_real_verifier_rejects_a_forged_token():
    ms = MicrosoftLogin(api_key="k", project_id="acadlink-test")
    with pytest.raises(Exception):
        ms.verify("eyJhbGciOiJSUzI1NiJ9.eyJlbWFpbCI6ImFAYWFidS5lZHUuam8ifQ.c2ln")
