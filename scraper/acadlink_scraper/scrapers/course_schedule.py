"""جريدة المواد والشعب (web2 — نظام التسجيل).

الصفحة الرئيسية فيها قائمة كليات؛ عند الضغط على "بحث" يرسل JavaScript طلب
POST (AJAX) إلى mat_program_hash_fac_no.jsp. نحن نرسل نفس الطلب مباشرة:
    excel_flg=1 & fac_no_list=9 & sec_no_list=0   → كل شعب كلية IT

ملاحظات على شكل الجدول (من الاستكشاف):
- عمود "الوقت" فيه خليتان (بداية/نهاية) → 11 خلية لكل صف.
- رمز المادة يظهر فقط في أول شعبة؛ الشعب التالية خليتها فاضية → نكمّلها من السطر السابق
  (فقط إذا اسم المادة نفسه، وإلا نتركها null).
- آخر صف "المجموع" = عدد الشعب الرسمي → نقارنه بعدد ما استخرجناه.
"""
from __future__ import annotations

import re

from ..term import term_from_header
from ..text import clean_text, normalize_ar
from .common import Context, soup_of

DATASET = "course_schedule"
DAY_MAP = {"حد": "الأحد", "ثن": "الاثنين", "ثل": "الثلاثاء", "ربع": "الأربعاء", "خم": "الخميس", "خمس": "الخميس",
           "جم": "الجمعة", "جمع": "الجمعة", "سب": "السبت", "سبت": "السبت"}
NOT_ASSIGNED = {"س", "-", "—"}       # الموقع يكتب "س" مكان المدرّس الذي لم يُحدَّد


def to_24h(t: str | None) -> str | None:
    if not t:
        return None
    m = re.match(r"^\s*(\d{1,2})[.:](\d{2})\s*(AM|PM)\s*$", t, re.I)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3).upper()
    if ap == "PM" and h != 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}"


def split_mode(raw: str | None) -> dict:
    """عمود "ملاحظات" في الموقع يخلط ثلاث معلومات: الفئة ونوع التدريس وحالة الشعبة.
    مثال: "خاصة بالطلبة المستجدين .وجاهي مغلقة"."""
    text = raw or ""
    closed = "مغلقة" in text
    text = text.replace("مغلقة", "").strip()
    audience, _, mode = text.rpartition(" .")
    return {"delivery_mode": clean_text(mode), "audience": clean_text(audience), "is_closed": closed}


def parse_schedule(html: str) -> tuple[list[dict], int | None]:
    """يرجع (الصفوف، العدد الرسمي من صف المجموع)."""
    soup = soup_of(html)
    table = soup.find("table", id="REDANDBLACK") or soup.find("table")
    if table is None:
        return [], None
    rows, official_total = [], None
    prev_code, prev_name = None, None
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        texts = [clean_text(c.get_text(" ")) for c in cells]
        # ملاحظة: الموقع يفتح <thead> ولا يغلقه، فلا نعتمد على thead لتمييز العناوين
        if not texts or all(c.name == "th" and c.get("scope") == "col" for c in cells):
            continue
        if texts[0] == "المجموع":
            nums = re.findall(r"\d+", " ".join(t for t in texts[1:] if t))
            official_total = int(nums[0]) if nums else None
            continue
        if len(texts) < 10:
            continue
        code = texts[0] if texts[0] and texts[0].isdigit() else None
        name = texts[1]
        if code is None and prev_code and name and normalize_ar(name) == normalize_ar(prev_name):
            code = prev_code
        prev_code, prev_name = code, name
        days_raw = texts[6]
        rows.append({
            "course_code": code,
            "course_name": name,
            "section": texts[2],
            "credit_hours": int(texts[3]) if texts[3] and texts[3].isdigit() else texts[3],
            "time_start": texts[4],
            "time_end": texts[5],
            "time_start_24h": to_24h(texts[4]),
            "time_end_24h": to_24h(texts[5]),
            "days_raw": days_raw,
            "days": [DAY_MAP.get(d, d) for d in (days_raw or "").split()],
            "instructor": None if texts[7] in NOT_ASSIGNED else texts[7],
            "room": texts[8],
            **split_mode(texts[9]),
            "remarks": texts[10] if len(texts) > 10 else None,
        })
    return rows, official_total


def page_header_text(html: str) -> str:
    return clean_text(soup_of(html).get_text(" ")) or ""


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    fac = str(ctx.cfg["college"]["web2_faculty_no"])
    main_html = ctx.get_html(DATASET, src["url"], "mat_program_main")
    r = ctx.session.post(src["ajax_url"], {"excel_flg": "1", "fac_no_list": fac, "sec_no_list": "0"})
    ctx.store.save_raw(DATASET, src["ajax_url"] + f"?fac_no_list={fac}", r.text, f"schedule_fac{fac}")
    rows, total = parse_schedule(r.text)
    if not rows:
        ctx.fail(DATASET, src["ajax_url"], "الجدول رجع فاضي أو تغيّر شكله — لم يُستخرج أي صف")
        return []
    if total is not None and total != len(rows):
        ctx.fail(DATASET, src["ajax_url"], f"تحذير: صف المجموع يقول {total} شعبة لكن استُخرج {len(rows)}")

    dept_names = {d.get("web2_code"): d.get("web2_name") for d in ctx.departments if d.get("web2_code")}
    header = page_header_text(main_html)
    m = re.search(r"الفصل[^0-9]{0,30}\d{4}\s*/\s*\d{4}", header)
    semester_label = m.group(0) if m else None
    page_term = term_from_header(header)
    if page_term and page_term.folder != ctx.term.folder:
        ctx.fail(DATASET, src["url"], f"تحذير: الجريدة المنشورة للفصل {page_term.folder} لكن التشغيل محفوظ باسم {ctx.term.folder}")

    records, seen = [], {}
    for row in rows:
        dcode = row["course_code"][:3] if row["course_code"] else None
        row["department_code"] = dcode
        row["department_name"] = dept_names.get(dcode)
        row["semester_label"] = semester_label
        key = f"{row['course_code'] or 'UNKNOWN-' + normalize_ar(row['course_name'])}-S{row['section']}"
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key += f"-{seen[key]}"
        notes = None if row["course_code"] else "رمز المادة غير موجود في الصف ولم يمكن إكماله من الصف السابق"
        records.append(ctx.record(
            DATASET, record_key=key,
            title=f"{row['course_code'] or ''} {row['course_name']} - شعبة {row['section']}".strip(),
            source_url=src["url"], data=row, notes=notes))
    return records
