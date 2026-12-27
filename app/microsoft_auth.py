"""الدخول بحساب مايكروسوفت الجامعي، مباشرة مع Microsoft Entra ID (بدون Firebase أو أي وسيط).

الطريقة المعتمدة (OpenID Connect، authorization code + PKCE):
1. الطالب بيكبس الزر ← بنحوّله لصفحة دخول مايكروسوفت، ومعه state و nonce عشوائيين محفوظين بجلسته.
2. مايكروسوفت بترجعه على /login/microsoft/callback ومعه code.
3. السيرفر (مش المتصفح) بيبدّل الـ code بـ id_token، وبيتأكد منه: توقيع مايكروسوفت، إنه لتطبيقنا،
   إنه ما انتهى، والـ nonce نفسه. بعدها بيشيك إنه الإيميل من نطاق الجامعة، وبيفتح جلسة عادية.

الإعدادات من .env (إذا MICROSOFT_CLIENT_ID أو MICROSOFT_CLIENT_SECRET فاضيين، الزر ما بيظهر
والدخول بكلمة المرور بيضل زي ما هو):

    MICROSOFT_CLIENT_ID=...         Application (client) ID من App registration على Entra
    MICROSOFT_CLIENT_SECRET=...     Client secret (سر: ما بينرفع على GitHub)
    MICROSOFT_TENANT=organizations  حسابات العمل والجامعات بس. أو معرّف tenant الجامعة إذا التطبيق عليها
    ALLOWED_EMAIL_DOMAINS=aabu.edu.jo   نطاقات مسموحة، مفصولة بفواصل
    CHAIR_EMAILS=                   إيميلات رئيسة القسم: بتدخل على شاشة الطلبات
    PUBLIC_URL=                     رابط الموقع (https://...). على Render بينعرف لحاله من RENDER_EXTERNAL_URL
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from dataclasses import dataclass, field
from urllib.parse import urlencode

AUTHORITY = "https://login.microsoftonline.com"
CALLBACK_PATH = "/login/microsoft/callback"


def _split(value: str) -> list[str]:
    return [v.strip().lower() for v in value.split(",") if v.strip()]


@dataclass
class MicrosoftLogin:
    client_id: str = ""
    client_secret: str = ""
    tenant: str = "organizations"
    domains: list[str] = field(default_factory=lambda: ["aabu.edu.jo"])
    chairs: list[str] = field(default_factory=list)
    public_url: str = ""

    @classmethod
    def from_env(cls) -> "MicrosoftLogin":
        return cls(
            client_id=os.environ.get("MICROSOFT_CLIENT_ID", "").strip(),
            client_secret=os.environ.get("MICROSOFT_CLIENT_SECRET", "").strip(),
            tenant=os.environ.get("MICROSOFT_TENANT", "").strip() or "organizations",
            domains=_split(os.environ.get("ALLOWED_EMAIL_DOMAINS", "aabu.edu.jo")),
            chairs=_split(os.environ.get("CHAIR_EMAILS", "")),
            public_url=(os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/"))

    @property
    def enabled(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def redirect_uri(self, url_root: str) -> str:
        """الرابط اللي مايكروسوفت بترجع عليه. لازم يكون نفسه المسجّل على Entra حرفياً."""
        return (self.public_url or url_root.rstrip("/")) + CALLBACK_PATH

    # ------------------------------------------------------------ الخطوة 1: التحويل لمايكروسوفت
    def start(self, redirect_uri: str) -> tuple[str, dict]:
        """(رابط صفحة مايكروسوفت، اللي لازم ينحفظ بالجلسة لحد ما يرجع)."""
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = urlencode({
            "client_id": self.client_id, "response_type": "code", "redirect_uri": redirect_uri,
            "response_mode": "query", "scope": "openid profile email", "state": state, "nonce": nonce,
            "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"})
        return f"{AUTHORITY}/{self.tenant}/oauth2/v2.0/authorize?{query}", {
            "state": state, "nonce": nonce, "verifier": verifier, "redirect_uri": redirect_uri}

    # ------------------------------------------------------------ الخطوة 2: الـ code ← id_token موثوق
    def finish(self, code: str, pending: dict) -> dict:
        """يبدّل الـ code ويرجّع claims الـ id_token بعد التحقق. يرفع ValueError إذا في إشي غلط."""
        import requests
        r = requests.post(f"{AUTHORITY}/{self.tenant}/oauth2/v2.0/token", timeout=15, data={
            "client_id": self.client_id, "client_secret": self.client_secret, "grant_type": "authorization_code",
            "code": code, "redirect_uri": pending["redirect_uri"], "code_verifier": pending["verifier"],
            "scope": "openid profile email"})
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code != 200 or "id_token" not in body:
            raise ValueError(f"token endpoint: {r.status_code} {body.get('error')} {body.get('error_description', '')[:200]}")
        return self.verify(body["id_token"], pending["nonce"])

    def verify(self, id_token: str, nonce: str) -> dict:
        import jwt
        signing_key = _jwks(self.tenant).get_signing_key_from_jwt(id_token)
        claims = jwt.decode(id_token, signing_key.key, algorithms=["RS256"], audience=self.client_id,
                            options={"require": ["exp", "iat", "aud", "iss", "tid"]}, leeway=60)
        # مع tenant عام (organizations/common) الـ issuer بيختلف حسب الجامعة، فبنقارنه بالـ tid تاع التوكن نفسه
        if claims["iss"] != f"{AUTHORITY}/{claims['tid']}/v2.0":
            raise ValueError("unexpected issuer")
        if self.tenant not in ("organizations", "common", "consumers") and claims["tid"] != self.tenant:
            raise ValueError("wrong tenant")
        if not nonce or not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
            raise ValueError("nonce mismatch")
        return claims

    # ------------------------------------------------------------ شروط الحساب
    def account(self, claims: dict) -> tuple[str, str, str]:
        """(الإيميل، الاسم، الدور) من claims موثوقة. يرفع PermissionError برسالة للطالب."""
        email = str(claims.get("email") or claims.get("preferred_username") or "").strip().lower()
        if not email or "@" not in email:
            raise PermissionError("حساب مايكروسوفت هاد ما فيه إيميل. ادخل بإيميل الجامعة.")
        domain = email.rsplit("@", 1)[1]
        # aabu.edu.jo بتشمل كمان إيميلات الطلاب st.aabu.edu.jo وأي نطاق فرعي للجامعة
        if self.domains and not any(domain == d or domain.endswith("." + d) for d in self.domains):
            raise PermissionError("لازم تدخل بإيميل الجامعة (" + "، ".join("@" + d for d in self.domains) + ").")
        name = str(claims.get("name") or "").strip() or email.split("@")[0]
        role = "chair" if email in self.chairs else "student"
        return email, name[:120], role


_JWKS: dict = {}


def _jwks(tenant: str):
    """مفاتيح مايكروسوفت العامة (بتنحفظ بالذاكرة وبتتجدد لحالها)."""
    import jwt
    if tenant not in _JWKS:
        _JWKS[tenant] = jwt.PyJWKClient(f"{AUTHORITY}/{tenant}/discovery/v2.0/keys", cache_keys=True, lifespan=86400)
    return _JWKS[tenant]


def random_password() -> str:
    """حسابات مايكروسوفت ما إلها كلمة مرور عندنا: بنخزن وحدة عشوائية ما حدا بيعرفها."""
    return secrets.token_urlsafe(32)
