"""التقويم الجامعي — https://aabu.edu.jo/ar/calendar

الصفحة فيها اختيار "السنة" و"الدرجة العلمية" وزر "عرض التقويم". عند الضغط، الصفحة
تطلب البيانات من رابط داخلي يرجّع JSON (اكتُشف من طلبات الشبكة في 2026-12-16):

    /api/proxy/ingres/university_calendar?param1=<سنة بداية العام>&param2=<الدرجة>
        param1: 2026 = العام الجامعي 2026/2027
        param2: 1 = بكالوريوس، 2 = ماجستير

كل حدث فيه: ar_events, events (إنجليزي), start_date, end_date, semester_id, seq_no ...
seq_no رقم ثابت للحدث → نستخدمه كمفتاح، فإذا تغيّر تاريخ حدث يظهر في التقرير "موعد انتقل".

احتياط: إذا الـ API فشل، نعرض الصفحة بـ Playwright ونقرأ الجدول (الحدث/من/الى).
"""
from __future__ import annotations

import json
import re

from ..text import clean_text, normalize_ar
from .common import Context, main_content, parse_ar_date, parse_table, soup_of

DATASET = "academic_calendar"
LEVELS = {1: "بكالوريوس", 2: "ماجستير"}
SEMESTERS = {1: "الفصل الأول", 2: "الفصل الثاني", 3: "الفصل الصيفي"}


def _date(v: str | None) -> str | None:
    if not v:
        return None
    m = re.match(r"(\d{4}-\d{2}-\d{2})", v)
    return m.group(1) if m else None


def parse_calendar_api(payload: str | dict) -> list[dict]:
    data = json.loads(payload) if isinstance(payload, str) else payload
    if not isinstance(data, dict) or not data.get("success"):
        return []
    out = []
    for e in data.get("data") or []:
        sem = e.get("semester_id")
        lvl = e.get("level")
        out.append({
            "event": clean_text(e.get("ar_events")),
            "event_en": clean_text(e.get("events")),
            "start_date": _date(e.get("start_date")),
            "end_date": _date(e.get("end_date")),
            "semester_id": sem,
            "semester_name": SEMESTERS.get(sem),
            "academic_year_start": e.get("ac_year"),
            "level": lvl,
            "level_name": LEVELS.get(lvl),
            "seq_no": e.get("seq_no"),
            "priority": e.get("priority"),
        })
    return out


def parse_calendar_html(html: str) -> list[dict]:
    """احتياط: جدول الصفحة بعد العرض (أعمدة: الحدث | من | الى)."""
    content = main_content(soup_of(html))
    rows = []
    for table in content.find_all("table"):
        for r in parse_table(table):
            vals = list(r.values())
            if not vals or not vals[0]:
                continue
            rows.append({"event": vals[0], "event_en": None,
                         "start_date": parse_ar_date(vals[1]) if len(vals) > 1 else None,
                         "end_date": parse_ar_date(vals[2]) if len(vals) > 2 else None,
                         "semester_id": None, "semester_name": None, "academic_year_start": None,
                         "level": None, "level_name": None, "seq_no": None, "priority": None})
    return rows


def run(ctx: Context) -> list[dict]:
    src = ctx.cfg["sources"][DATASET]
    year = ctx.term.start_year
    records = []
    for level in src.get("levels", [1]):
        api = f"{src['api_url']}?param1={year}&param2={level}"
        events = []
        try:
            r = ctx.session.get(api, expect_html=False)
            ctx.store.save_raw(DATASET, api, r.text, f"calendar_api_{year}_level{level}")
            events = parse_calendar_api(r.text)
            if not events:
                ctx.fail(DATASET, api, "الـ API رجّع قائمة فاضية أو success=false")
        except Exception as e:  # noqa: BLE001
            ctx.fail(DATASET, api, f"API التقويم: {e}")
        if not events and src.get("fallback_render", True):
            try:
                html = ctx.session.render(src["url"]).text
                ctx.store.save_raw(DATASET, src["url"], html, "calendar_page_rendered")
                events = parse_calendar_html(html)
                if events:
                    ctx.fail(DATASET, src["url"], "تحذير: استُخدمت نسخة الصفحة بدل الـ API (بدون seq_no)")
            except Exception as e:  # noqa: BLE001
                ctx.fail(DATASET, src["url"], f"عرض الصفحة احتياطياً فشل: {e}")
        if not events:
            ctx.fail(DATASET, api, f"لم يُستخرج أي حدث للتقويم {year}/{year + 1} ({LEVELS.get(level, level)})")
            continue
        seen = {}
        for ev in events:
            base = f"L{level}-{ev['seq_no']}" if ev["seq_no"] is not None else f"L{level}-{normalize_ar(ev['event'])[:60]}"
            seen[base] = seen.get(base, 0) + 1
            key = base + (f"-{seen[base]}" if seen[base] > 1 else "")
            records.append(ctx.record(DATASET, record_key=key, title=ev["event"] or ev["event_en"] or key,
                                      source_url=src["url"], academic_year=f"{year}/{year + 1}",
                                      language="ar/en" if ev["event_en"] else "ar",
                                      data={**ev, "api_url": api}))
    return records
