"""الدخول بحساب مايكروسوفت الجامعي (مباشرة مع Microsoft Entra ID).

بنعمل مفتاح RSA تجريبي ونوقّع فيه توكنات زي تبعات مايكروسوفت، وبنبدّل طلب الـ token endpoint ببديل،
فالتحقق الحقيقي (التوقيع، الجمهور، الوقت، الـ issuer، الـ nonce) كله بيتفحص بدون إنترنت.
"""
import re
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from agent.orchestrator import Orchestrator
from app import microsoft_auth
from app.microsoft_auth import MicrosoftLogin
from app.server import create_app
from tests.conftest import TODAY

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TID = "11111111-2222-3333-4444-555555555555"
CLIENT = "client-id-123"


def id_token(nonce, *, email="s2020901234@aabu.edu.jo", name="طالبة تجريبية", aud=CLIENT, tid=TID,
             iss=None, key=KEY, exp_in=600, use_upn=False):
    now = int(time.time())
    claims = {"aud": aud, "iss": iss or f"https://login.microsoftonline.com/{tid}/v2.0", "tid": tid,
              "iat": now, "nbf": now, "exp": now + exp_in, "nonce": nonce, "name": name, "sub": "abc"}
    claims["preferred_username" if use_upn else "email"] = email
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})


@pytest.fixture
def microsoft(monkeypatch):
    """مايكروسوفت مزيفة: مفاتيحها العامة، و token endpoint بيرجع التوكن اللي بيحدده الاختبار."""
    monkeypatch.setattr(microsoft_auth, "_jwks",
                        lambda tenant: SimpleNamespace(get_signing_key_from_jwt=lambda t: SimpleNamespace(key=KEY.public_key())))
    fake = SimpleNamespace(make=lambda nonce: id_token(nonce), posts=[])

    def post(url, data=None, timeout=None):
        fake.posts.append((url, data))
        token = fake.make(data.get("_nonce")) if callable(fake.make) else fake.make
        return SimpleNamespace(status_code=200, headers={"content-type": "application/json"},
                               json=lambda: {"id_token": token})
    import requests
    monkeypatch.setattr(requests, "post", post)
    return fake


def web(store, searcher, ms):
    app = create_app(store, Orchestrator(store, searcher, None, TODAY), microsoft=ms)
    app.testing = True
    return app


def settings(**kw):
    return MicrosoftLogin(client_id=CLIENT, client_secret="secret", chairs=["chair@aabu.edu.jo"],
                          public_url="https://acadlink.example", **kw)


def go_to_microsoft(c):
    r = c.get("/login/microsoft")
    assert r.status_code == 302
    url = urlparse(r.headers["Location"])
    return url, {k: v[0] for k, v in parse_qs(url.query).items()}


def sign_in(app, fake, make_token=None):
    """الطالب بيكبس الزر، وبيرجع من مايكروسوفت بـ code."""
    c = app.test_client()
    _, q = go_to_microsoft(c)
    fake.make = make_token(q["nonce"]) if make_token else id_token(q["nonce"])
    return c, c.get(f"/login/microsoft/callback?code=the-code&state={q['state']}"), q


def test_button_always_shown_and_explains_when_not_set_up(store, searcher):
    app = web(store, searcher, MicrosoftLogin())
    c = app.test_client()
    assert "سجّل أو ادخل بحساب مايكروسوفت" in c.get("/login").text
    r = c.get("/login/microsoft")
    assert r.status_code == 503 and "لسا مش مفعّل" in r.text
    assert c.get("/login/microsoft/callback?code=x&state=y").status_code == 404


def test_button_sends_the_student_to_microsoft_with_pkce(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c = app.test_client()
    assert 'href="/login/microsoft"' in c.get("/login").text
    url, q = go_to_microsoft(c)
    assert url.netloc == "login.microsoftonline.com" and url.path == "/organizations/oauth2/v2.0/authorize"
    assert q["client_id"] == CLIENT and q["redirect_uri"] == "https://acadlink.example/login/microsoft/callback"
    assert q["code_challenge_method"] == "S256" and q["state"] and q["nonce"]
    assert "openid" in q["scope"] and "email" in q["scope"]


def test_university_account_becomes_a_student(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c, r, q = sign_in(app, microsoft)
    assert r.status_code == 302 and r.headers["Location"].endswith("/")
    assert c.get("/ask").status_code == 200
    url, data = microsoft.posts[-1]
    assert url.endswith("/organizations/oauth2/v2.0/token")
    assert data["code"] == "the-code" and data["client_secret"] == "secret" and data["code_verifier"]
    assert store.login("s2020901234@aabu.edu.jo", "anything") is None      # ما في كلمة مرور معروفة


def test_student_subdomain_is_a_university_email(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c, r, _ = sign_in(app, microsoft, lambda n: id_token(n, email="2020901234@st.aabu.edu.jo"))
    assert r.status_code == 302 and c.get("/ask").status_code == 200
    c2, r2, _ = sign_in(app, microsoft, lambda n: id_token(n, email="x@fakeaabu.edu.jo"))   # مش نطاق فرعي
    assert r2.status_code == 403


def test_work_account_without_email_claim_uses_its_upn(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c, r, _ = sign_in(app, microsoft, lambda n: id_token(n, use_upn=True))
    assert r.status_code == 302 and c.get("/ask").status_code == 200


def test_same_student_twice_is_one_account(store, searcher, microsoft):
    app = web(store, searcher, settings())
    sign_in(app, microsoft)
    sign_in(app, microsoft, lambda n: id_token(n, email="S2020901234@AABU.EDU.JO"))
    with store._db() as db:
        assert db.execute("SELECT COUNT(*) FROM users WHERE lower(username) = 's2020901234@aabu.edu.jo'").fetchone()[0] == 1


def test_chair_email_opens_the_chair_desk(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c, r, _ = sign_in(app, microsoft, lambda n: id_token(n, email="chair@aabu.edu.jo", name="رئيسة القسم"))
    assert c.get("/desk").status_code == 200 and c.get("/ask").status_code == 403


@pytest.mark.parametrize("make,code,text", [
    (lambda n: id_token(n, email="someone@gmail.com"), 403, "إيميل الجامعة"),
    (lambda n: id_token(n, key=OTHER_KEY), 401, "ما قدرنا نتأكد"),                    # توقيع مزوّر
    (lambda n: id_token(n, aud="another-app"), 401, "ما قدرنا نتأكد"),                # توكن لتطبيق ثاني
    (lambda n: id_token(n, exp_in=-3600), 401, "ما قدرنا نتأكد"),                     # منتهي
    (lambda n: id_token("not-the-nonce"), 401, "ما قدرنا نتأكد"),                     # إعادة استعمال
    (lambda n: id_token(n, iss="https://evil.example/v2.0"), 401, "ما قدرنا نتأكد"),
])
def test_rejected_sign_ins_open_no_session(store, searcher, microsoft, make, code, text):
    app = web(store, searcher, settings())
    c, r, _ = sign_in(app, microsoft, make)
    assert r.status_code == code and text in r.text
    assert c.get("/ask").status_code == 302


def test_wrong_or_missing_state_is_refused(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c = app.test_client()
    go_to_microsoft(c)
    assert c.get("/login/microsoft/callback?code=x&state=forged").status_code == 400
    fresh = app.test_client()                         # رجع بدون ما يبلّش من عندنا
    assert fresh.get("/login/microsoft/callback?code=x&state=y").status_code == 400


def test_cancel_and_missing_consent_show_a_message(store, searcher, microsoft):
    app = web(store, searcher, settings())
    c = app.test_client()
    go_to_microsoft(c)
    r = c.get("/login/microsoft/callback?error=access_denied&error_description=AADSTS65001: consent required")
    assert r.status_code == 403 and "موافقة مسؤول الأنظمة" in r.text


def test_single_tenant_rejects_other_universities(store, searcher, microsoft):
    app = web(store, searcher, settings(tenant=TID))
    c, r, _ = sign_in(app, microsoft, lambda n: id_token(n, tid="99999999-0000-0000-0000-000000000000"))
    assert r.status_code == 401


def test_render_url_is_used_for_the_redirect(monkeypatch):
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "x")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "y")
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://acadlink-abc.onrender.com")
    ms = MicrosoftLogin.from_env()
    assert ms.enabled and ms.redirect_uri("http://10.0.0.5:10000/") == "https://acadlink-abc.onrender.com/login/microsoft/callback"


def test_page_policy_is_unchanged(store, searcher, microsoft):
    csp = web(store, searcher, settings()).test_client().get("/login").headers["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "googleapis" not in csp and "frame-src" not in csp
