"""تحديد أي موقع للجامعة شغّال حالياً.

موقع الجامعة تنقّل بين نظامين خلال ديسمبر 2026:
  - legacy : الموقع القديم SharePoint  (روابط .aspx مثل /AR/Pages/default.aspx)
  - new    : الموقع الجديد Next.js      (روابط مثل /ar/college-departments/...)
الكود يفحص في كل تشغيل ويستخدم الشغّال. يمكن تثبيت الخيار في config.yaml → sites.main_site
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def looks_legacy(html: str) -> bool:
    return "_layouts/15" in html or "ms-webpart" in html or "s4-workspace" in html


def looks_new(html: str) -> bool:
    return "/_next/" in html or "__next_f" in html


def detect_site(session, cfg: dict) -> tuple[str, str]:
    """يرجع (mode, سبب) حيث mode = legacy | new."""
    forced = (cfg["sites"].get("main_site") or "auto").lower()
    if forced in ("legacy", "new"):
        return forced, "مثبّت في config.yaml"
    probes = {"legacy": ("legacy", cfg["legacy"]["home_url"], looks_legacy),
              "new": ("new", cfg["sites"]["main"].rstrip("/") + "/ar/college/" + cfg["college"]["slug"], looks_new)}
    # الأفضلية حسب قرار الفريق (prefer_site)، والثاني احتياط إذا الأول مش شغّال
    first = (cfg["sites"].get("prefer_site") or "new").lower()
    order = [probes[first], probes["legacy" if first == "new" else "new"]]
    probes = order
    for mode, url, check in probes:
        try:
            r = session.get(url)
            if check(r.text):
                why = "الموقع المفضّل" if mode == first else f"الموقع المفضّل ({first}) غير متاح — استُخدم الاحتياطي"
                return mode, f"{why}: {url} يعمل"
        except Exception as e:  # noqa: BLE001
            log.info("فحص %s فشل: %s", url, e)
    return first, f"لم يستجب أي موقع للفحص — جُرّب المفضّل ({first})"
