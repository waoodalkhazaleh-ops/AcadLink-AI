"""كشف التغييرات وكتابة changes_report.md

المقارنة لكل dataset تتم على record_key (مفتاح ثابت للسجل) و content_hash.
خط الأساس (baseline):
  - إذا كان نفس الفصل فيه نسخة سابقة من الـ dataset (تشغيل أسبوعي) → نقارن معها
  - وإلا → نقارن مع آخر فصل سابق موجود في data_collection/scraped/
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .metadata import TEAM_FIELDS
from .text import normalize_ar

TRACKING = set(TEAM_FIELDS) | {"record_key", "term", "collection_method", "content_hash", "source_site",
                               "override_id", "verified_by", "verified_on"}

DATASET_TITLES = {
    "departments": "أقسام الكلية",
    "course_schedule": "جريدة المواد والشعب",
    "academic_calendar": "التقويم الجامعي",
    "faculty_members": "أعضاء الهيئة التدريسية",
    "leadership": "العميد ورؤساء الأقسام",
    "department_governance": "مجالس الأقسام واللجان",
    "course_descriptions": "وصف المساقات",
    "study_plans": "الخطط الدراسية",
    "announcements": "الإعلانات والأخبار",
    "custom_pages": "صفحات الكلية/الجامعة الثابتة",
    "broken_links_check": "فحص روابط sources.json",
    "student_forms": "نماذج الطلبة",
    "department_pages": "صفحات القسم (البرنامج، الأهداف، القبول، الخطط)",
    "regulations": "الأنظمة والتعليمات الجامعية",
    "fees": "الرسوم الجامعية",
}


def _data(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k not in TRACKING}


def diff_records(old: list[dict], new: list[dict]) -> dict:
    o = {r["record_key"]: r for r in old}
    n = {r["record_key"]: r for r in new}
    added = [n[k] for k in n if k not in o]
    removed = [o[k] for k in o if k not in n]
    modified = []
    for k in n.keys() & o.keys():
        if n[k].get("content_hash") != o[k].get("content_hash"):
            od, nd = _data(o[k]), _data(n[k])
            fields = {}
            for f in sorted(set(od) | set(nd)):
                a, b = od.get(f), nd.get(f)
                same = (normalize_ar(a) == normalize_ar(b)) if isinstance(a, str) and isinstance(b, str) else a == b
                if not same:
                    fields[f] = (a, b)
            if fields:
                modified.append({"record_key": k, "record": n[k], "fields": fields})
    modified.sort(key=lambda m: m["record_key"])
    return {"added": added, "removed": removed, "modified": modified}


def find_baseline(store, dataset: str) -> tuple[list[dict] | None, str]:
    prev_runs = sorted((store.dir / "previous_runs").glob(f"{dataset}__*.json"))
    if prev_runs:
        p = prev_runs[-1]
        return json.loads(p.read_text(encoding="utf-8")), f"تشغيل سابق في نفس الفصل ({p.stem.split('__')[-1]})"
    prev = store.previous_term_dir()
    if prev and (prev / f"{dataset}.json").exists():
        return json.loads((prev / f"{dataset}.json").read_text(encoding="utf-8")), f"الفصل السابق ({prev.name})"
    return None, "لا يوجد خط أساس (أول جمع لهذا المصدر)"


def _short(v, n=90) -> str:
    if v is None:
        return "∅"
    s = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v)
    return s if len(s) <= n else s[:n] + "…"


def _label(rec: dict) -> str:
    for f in ("name", "role_holder_name", "course_code", "title", "event", "committee", "department_name", "url"):
        if rec.get(f):
            extra = rec.get("section") or rec.get("department_name") or rec.get("role")
            return f"{rec[f]}" + (f" — {extra}" if extra and extra != rec[f] else "")
    return rec["record_key"]


def highlights(dataset: str, d: dict) -> list[str]:
    """جمل مفهومة للتغييرات المهمة (دكتور جديد، رئيس قسم تغيّر، موعد انتقل...)."""
    out = []
    for m in d["modified"]:
        if "scraped_values" in m["fields"]:
            a, b = m["fields"]["scraped_values"]
            out.append(f"⚠️ الموقع غيّر معلومة عليها **تصحيح يدوي** ({m['record'].get('override_id')}): "
                       f"{_short(a, 60)} ← {_short(b, 60)} — راجعي إذا التصحيح لسا صحيح")
    if dataset == "faculty_members":
        out += [f"🆕 عضو هيئة تدريس جديد: **{r.get('name')}** ({r.get('department_name')}) — {r.get('position')}" for r in d["added"]]
        out += [f"➖ لم يعد مُدرجاً: **{r.get('name')}** ({r.get('department_name')})" for r in d["removed"]]
        for m in d["modified"]:
            if "position" in m["fields"]:
                a, b = m["fields"]["position"]
                out.append(f"🎓 تغيّرت رتبة **{m['record'].get('name')}**: {a} ← {b}")
    elif dataset == "leadership":
        for m in d["modified"]:
            if "role_holder_name" in m["fields"]:
                a, b = m["fields"]["role_holder_name"]
                out.append(f"🔄 تغيّر **{m['record'].get('role')}** ({m['record'].get('unit_name')}): {a} ← {b}")
        out += [f"🆕 منصب جديد مُدرج: {r.get('role')} ({r.get('unit_name')}): {r.get('role_holder_name')}" for r in d["added"]]
    elif dataset == "academic_calendar":
        for m in d["modified"]:
            dates = {k: v for k, v in m["fields"].items() if "date" in k or k in ("text", "cells")}
            if dates:
                out.append(f"📅 موعد تغيّر: **{m['record'].get('event') or m['record_key']}** — "
                           + "؛ ".join(f"{k}: {_short(a,40)} ← {_short(b,40)}" for k, (a, b) in dates.items()))
    elif dataset == "announcements":
        out += [f"📝 إعلان امتحانات جديد: **{r.get('title')}** ({r.get('date_iso') or 'بدون تاريخ'})"
                for r in d["added"] if "exams" in (r.get("topics") or [])]
    elif dataset == "regulations":
        out += [f"📜 تعليمات جديدة: **{r.get('title')}**" for r in d["added"]]
        out += [f"📜 تعديل على ملف تعليمات: **{m['record'].get('title')}**" for m in d["modified"] if "sha256" in m["fields"]]
    elif dataset == "fees":
        out += [f"💰 تغيّرت الرسوم: **{m['record'].get('title')}**" for m in d["modified"]]
    elif dataset == "course_schedule":
        if d["added"] or d["removed"]:
            out.append(f"📚 شُعب جديدة: {len(d['added'])} — شُعب محذوفة: {len(d['removed'])}")
        for m in d["modified"]:
            if "instructor" in m["fields"]:
                a, b = m["fields"]["instructor"]
                r = m["record"]
                out.append(f"👩‍🏫 تغيّر مدرّس {r.get('course_code')} {r.get('course_name')} ش{r.get('section')}: {a} ← {b}")
    return out


def write_report(store, results: dict, diffs: dict, failures: list[dict], term, run_started: str) -> Path:
    L: list[str] = []
    L.append(f"# تقرير التغييرات — {term.label_ar} (`{term.folder}`)\n")
    L.append(f"- وقت التشغيل: {run_started}")
    L.append(f"- طريقة تحديد الفصل: `{term.source}`")
    if getattr(store, "site_mode", None):
        L.append(f"- موقع الجامعة المستخدم: **{'القديم (SharePoint)' if store.site_mode == 'legacy' else 'الجديد (Next.js)'}** — {store.site_reason}")
    L.append("- كل السجلات المجمّعة آلياً حالتها `Pending` حتى تُراجع يدوياً.\n")

    L.append("## ملخص\n")
    L.append("| المصدر | الحالة | عدد السجلات | مُضاف | محذوف | مُعدّل | خط الأساس |")
    L.append("|---|---|---|---|---|---|---|")
    for ds, res in results.items():
        title = DATASET_TITLES.get(ds, ds)
        if res["status"] != "ok":
            L.append(f"| {title} | {res['status_ar']} | — | — | — | — | — |")
            continue
        d = diffs.get(ds)
        if d:
            L.append(f"| {title} | ✅ | {res['count']} | {len(d['added'])} | {len(d['removed'])} | {len(d['modified'])} | {d['baseline']} |")
        else:
            L.append(f"| {title} | ✅ | {res['count']} | — | — | — | — |")

    hl = [h for ds, d in diffs.items() for h in highlights(ds, d)]
    L.append("\n## أهم التغييرات\n")
    L += [f"- {h}" for h in hl] if hl else ["- لا توجد تغييرات مهمة مرصودة."]

    for ds, d in diffs.items():
        if not (d["added"] or d["removed"] or d["modified"]):
            continue
        L.append(f"\n## {DATASET_TITLES.get(ds, ds)} — التفاصيل\n")
        L.append(f"_خط الأساس: {d['baseline']}_\n")
        if d.get("site_changed"):
            L.append("> ⚠️ خط الأساس جُمع من **موقع مختلف** (الجامعة غيّرت الموقع)، فكثير من الإضافات/الحذف قد يكون بسبب اختلاف الموقعين وليس تغييراً حقيقياً.\n")
        if d["added"]:
            L.append(f"### ➕ أُضيف ({len(d['added'])})")
            L += [f"- {_label(r)}" for r in d["added"][:60]]
            if len(d["added"]) > 60:
                L.append(f"- … و{len(d['added']) - 60} أخرى (انظري {ds}.json)")
        if d["removed"]:
            L.append(f"### ➖ حُذف ({len(d['removed'])})")
            L += [f"- {_label(r)}" for r in d["removed"][:60]]
        if d["modified"]:
            L.append(f"### ✏️ تعدّل ({len(d['modified'])})")
            for m in d["modified"][:60]:
                ch = "؛ ".join(f"`{k}`: {_short(a)} ← {_short(b)}" for k, (a, b) in m["fields"].items())
                L.append(f"- {_label(m['record'])}: {ch}")

    changed_pages = [(u, m) for u, m in store.manifest.items() if m.get("changed_since_last_fetch")]
    if changed_pages:
        L.append("\n## صفحات تغيّر محتواها منذ آخر جلب (content hash)\n")
        L += [f"- {u}" for u, _ in changed_pages[:80]]

    broken = results.get("broken_links_check", {}).get("records") or []
    broken = [r for r in broken if not r.get("ok")]
    if broken:
        L.append("\n## روابط مصادر معطّلة في sources.json (للمراجعة — لم يُعدَّل أي ملف)\n")
        L.append("| المجلد | document_id | الحالة | الرابط |")
        L.append("|---|---|---|---|")
        for r in broken:
            L.append(f"| {r.get('team_folder')} | {r.get('team_document_id')} | {r.get('http_status') or r.get('error')} | {r.get('url')} |")

    L.append("\n## ما فشل وسبب الفشل\n")
    if failures:
        L.append("| المصدر | الرابط | السبب |")
        L.append("|---|---|---|")
        for f in failures:
            u = f.get("url") or "—"
            if len(u) > 110:
                u = u.split("&d=")[0] + "…" if "&d=" in u else u[:110] + "…"
            L.append(f"| {DATASET_TITLES.get(f['dataset'], f['dataset'])} | {u} | {f['reason']} |")
    else:
        L.append("- لا شيء ✅")

    p = store.dir / "changes_report.md"
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p


def now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")
