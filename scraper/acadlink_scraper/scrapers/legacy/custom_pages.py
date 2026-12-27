"""صفحات ثابتة — الموقع القديم. الروابط في config.yaml → legacy.custom_page_urls"""
from __future__ import annotations

from urllib.parse import urlparse

from ...text import clean_text, slugify_en
from ..common import Context, download_attachments
from . import sp_main
from .department_governance import parse_text_page
from .announcements import parse_detail

DATASET = "custom_pages"


def parse_content_text(html: str) -> str | None:
    """نص المحتوى نفسه في صفحة SharePoint.

    الصفحة فيها أكثر من منطقة: القائمة الجانبية (أول منطقة) والمحتوى. parse_text_page بتاخذ أول
    منطقة، فبصفحات مثل "الأسئلة الشائعة" كانت ترجع روابط القائمة بس. هون بناخذ منطقة الـ web part
    اللي فيها أطول نص منسّق (ms-rtestate-field)، ومنها كل الفقرات بنفس المنطقة.
    """
    main = sp_main(html)
    fields = main.select(".ms-rtestate-field")
    if not fields:
        return parse_text_page(html)
    best = max(fields, key=lambda f: len(clean_text(f.get_text(" ")) or ""))
    zone = best.find_parent(class_="ms-webpart-zone") or best
    for t in zone.select(".ShareSocialMedia, .icons, img"):
        t.decompose()
    tags = ["p", "div", "li", "td"]
    paras = [clean_text(p.get_text(" ")) for p in zone.find_all(tags) if not p.find(tags)]
    paras = [p for p in paras if p]
    return "\n".join(dict.fromkeys(paras)) or clean_text(zone.get_text(" "))


def run(ctx: Context) -> list[dict]:
    urls = ctx.cfg["legacy"].get("custom_page_urls") or []
    if not urls:
        ctx.fail(DATASET, None, "لا توجد روابط صفحات مخصّصة للموقع القديم في config.yaml (legacy.custom_page_urls)")
        return []
    records = []
    for url in urls:
        try:
            html = ctx.get_html(DATASET, url)
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        det = parse_detail(html, url)
        text = parse_content_text(html)
        slug = slugify_en(urlparse(url).path)
        atts = []
        if ctx.cfg["sources"][DATASET].get("download_attachments") and det["attachment_urls"]:
            atts = download_attachments(ctx, DATASET, det["attachment_urls"], f"page_{slug}", det["title"] or slug, url)
        records.append(ctx.record(DATASET, record_key=slug, title=det["title"] or slug, source_url=url,
                                  data={"page_slug": slug, "title": det["title"], "text": text, "attachments": atts}))
    return records
