"""التصحيحات اليدوية (manual_overrides.yaml) — تُطبّق بعد كل جمع.

الفكرة: الـ scraping هو المصدر الأساسي، لكن موقع الجامعة أحياناً فيه معلومة غلط أو متضاربة.
الفريق يكتب الحقيقة المؤكدة هنا مرة واحدة، والكود يطبّقها كل مرة بعد الجمع:
  - السجل يأخذ verification_status = "Verified"
  - القيمة اللي جابها الـ scraper تنحفظ في scraped_values (للمقارنة)
  - إذا الموقع غيّر لاحقاً القيمة الأصلية → يظهر تنبيه في التقرير (ما بنمسح التصحيح)

أنواع التصحيح:
  set      : غيّر حقولاً في سجلات موجودة (match → set)
  replace  : احذف السجلات المطابقة وضع بدلها سجلات من الفريق (مثلاً لجان القسم)
  add      : أضف سجلات غير موجودة بالموقع
  remove   : احذف سجلات غلط (مثلاً عضو غادر القسم والموقع لم يتحدّث)
"""
from __future__ import annotations

import logging
from pathlib import Path

import yaml

from .metadata import TEAM_FIELDS, make_record
from .text import content_hash, normalize_ar

log = logging.getLogger(__name__)
TRACKING = set(TEAM_FIELDS) | {"record_key", "term", "collection_method", "content_hash", "source_site",
                               "override_id", "verified_by", "verified_on"}
# ملاحظة: scraped_values داخل الـ hash عمداً → إذا الموقع غيّر قيمة عليها تصحيح، السجل يظهر "معدّل"


def load_overrides(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data.get("overrides") or []


def _matches(rec: dict, match: dict) -> bool:
    for k, v in (match or {}).items():
        rv = rec.get(k)
        if isinstance(v, str) and isinstance(rv, str):
            if normalize_ar(v) != normalize_ar(rv):
                return False
        elif str(rv) != str(v):
            return False
    return True


def _verified(rec: dict, ov: dict) -> None:
    rec["verification_status"] = "Verified"
    rec["override_id"] = ov.get("id")
    rec["verified_by"] = ov.get("verified_by")
    rec["verified_on"] = str(ov.get("verified_on") or "")
    note = ov.get("note")
    if note:
        rec["notes"] = f"تصحيح يدوي: {note}" + (f" | {rec['notes']}" if rec.get("notes") and "تصحيح يدوي" not in rec["notes"] else "")


def apply_overrides(dataset: str, records: list[dict], overrides: list[dict], *, term, authority: str,
                    category: str) -> tuple[list[dict], list[dict]]:
    """يرجع (السجلات بعد التصحيح، قائمة ملاحظات/تحذيرات للتقرير)."""
    notes = []
    for ov in overrides:
        if ov.get("dataset") != dataset:
            continue
        kind = ov.get("type", "set")
        match = ov.get("match") or {}
        hits = [r for r in records if _matches(r, match)] if match else []
        if kind == "set":
            if not hits:
                notes.append({"override": ov.get("id"), "dataset": dataset,
                              "message": f"التصحيح {ov.get('id')} لم يطابق أي سجل (match={match}) — ربما تغيّر المفتاح"})
                continue
            for r in hits:
                # السجلات تُجمع من جديد كل تشغيل، فالقيمة الحالية = قيمة الموقع
                r["scraped_values"] = {k: r.get(k) for k in ov["set"]}
                for k, v in ov["set"].items():
                    r[k] = v
                _verified(r, ov)
                r["content_hash"] = content_hash({k: v for k, v in r.items() if k not in TRACKING})
        elif kind in ("replace", "add"):
            if kind == "replace":
                if not hits:
                    notes.append({"override": ov.get("id"), "dataset": dataset,
                                  "message": f"التصحيح {ov.get('id')}: لم توجد سجلات من الموقع لاستبدالها — أُضيفت سجلات الفريق فقط"})
                replaced_from_site = [{k: v for k, v in r.items() if k in ("record_key", "title", "document_title")}
                                      for r in hits]
                records = [r for r in records if r not in hits]
            for i, item in enumerate(ov.get("records") or []):
                item = dict(item)
                key = item.pop("record_key", None) or f"{ov.get('id')}-{i + 1}"
                title = item.pop("title", None) or key
                src = item.pop("source_url", None) or ov.get("source_url")
                rec = make_record(dataset=dataset, record_key=key, data={**match, **item}, title=title,
                                  category=category, source_url=src, term=term, source_authority=authority)
                rec["collection_method"] = "manual_override"
                _verified(rec, ov)
                if kind == "replace":
                    rec["replaced_site_records"] = len(replaced_from_site)
                records.append(rec)
        elif kind == "remove":
            if not hits:
                notes.append({"override": ov.get("id"), "dataset": dataset,
                              "message": f"التصحيح {ov.get('id')} (حذف) لم يطابق أي سجل — ربما الموقع تحدّث وحذفه بنفسه"})
            records = [r for r in records if r not in hits]
        else:
            notes.append({"override": ov.get("id"), "dataset": dataset, "message": f"نوع تصحيح غير معروف: {kind}"})
    return records, notes
