"""صفحات القسم المعلوماتية — الموقع القديم (تُكتشف تلقائياً من قائمة القسم).

مثل: عن البرنامج، رؤية ورسالة البرنامج، أهداف البرنامج (PEOs)، نتاجات التعلم، شروط القبول،
الإرشاد الأكاديمي، الخطة الدراسية (PDF)، الخطة الاسترشادية (PDF)...
كل صفحة = سجل (العنوان + النص). ملفات PDF/DOC المرفقة تُنزّل إلى documents/.
الصفحات اللي إلها scraper خاص (الهيئة، اللجان، اتصل بنا، النماذج، كلمة الرئيس، عن القسم) مستثناة.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ...text import clean_text, normalize_ar
from ..common import Context, download_attachments, find_attachments
from . import sp_main
from .department_governance import parse_text_page

DATASET = "department_pages"
SKIP = ("default.aspx", "departmentstaff", "boardandcommitees", "contactus", "forms.aspx", "deanmessage",
        "about-department", "professordetails", "researchesdetails", "coursedescription", "newsdetails")


def discover_pages(dept_html: str, dept_url: str) -> list[str]:
    """روابط .aspx داخل نفس القسم (نفس مجلد /Departments/<CODE>/Pages/)."""
    base = urlparse(dept_url).path.lower().rsplit("/", 1)[0] + "/"
    out = []
    for a in BeautifulSoup(dept_html, "lxml").find_all("a", href=True):
        u = urljoin(dept_url, a["href"].strip())
        path = urlparse(u).path.lower()
        if path.startswith(base) and path.endswith(".aspx") and not any(s in path for s in SKIP):
            u = u.split("#")[0]
            if u not in out:
                out.append(u)
    return out


def parse_page(html: str, url: str) -> dict:
    main = sp_main(html)
    zone = main.select_one(".ms-webpart-zone") or main
    title_el = zone.select_one(".ms-webpart-chrome-title, h1, h2")
    title = clean_text(title_el.get_text(" ")) if title_el else None
    if not title:
        t = BeautifulSoup(html, "lxml").title
        title = clean_text(t.get_text()) if t else None
    text = parse_text_page(html)
    if text and title and text.startswith(title):
        text = clean_text(text[len(title):]) or None
    return {"title": title, "text": text, "attachment_urls": find_attachments(zone, url)}


def run(ctx: Context) -> list[dict]:
    records = []
    for d in ctx.departments:
        if not d.get("department_url"):
            continue
        code = d.get("web2_code") or d["department_slug"]
        try:
            pages = discover_pages(ctx.get_html(DATASET, d["department_url"], f"dept_{d['department_slug']}_home"),
                                   d["department_url"])
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, d["department_url"], str(e))
            continue
        for url in pages:
            try:
                p = parse_page(ctx.get_html(DATASET, url), url)
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, url, str(e))
                continue
            if not p["text"] and not p["attachment_urls"]:
                ctx.fail(DATASET, url, "الصفحة فارغة على موقع الجامعة (لا نص ولا ملفات)")
                continue
            slug = re.sub(r"\.aspx$", "", urlparse(url).path.rsplit("/", 1)[-1], flags=re.I)
            atts = []
            if ctx.cfg["sources"][DATASET].get("download_attachments") and p["attachment_urls"]:
                atts = download_attachments(ctx, DATASET, p["attachment_urls"], f"dept_{code}_{slug}",
                                            p["title"] or slug, url)
            records.append(ctx.record(DATASET, record_key=f"{code}-{normalize_ar(slug)}",
                                      title=f"{p['title'] or slug} - {d['department_name']}", source_url=url,
                                      data={"page_slug": slug, "page_title": p["title"], "text": p["text"],
                                            "attachments": atts, "attachment_count": len(p["attachment_urls"]),
                                            "department_name": d["department_name"],
                                            "department_slug": d["department_slug"]}))
    return records
