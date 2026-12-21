"""رسوم الساعات المعتمدة — الدائرة المالية.

صفحة /ar/Departments/finance/Pages/hourfeesforundergraduate.aspx فيها عدة جداول:
  البكالوريوس / العادي ، البكالوريوس / موازي ، البكالوريوس / غير اردني ، رسم القبول والخدمات الجامعية
العناوين متعددة الصفوف (rowspan) → نجمع خلايا صفوف العنوان بالترتيب ونستخدمها كأسماء أعمدة
إذا كان عددها = عدد خلايا صف البيانات، وإلا نستخدم col_1, col_2...
افتراضياً نحتفظ بصفوف كليتنا فقط + الجداول العامة (بدون عمود كلية). القيم تُحفظ كما هي (بالدينار).
"""
from __future__ import annotations

import re

from ...text import clean_text, normalize_ar
from ..common import Context
from . import sp_main

DATASET = "fees"
_NUM = re.compile(r"^[\d.,]+$")


def _is_data_row(cells: list[str | None]) -> bool:
    nums = sum(1 for c in cells if c and _NUM.match(c))
    return nums >= 2


def parse_fee_tables(html: str) -> list[dict]:
    field = sp_main(html).select_one(".ms-rtestate-field") or sp_main(html)
    out = []
    for ti, table in enumerate(field.find_all("table")):
        rows = [[clean_text(c.get_text(" ")) for c in tr.find_all(["td", "th"])] for tr in table.find_all("tr")]
        rows = [r for r in rows if any(r)]
        if not rows:
            continue
        title = rows[0][0]
        first_data = next((i for i, r in enumerate(rows) if _is_data_row(r)), None)
        if first_data is None:
            continue
        header_cells = [c for r in rows[1:first_data] for c in r if c and not c.startswith("(")]
        for r in rows[first_data:]:
            if not _is_data_row(r):
                continue
            cols = header_cells if len(header_cells) == len(r) else [f"col_{i + 1}" for i in range(len(r))]
            values = dict(zip(cols, r))
            has_college = "الكلية" in cols
            out.append({"table_index": ti + 1, "table_title": title, "values": values,
                        "college": values.get("الكلية"), "specialization": values.get("التخصص"),
                        "program_row": None if has_college else r[0], "has_college_column": has_college,
                        "columns_matched_header": cols is header_cells})
    return out


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    kw = [normalize_ar(k) for k in ctx.cfg["college"]["keywords_ar"]]
    records = []
    for url in ctx.cfg["legacy"]["fees_urls"]:
        try:
            rows = parse_fee_tables(ctx.get_html(DATASET, url, "fees_" + url.rsplit("/", 1)[-1]))
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, url, str(e))
            continue
        if not rows:
            ctx.fail(DATASET, url, "لم أجد جداول رسوم قابلة للقراءة")
            continue
        for r in rows:
            if src.get("only_our_college", True) and r["has_college_column"]:
                if not any(k in normalize_ar(r["college"] or "") for k in kw):
                    continue
            label = r["specialization"] or r["program_row"] or "صف"
            key = f"{normalize_ar(r['table_title'])}-{normalize_ar(r['college'] or '')}-{normalize_ar(label)}"
            notes = None if r["columns_matched_header"] else "لم تتطابق أسماء الأعمدة مع عدد الخلايا — راجعي col_N يدوياً"
            records.append(ctx.record(DATASET, record_key=key, title=f"{r['table_title']}: {label}", source_url=url,
                                      data={**r, "currency": "JOD"}, notes=notes))
    return records
