"""Scrapers للموقع القديم (SharePoint) — نفس أسماء الـ datasets ونفس شكل السجلات قدر الإمكان.

أدوات مشتركة لصفحات SharePoint هنا.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ...text import clean_text

_TITLES = r"(?:الاستاذ\s+الدكتور|الأستاذ\s+الدكتور|أ\.\s*د\.?|الدكتورة|الدكتور|الاستاذة|الاستاذ|الأستاذة|الأستاذ|د\.)"


def sp_main(html: str) -> BeautifulSoup:
    """محتوى الصفحة بدون القوائم والتذييل ومسار التنقل."""
    soup = BeautifulSoup(html, "lxml")
    main = soup.select_one("#DeltaPlaceHolderMain") or soup.select_one("[id*=PlaceHolderMain]") or soup.body or soup
    main = BeautifulSoup(str(main), "lxml")
    for t in main(["script", "style", "noscript"]):
        t.decompose()
    for t in main.select(".ms-sitemapdirectional, .breadcrumb"):
        t.decompose()
    return main


def sp_title(html: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    return clean_text(soup.title.get_text()) if soup.title else None


def split_person(text: str) -> tuple[str | None, str | None]:
    """'الاستاذ الدكتور محمدعيسى ...' → ('الاستاذ الدكتور', 'محمدعيسى ...')."""
    t = clean_text(text) or ""
    m = re.match(rf"^\s*({_TITLES})\s*(.+)$", t)
    if m:
        return clean_text(m.group(1)), clean_text(m.group(2).strip(" .-"))
    return None, clean_text(t.strip(" .-"))


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+\s*@\s*aabu\.edu\.jo")


def find_email(text: str) -> str | None:
    m = EMAIL_RE.search(text or "")
    return re.sub(r"\s+", "", m.group(0)) if m else None
