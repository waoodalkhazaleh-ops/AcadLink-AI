"""محلل عام لصفحات المحتوى (تفاصيل إعلان، خبر، صفحة مخصّصة).

⚠️ تفاصيل هذه الصفحات لم تُفحص بنيتها بالكامل في الاستكشاف، لذلك المحلل عام:
عنوان h1 + نص المحتوى بدون القوائم/التذييل + الجداول + روابط المرفقات + أول تاريخ يظهر.
"""
from __future__ import annotations

from ..text import clean_text
from .common import find_attachments, main_content, parse_ar_date, parse_table, soup_of


def parse_generic_page(html: str, url: str) -> dict:
    soup = soup_of(html)
    content = main_content(soup)
    h1 = content.find("h1") or soup.find("h1")
    title = clean_text(h1.get_text(" ")) if h1 else None
    if not title and soup.title:
        title = clean_text(soup.title.get_text().split("|")[0])
    paras = [clean_text(p.get_text(" ")) for p in content.find_all(["p", "li", "h2", "h3", "h4"])]
    paras = [p for p in paras if p and p != title]
    text = "\n".join(dict.fromkeys(paras)) or clean_text(content.get_text(" "))
    tables = [parse_table(t) for t in content.find_all("table")]
    return {
        "title": title,
        "text": text,
        "date_iso": parse_ar_date(text[:400]) if text else None,
        "tables": [t for t in tables if t] or None,
        "attachment_urls": find_attachments(content, url),
    }
