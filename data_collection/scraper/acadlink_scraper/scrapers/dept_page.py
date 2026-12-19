"""تحليل صفحة القسم (مشترك بين leadership و department_governance).

الصفحة مقسومة لأقسام <div class="dept-section"> لكل واحد عنوان
.section-heading-label مثل: نبذة عن القسم / كلمة رئيس القسم / مجلس القسم / اللجان / معلومات الاتصال.
"""
from __future__ import annotations

import re

from ..text import clean_text, normalize_ar, strip_title
from .common import parse_table, soup_of


def parse_sections(html: str) -> dict[str, dict]:
    soup = soup_of(html)
    out = {}
    for sec in soup.select(".dept-section"):
        lab = sec.select_one(".section-heading-label")
        label = clean_text(lab.get_text()) if lab else (sec.get("id") or "section")
        tables = [parse_table(t) for t in sec.find_all("table")]
        body = sec.select_one(".quote-card-body") or sec
        paras = [clean_text(p.get_text(" ")) for p in body.find_all("p")]
        paras = [p for p in paras if p]
        text = "\n".join(paras) if paras else None
        if not tables and not text:
            t = sec.get_text(" ")
            text = clean_text(t.replace(label or "", "", 1)) if t else None
        out[label] = {"id": sec.get("id"), "tables": tables, "text": text, "paragraphs": paras}
    return out


def find_section(sections: dict, *keywords: str) -> dict | None:
    for label, s in sections.items():
        n = normalize_ar(label)
        if all(normalize_ar(k) in n for k in keywords):
            return s
    return None


def head_from_council(sections: dict) -> str | None:
    s = find_section(sections, "مجلس القسم")
    if not s or not s["tables"]:
        return None
    for row in s["tables"][0]:
        vals = list(row.values())
        role = " ".join(v for v in vals[1:] if v)
        if "رئيس القسم" in role:
            return vals[0]
    return None


def head_word_signature(sections: dict) -> str | None:
    """آخر فقرة في "كلمة رئيس القسم" إذا كانت قصيرة وتبدأ بـ "د." (توقيع)."""
    s = find_section(sections, "كلمة", "رئيس")
    if not s or not s["paragraphs"]:
        return None
    last = s["paragraphs"][-1]
    if len(last) <= 60 and re.match(r"^(أ\.\s*د|ا\.\s*د|د)\.", last):
        return last
    return None


def same_person(a: str | None, b: str | None) -> bool:
    """مقارنة تقريبية: كل كلمات الاسم الأقصر موجودة في الأطول (بعد التوحيد وحذف اللقب)."""
    if not a or not b:
        return False
    wa = normalize_ar(strip_title(a)).split()
    wb = normalize_ar(strip_title(b)).split()
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    lj = " ".join(long_)
    return all(w in lj for w in short)
