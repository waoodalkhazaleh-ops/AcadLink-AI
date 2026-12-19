"""الإعلانات والأخبار — الموقع القديم.

القوائم (من config.yaml → legacy.announcement_lists):
  - إعلانات الجامعة: /AR/Pages/AllAnnouncements.aspx        → تُفلتر بكلمات الكلية
  - إعلانات دائرة القبول والتسجيل                              → كلها مهمة للطلبة
  - أخبار الكلية: صفحة الكلية الرئيسية (روابط NewsDetails)      → كلها تخص الكلية
التفاصيل من #page-main: العنوان (#TitleAnnouncement / #TitleNews)، التاريخ (.course-date)، النص، المرفقات.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urljoin, urlparse

from ...text import clean_text, normalize_ar
from ..announcements import is_college_related
from ..common import Context, download_attachments, find_attachments, parse_ar_date
from . import sp_main

DATASET = "announcements"
_DETAIL = re.compile(r"(AnnouncementsDetails|NewsDetails)\.aspx", re.I)


def parse_listing(html: str, base: str) -> list[dict]:
    """كل رابط تفاصيل + عنوانه + أقرب تاريخ حوله."""
    main = sp_main(html)
    out, seen = [], set()
    for a in main.find_all("a", href=_DETAIL):
        url = urljoin(base, a["href"].strip())
        title = clean_text(a.get_text(" "))
        if not title:
            continue
        if url in seen:      # نفس الخبر له رابطين (صورة + عنوان)
            continue
        seen.add(url)
        date = None
        node = a
        for _ in range(6):
            node = node.parent
            if node is None:
                break
            date = parse_ar_date(node.get_text(" "))
            if date:
                break
        out.append({"title": title, "url": url, "date_iso": date,
                    "title_truncated": title.endswith("...")})
    return out


def parse_detail(html: str, url: str) -> dict:
    main = sp_main(html)
    pm = main.select_one("#page-main") or main
    t = pm.select_one("#TitleAnnouncement, #TitleNews, .NewsTitle")
    title = clean_text(t.get_text(" ")) if t else None
    if t:
        t.decompose()
    date_el = main.select_one(".course-date")
    for x in pm.select(".ShareSocialMedia, img, script"):
        x.decompose()
    blocks = [clean_text(x.get_text(" ")) for x in pm.find_all(["p", "div"]) if not x.find(["p", "div"])]
    text = "\n".join(dict.fromkeys(b for b in blocks if b)) or clean_text(pm.get_text(" "))
    return {"title": title, "text": text, "date_iso": parse_ar_date(date_el.get_text()) if date_el else None,
            "attachment_urls": find_attachments(pm, url)}


def _item_id(url: str) -> str:
    q = parse_qs(urlparse(url).query)
    path = urlparse(url).path.lower()
    area = "news" if "newsdetails" in path else "ann"
    owner = "it" if "/it/" in path else ("reg" if "registrationunit" in path else "univ")
    return f"{owner}-{area}-{(q.get('ItemId') or q.get('itemid') or ['x'])[0]}"


TOPICS = {
    "exams": ["امتحان", "الامتحانات", "برنامج الامتحانات", "الامتحان النهائي", "امتحانات"],
    "registration": ["تسجيل", "السحب والاضافة", "الانسحاب", "التأجيل", "قبول", "الوثائق"],
    "fees": ["رسوم", "دفع", "الرسوم"],
    "scholarships": ["منح", "منحة"],
}


def topics_of(title: str | None) -> list[str]:
    n = normalize_ar(title)
    return [t for t, kws in TOPICS.items() if any(normalize_ar(k) in n for k in kws)]


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    kw = ctx.cfg["college"]["keywords_ar"]
    items = []
    for lst in ctx.cfg["legacy"]["announcement_lists"]:
        try:
            for it in parse_listing(ctx.get_html(DATASET, lst["url"], f"list_{lst['name']}"), lst["url"]):
                it["source_list"] = lst["name"]
                it["topics"] = topics_of(it["title"])
                # إعلانات الامتحانات مهمة لكل الطلبة حتى لو ما ذكرت الكلية
                it["related_to_college"] = (bool(lst.get("all_relevant")) or is_college_related(it["title"], kw)
                                            or "exams" in it["topics"])
                items.append(it)
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, lst["url"], str(e))
    items.sort(key=lambda x: "exams" not in x["topics"])   # الامتحانات أولاً ضمن حد الصفحات
    budget = int(src.get("max_detail_pages", 25))
    records = []
    for it in items:
        data = {**it, "text": None, "attachments": []}
        if it["related_to_college"] and budget > 0:
            budget -= 1
            try:
                det = parse_detail(ctx.get_html(DATASET, it["url"]), it["url"])
                data["title"] = det["title"] or data["title"]
                data["title_truncated"] = data["title"].endswith("...")
                data["date_iso"] = data["date_iso"] or det["date_iso"]
                data["text"] = det["text"]
                if src.get("download_attachments") and det["attachment_urls"]:
                    data["attachments"] = download_attachments(ctx, DATASET, det["attachment_urls"],
                                                               f"announcement_{_item_id(it['url'])}", data["title"], it["url"])
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, it["url"], f"تفاصيل: {e}")
        records.append(ctx.record(DATASET, record_key=_item_id(it["url"]), title=data["title"], source_url=it["url"],
                                  publication_date=data["date_iso"], data=data))
    return records

