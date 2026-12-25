"""التقويم الجامعي — الموقع القديم: /ar/pages/academiccalendar.aspx

الصفحة ASP.NET (WebForms): الاختيار يعمل "postback" = إرسال الفورم كامل للسيرفر.
نعيد نفس الخطوات اللي يعملها المتصفح، بطلبات عادية:
  1) GET الصفحة → نقرأ كل الحقول المخفية (__VIEWSTATE ...)
  2) POST: نختار السنة (__EVENTTARGET = قائمة السنة) → السيرفر يعبّي قائمة الدرجة
  3) POST: نختار الدرجة ونضغط "عرض" → ترجع الجداول
الجداول بالترتيب: الفصل الأول، الفصل الثاني، الفصل الصيفي (الصيفي قد يكون فاضي).
"""
from __future__ import annotations

from bs4 import BeautifulSoup

from ...text import clean_text, normalize_ar
from ..common import Context, parse_ar_date
from . import sp_main

DATASET = "academic_calendar"
SEMESTERS = ["الفصل الأول", "الفصل الثاني", "الفصل الصيفي"]


def form_fields(html: str) -> dict:
    """كل حقول الفورم كما يرسلها المتصفح (بدون أزرار)."""
    soup = BeautifulSoup(html, "lxml")
    form = soup.find("form") or soup
    data = {}
    for el in form.find_all(["input", "select", "textarea"]):
        name = el.get("name")
        if not name:
            continue
        if el.name == "input":
            if el.get("type", "text").lower() in ("submit", "button", "image", "reset"):
                continue
            if el.get("type", "").lower() in ("checkbox", "radio") and not el.has_attr("checked"):
                continue
            data[name] = el.get("value", "")
        elif el.name == "select":
            opt = el.find("option", selected=True) or el.find("option")
            data[name] = opt.get("value", opt.get_text()) if opt else ""
        else:
            data[name] = el.get_text()
    return data


def find_controls(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    y = soup.select_one("select[name$=ddSearch]")
    d = soup.select_one("select[name$=ddDegree]")
    b = soup.select_one("input[name$=btnView]")
    return {"year": y["name"] if y else None, "degree": d["name"] if d else None,
            "button": (b["name"], b.get("value", "")) if b else None,
            "degree_options": [o.get("value", o.get_text()).strip() for o in d.find_all("option")] if d else [],
            "years": sorted({o.get("value", "").strip() for o in y.find_all("option") if o.get("value", "").strip().isdigit()}) if y else []}


def parse_calendar_tables(html: str) -> list[dict]:
    main = sp_main(html)
    out = []
    for ti, table in enumerate(main.select("table.course-list-table")):
        for tr in table.find_all("tr"):
            if tr.find_parent("thead"):
                continue
            cells = [clean_text(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
            if not cells or not cells[0]:
                continue
            event = cells[0].strip("_ ").strip()
            out.append({"event": event, "event_en": None,
                        "start_date": parse_ar_date(cells[1]) if len(cells) > 1 else None,
                        "end_date": parse_ar_date(cells[2]) if len(cells) > 2 else None,
                        "start_date_raw": cells[1] if len(cells) > 1 else None,
                        "end_date_raw": cells[2] if len(cells) > 2 else None,
                        "semester_index": ti + 1,
                        "semester_name": SEMESTERS[ti] if ti < len(SEMESTERS) else f"جدول {ti + 1}"})
    return out


def run(ctx: Context) -> list[dict]:
    url = ctx.cfg["legacy"]["calendar_url"]
    year = str(ctx.term.start_year)
    degrees = ctx.cfg["legacy"].get("calendar_degrees", ["بكالوريوس"])
    # قائمة السنوات ترجع فاضية أحياناً (الموقع على أكثر من سيرفر، وبعضها معطّل) → نعيد المحاولة 3 مرات
    for _ in range(3):
        page = ctx.session.get(url).text
        c = find_controls(page)
        if c["years"]:
            break
    if not c["year"] or not c["degree"]:
        ctx.fail(DATASET, url, "لم أجد قائمتي السنة/الدرجة في صفحة التقويم (ربما تغيّر التصميم)")
        return []
    if not c["years"]:
        ctx.fail(DATASET, url, "قائمة السنوات فاضية على موقع الجامعة (الصفحة معطّلة من طرفهم حالياً) — "
                               "البيانات اليدوية للتقويم بتضل مستخدمة لحد ما ترجع")
        return []
    if year not in c["years"]:
        ctx.fail(DATASET, url, f"السنة {year} غير موجودة في قائمة السنوات ({', '.join(c['years'])})")
        return []
    data = form_fields(page)
    data.update({c["year"]: year, "__EVENTTARGET": c["year"], "__EVENTARGUMENT": ""})
    after_year = ctx.session.post(url, data).text
    c2 = find_controls(after_year)
    records = []
    for degree in degrees:
        if degree not in c2["degree_options"]:
            ctx.fail(DATASET, url, f"الدرجة '{degree}' غير موجودة (الخيارات: {c2['degree_options']})")
            continue
        data = form_fields(after_year)
        data.update({c2["year"]: year, c2["degree"]: degree, "__EVENTTARGET": "", "__EVENTARGUMENT": ""})
        if c2["button"]:
            data[c2["button"][0]] = c2["button"][1]
        html = ctx.session.post(url, data).text
        ctx.store.save_raw(DATASET, f"{url}#year={year}&degree={degree}", html, f"calendar_{year}_{degree}")
        events = parse_calendar_tables(html)
        if not events:
            ctx.fail(DATASET, url, f"التقويم {year} ({degree}) رجع بدون أحداث")
            continue
        seen = {}
        for ev in events:
            base = f"{normalize_ar(degree)}-S{ev['semester_index']}-{normalize_ar(ev['event'])[:70]}"
            seen[base] = seen.get(base, 0) + 1
            key = base + (f"-{seen[base]}" if seen[base] > 1 else "")
            records.append(ctx.record(DATASET, record_key=key, title=ev["event"], source_url=url,
                                      academic_year=f"{year}/{int(year) + 1}",
                                      data={**ev, "level_name": degree, "academic_year_start": int(year)}))
    return records
