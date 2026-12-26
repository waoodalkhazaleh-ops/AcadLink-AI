"""الدخول بحساب مايكروسوفت عن طريق Firebase Authentication.

المتصفح بيفتح نافذة مايكروسوفت (app/static/microsoft-login.js)، و Firebase بيرجعله ID token.
السيرفر ما بيصدّق المتصفح: بيتأكد من التوقيع بنفسه بمفاتيح Google العامة، وإنه التوكن لمشروعنا،
وإنه الدخول كان بمايكروسوفت، وإنه الإيميل من نطاق الجامعة. بعدها بس بيفتح جلسة عادية زي كلمة المرور.

الإعدادات من .env (كلها اختيارية: إذا FIREBASE_API_KEY أو FIREBASE_PROJECT_ID فاضيين، الزر ما بيظهر
والدخول بكلمة المرور بيضل شغال زي ما هو):

    FIREBASE_API_KEY=...            مفتاح الويب العام من إعدادات مشروع Firebase (مش سر، بس ما بنرفعه برضه)
    FIREBASE_AUTH_DOMAIN=...        عادةً <project-id>.firebaseapp.com
    FIREBASE_PROJECT_ID=...
    MICROSOFT_TENANT=common         أو معرّف tenant الجامعة إذا بدنا حسابات الجامعة بس من مايكروسوفت نفسها
    ALLOWED_EMAIL_DOMAINS=aabu.edu.jo       نطاقات مسموحة، مفصولة بفواصل
    CHAIR_EMAILS=                   إيميلات رئيسة القسم: بتدخل على شاشة الطلبات بدل شاشة الطالب
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field


def _split(value: str) -> list[str]:
    return [v.strip().lower() for v in value.split(",") if v.strip()]


@dataclass
class MicrosoftLogin:
    api_key: str = ""
    auth_domain: str = ""
    project_id: str = ""
    tenant: str = "common"
    domains: list[str] = field(default_factory=lambda: ["aabu.edu.jo"])
    chairs: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "MicrosoftLogin":
        project = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
        return cls(
            api_key=os.environ.get("FIREBASE_API_KEY", "").strip(),
            auth_domain=os.environ.get("FIREBASE_AUTH_DOMAIN", "").strip() or (f"{project}.firebaseapp.com" if project else ""),
            project_id=project,
            tenant=os.environ.get("MICROSOFT_TENANT", "").strip() or "common",
            domains=_split(os.environ.get("ALLOWED_EMAIL_DOMAINS", "aabu.edu.jo")),
            chairs=_split(os.environ.get("CHAIR_EMAILS", "")))

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.project_id)

    # ------------------------------------------------------------ سياسة الأمان للمتصفح
    def csp_sources(self) -> dict[str, str]:
        """المصادر الإضافية اللي بتحتاجها نافذة Firebase. فاضية إذا الميزة مطفية."""
        if not self.enabled:
            return {}
        return {"script-src": "https://apis.google.com",
                "frame-src": f"https://{self.auth_domain} https://apis.google.com",
                "connect-src": "https://identitytoolkit.googleapis.com https://securetoken.googleapis.com"}

    # ------------------------------------------------------------ التحقق من التوكن
    def verify(self, id_token: str) -> dict:
        """يرجّع claims التوكن بعد التحقق من التوقيع والمشروع والوقت. يرفع ValueError إذا مش سليم."""
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
        return google_id_token.verify_firebase_token(id_token, google_requests.Request(), audience=self.project_id)

    def account(self, claims: dict) -> tuple[str, str, str]:
        """(الإيميل، الاسم، الدور) من claims موثوقة. يرفع PermissionError برسالة للطالب."""
        provider = (claims.get("firebase") or {}).get("sign_in_provider")
        if provider != "microsoft.com":
            raise PermissionError("الدخول هون بحساب مايكروسوفت بس.")
        email = str(claims.get("email") or "").strip().lower()
        if not email or "@" not in email:
            raise PermissionError("حساب مايكروسوفت هاد ما فيه إيميل. ادخل بإيميل الجامعة.")
        domain = email.rsplit("@", 1)[1]
        if self.domains and domain not in self.domains:
            raise PermissionError("لازم تدخل بإيميل الجامعة (" + "، ".join("@" + d for d in self.domains) + ").")
        name = str(claims.get("name") or "").strip() or email.split("@")[0]
        role = "chair" if email in self.chairs else "student"
        return email, name[:120], role


def random_password() -> str:
    """حسابات مايكروسوفت ما إلها كلمة مرور عندنا: بنخزن وحدة عشوائية ما حدا بيعرفها."""
    return secrets.token_urlsafe(32)
