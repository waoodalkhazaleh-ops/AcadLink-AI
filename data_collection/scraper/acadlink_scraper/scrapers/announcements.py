"""إعلانات الجامعة + أخبار الكلية.

- صفحة الإعلانات (/ar/advertisements): كل الإعلانات تُسجّل كسجلات خفيفة
  (العنوان، التاريخ، الرابط) مع علامة related_to_college إذا العنوان فيه كلمات الكلية.
- الأخبار: من sitemap.xml، فقط الروابط اللي الـ slug الإنجليزي فيها كلمات الكلية.
- تفاصيل الصفحة (النص + المرفقات) تُجلب فقط للعناصر المرتبطة بالكلية (حد أقصى max_detail_pages).
"""
from __future__ import annotations

import re

from ..text import clean_text, normalize_ar
from .common import Context, download_attachments, page_slug, parse_ar_date, soup_of
from .generic_page import parse_generic_page

DATASET = "announcements"


def parse_ads_listing(html: str) -> list[dict]:
    soup = soup_of(html)
    out = []
    for card in soup.select(".ads-card"):
        a = card.select_one("a.ads-card-btn[href]") or card.find("a", href=True)
        title = card.select_one(".ads-card-title")
        date = card.select_one(".ads-card-date")
        cat = card.select_one(".ads-card-category")
        date_txt = clean_text(date.get_text(" ")) if date else None
        out.append({"title": clean_text(title.get_text(" ")) if title else None,
                    "date_text": date_txt, "date_iso": parse_ar_date(date_txt),
                    "category_label": clean_text(cat.get_text()) if cat else None,
                    "path": a["href"] if a else None})
    return out


def is_college_related(text: str | None, keywords: list[str]) -> bool:
    n = normalize_ar(text)
    return any(normalize_ar(k) in n for k in keywords)


def news_urls_from_sitemap(xml: str, slug_keywords: list[str], host_rewrite) -> list[str]:
    out = []
    for u in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml):
        if host_rewrite:
            u = u.replace(host_rewrite[0], host_rewrite[1])
        if "/ar/news/" in u and any(k in u.lower() for k in slug_keywords) and u not in out:
            out.append(u)
    return out


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    kw_ar = ctx.cfg["college"]["keywords_ar"]
    kw_en = ctx.cfg["college"]["keywords_en_slug"]
    items = []
    for lu in src.get("listing_urls", []):
        try:
            for it in parse_ads_listing(ctx.get_html(DATASET, lu, "advertisements_listing")):
                it["kind"] = "advertisement"
                it["url"] = ctx.abs_url(it.pop("path")) if it.get("path") else None
                it["related_to_college"] = is_college_related(it["title"], kw_ar)
                items.append(it)
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, lu, str(e))
    if src.get("include_news_from_sitemap"):
        sm = ctx.cfg["sites"]["sitemap"]
        try:
            rw = tuple(ctx.cfg["sites"].get("sitemap_host_rewrite") or []) or None
            for u in news_urls_from_sitemap(ctx.session.get(sm).text, kw_en, rw):
                items.append({"kind": "news", "url": u, "title": None, "date_text": None, "date_iso": None,
                              "category_label": "أخبار", "related_to_college": True})
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, sm, f"sitemap للأخبار: {e}")

    budget = int(src.get("max_detail_pages", 25))
    records = []
    for it in items:
        data = {**it, "text": None, "tables": None, "attachments": []}
        if it["related_to_college"] and it["url"] and budget > 0:
            budget -= 1
            try:
                page = parse_generic_page(ctx.get_html(DATASET, it["url"]), it["url"])
                data["title"] = data["title"] or page["title"]
                data["date_iso"] = data["date_iso"] or page["date_iso"]
                data["text"], data["tables"] = page["text"], page["tables"]
                if src.get("download_attachments") and page["attachment_urls"]:
                    data["attachments"] = download_attachments(
                        ctx, DATASET, page["attachment_urls"], f"{it['kind']}_{page_slug(it['url'])}",
                        data["title"] or page_slug(it["url"]), it["url"])
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, it["url"], f"تفاصيل: {e}")
        if not data["title"]:
            ctx.fail(DATASET, it["url"], "عنصر بدون عنوان — لم يُسجّل")
            continue
        records.append(ctx.record(DATASET, record_key=f"{it['kind']}-{page_slug(it['url'] or '') or normalize_ar(data['title'])}",
                                  title=data["title"], source_url=it["url"], publication_date=data["date_iso"],
                                  data=data))
    return records
