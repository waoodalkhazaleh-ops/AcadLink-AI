"""صفحات ثابتة — الموقع القديم. الروابط في config.yaml → legacy.custom_page_urls"""
from __future__ import annotations

from urllib.parse import urlparse

from ...text import slugify_en
from ..common import Context, download_attachments
from .department_governance import parse_text_page
from .announcements import parse_detail

DATASET = "custom_pages"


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
        text = parse_text_page(html)
        slug = slugify_en(urlparse(url).path)
        atts = []
        if ctx.cfg["sources"][DATASET].get("download_attachments") and det["attachment_urls"]:
            atts = download_attachments(ctx, DATASET, det["attachment_urls"], f"page_{slug}", det["title"] or slug, url)
        records.append(ctx.record(DATASET, record_key=slug, title=det["title"] or slug, source_url=url,
                                  data={"page_slug": slug, "title": det["title"], "text": text, "attachments": atts}))
    return records
