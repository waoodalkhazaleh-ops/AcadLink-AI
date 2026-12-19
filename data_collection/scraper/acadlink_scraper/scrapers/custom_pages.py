"""صفحات ثابتة مهمة تتغيّر أحياناً (رسوم الساعات المعتمدة، الامتحان الشامل لـ IT...).
الروابط في config.yaml → sources.custom_pages.urls
"""
from __future__ import annotations

from .common import Context, download_attachments, page_slug
from .generic_page import parse_generic_page

DATASET = "custom_pages"


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    records = []
    for url in src.get("urls", []):
        try:
            page = parse_generic_page(ctx.get_html(DATASET, url), url)
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not page["text"] and not page["tables"]:
            ctx.fail(DATASET, url, "الصفحة بدون محتوى نصي (ربما تُبنى بـ JavaScript)")
            continue
        attachments = []
        if src.get("download_attachments") and page["attachment_urls"]:
            attachments = download_attachments(ctx, DATASET, page["attachment_urls"], f"page_{page_slug(url)}",
                                               page["title"] or page_slug(url), url)
        data = {"page_slug": page_slug(url), "title": page["title"], "text": page["text"],
                "tables": page["tables"], "attachments": attachments}
        records.append(ctx.record(DATASET, record_key=page_slug(url), title=page["title"] or page_slug(url),
                                  source_url=url, data=data))
    return records
