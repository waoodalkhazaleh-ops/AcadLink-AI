"""نماذج الطلبة (DOC/DOCX/PDF) — صفحة "نماذج القسم" لكل قسم + صفحة نماذج الكلية.
تُنزّل الملفات إلى documents/ بأسماء إنجليزية، وتُسجّل metadata لكل ملف.
⚠️ معطّل افتراضياً في config.yaml (يحتاج موافقة الفريق): sources.student_forms.enabled
"""
from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

from ...text import clean_text
from ..common import Context, download_attachments, find_attachments
from . import sp_main

DATASET = "student_forms"


def parse_forms(html: str, url: str) -> list[dict]:
    field = sp_main(html).select_one(".ms-rtestate-field") or sp_main(html)
    out = []
    for u in find_attachments(field, url):
        a = field.find("a", href=lambda h: h and unquote(h.strip()) in unquote(u))
        label = clean_text(a.get_text(" ")) if a else None
        out.append({"label": label or unquote(PurePosixPath(urlparse(u).path).name), "url": u})
    return out


def run(ctx: Context) -> list[dict]:
    pages = [(d.get("web2_code") or d["department_slug"], d["department_name"], d["forms_url"])
             for d in ctx.departments if d.get("forms_url")]
    if ctx.cfg["legacy"].get("college_forms_url"):
        pages.append(("college", "الكلية", ctx.cfg["legacy"]["college_forms_url"]))
    for extra in ctx.cfg["legacy"].get("extra_forms_pages") or []:
        pages.append((extra["name"], extra["label"], extra["url"]))
    records = []
    for code, owner, url in pages:
        try:
            forms = parse_forms(ctx.get_html(DATASET, url, f"forms_{code}"), url)
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        for i, f in enumerate(forms, 1):
            saved = download_attachments(ctx, DATASET, [f["url"]], f"form_{code}_{i}", f["label"], url)
            records.append(ctx.record(DATASET, record_key=f"{code}-{unquote(urlparse(f['url']).path)}", title=f["label"],
                                      source_url=f["url"], file_name=saved[0]["file_name"] if saved else None,
                                      data={"owner": owner, "form_label": f["label"], "page_url": url,
                                            "sha256": saved[0]["sha256"] if saved else None}))
    return records
