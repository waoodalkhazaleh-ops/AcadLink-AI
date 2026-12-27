"""المنسّق الرئيسي: يحدد الفصل، يشغّل كل scraper لحاله (فشل واحد لا يوقف الباقي)،
يكتب المخرجات، يقارن مع خط الأساس، يكتب changes_report.md، ثم يستدعي RAG hook.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib
import json
import logging
import traceback
from pathlib import Path

import yaml

from . import rag_hook
from .diff import diff_records, find_baseline, now_str, write_report
from .http import PoliteSession
from .scrapers.common import Context
from .corpus import build_corpus
from .overrides import apply_overrides, load_overrides
from .site import detect_site
from .storage import TermStore
from .term import parse_term, term_from_date, term_from_header

log = logging.getLogger("acadlink_scraper")

# الترتيب مهم: departments أولاً لأن غيرها يعتمد عليه
ORDER = ["departments", "course_schedule", "academic_calendar", "faculty_members", "leadership",
         "department_governance", "course_descriptions", "study_plans", "announcements",
         "department_pages", "custom_pages", "student_forms", "regulations", "fees", "broken_links_check"]
NEEDS_DEPARTMENTS = {"course_schedule", "faculty_members", "leadership", "department_governance",
                     "course_descriptions", "student_forms", "department_pages"}


def load_config(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def setup_logging(log_file: Path | None = None) -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in root.handlers):
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    if log_file:
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)


def detect_term(session: PoliteSession, cfg: dict, override: str | None):
    if override:
        return parse_term(override), None
    url = cfg["sources"]["course_schedule"]["url"]
    try:
        html = session.get(url).text
        t = term_from_header(html)
        if t:
            return t, html
        log.warning("لم أجد عنوان الفصل في %s — سأقدّر الفصل من التاريخ", url)
    except Exception as e:  # noqa: BLE001
        log.warning("تعذّر جلب صفحة الجريدة لتحديد الفصل (%s) — سأقدّر من التاريخ", e)
    return term_from_date(), None


def is_due(store: TermStore, dataset: str, src: dict, min_days: float) -> bool:
    days = store.days_since(dataset)
    if days is None:
        return True
    return src.get("frequency", "per_term") == "weekly" and days >= min_days


def _build_corpus(cfg: dict, base_dir: Path, term_dir: Path | None, site: str | None) -> dict:
    out = (base_dir / cfg["project"].get("corpus_dir", "../corpus")).resolve()
    cache = (base_dir / cfg["project"].get("static_text_cache", "../static_text_cache")).resolve()
    team_root = (base_dir / cfg["project"]["team_sources_root"]).resolve()
    kb = build_corpus(term_dir, team_root, out, cache_dir=cache, site=site,
                      include_questions=bool(cfg["project"].get("include_team_questions", False)))
    ch = kb["changes"]
    if ch["added"] or ch["removed"] or ch["modified"]:
        rag_hook.on_knowledge_base_updated(out, ch)
    return kb


def build_kb_only(config_path: Path, term: str | None = None) -> int:
    """إعادة بناء الـ corpus من آخر بيانات محفوظة بدون scraping (مثلاً بعد ما الفريق أضاف ملفات).
    إذا ما في scraping بعد، يُبنى من داتا الفريق فقط."""
    base_dir = config_path.parent.resolve()
    cfg = load_config(config_path)
    setup_logging()
    out_root = (base_dir / cfg["project"]["output_root"]).resolve()
    terms = sorted(p for p in out_root.iterdir() if p.is_dir() and p.name[:4].isdigit()) if out_root.exists() else []
    if term:
        terms = [p for p in terms if p.name == term]
    tdir = terms[-1] if terms else None
    if tdir is None:
        print("تنبيه: لا توجد بيانات scraping بعد — سيُبنى الـ corpus من داتا الفريق فقط")
    kb = _build_corpus(cfg, base_dir, tdir, (_load_summary(tdir) if tdir else {}).get("site"))
    print(json.dumps(kb["manifest"], ensure_ascii=False, indent=2))
    return 0


def _load_summary(tdir: Path) -> dict:
    p = tdir / "last_run_summary.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def run(config_path: Path, term_override: str | None = None, only: list[str] | None = None,
        force: bool = False) -> int:
    base_dir = config_path.parent.resolve()
    cfg = load_config(config_path)
    setup_logging()
    started = now_str()
    session = PoliteSession(cfg)
    try:
        term, sched_html = detect_term(session, cfg, term_override)
        out_root = (base_dir / cfg["project"]["output_root"]).resolve()
        store = TermStore(out_root, term.folder)
        setup_logging(store.dir / "logs" / f"run_{dt.datetime.now():%Y%m%d_%H%M%S}.log")
        log.info("الفصل: %s (%s) — المخرجات في %s", term.label_ar, term.source, store.dir)
        site_mode, site_reason = detect_site(session, cfg)
        store.site_mode, store.site_reason = site_mode, site_reason
        log.info("موقع الجامعة: %s (%s)", site_mode, site_reason)
        ctx = Context(cfg=cfg, session=session, store=store, term=term, base_dir=base_dir)
        if sched_html:
            ctx.page_cache[cfg["sources"]["course_schedule"]["url"]] = sched_html
            store.save_raw("course_schedule", cfg["sources"]["course_schedule"]["url"], sched_html, "mat_program_main")
        if term.source == "date_estimate":
            ctx.fail("course_schedule", cfg["sources"]["course_schedule"]["url"],
                     f"تحذير: الفصل ({term.folder}) مُقدّر من التاريخ وليس من الموقع — تأكدي منه أو استخدمي --term")

        ov_path = base_dir / cfg["project"].get("overrides_file", "manual_overrides.yaml")
        overrides = load_overrides(ov_path)
        ov_hash = hashlib.sha256(ov_path.read_bytes()).hexdigest() if ov_path.exists() else ""
        # إذا تعدّل ملف التصحيحات → نعيد جمع الـ datasets المذكورة فيه حتى يتطبّق التعديل
        ov_changed = store.state.get("_overrides_hash") != ov_hash
        ov_datasets = {o.get("dataset") for o in overrides}
        override_notes: list[dict] = []
        sources = cfg["sources"]
        min_days = float(cfg["project"].get("min_days_between_weekly", 6))
        wanted = [d for d in ORDER if sources.get(d, {}).get("enabled", False)]
        if only:
            wanted = [d for d in wanted if d in only or d == "departments"]

        results: dict[str, dict] = {}
        diffs: dict[str, dict] = {}
        for ds in wanted:
            src = sources[ds]
            due = force or is_due(store, ds, src, min_days) or (ov_changed and ds in ov_datasets)
            if ds == "departments" and not due:
                ctx.departments = store.load_dataset(ds) or []
                if ctx.departments:
                    results[ds] = {"status": "skipped", "status_ar": "⏭️ من تشغيل سابق بنفس الفصل", "count": len(ctx.departments)}
                    continue
                due = True
            if not due:
                results[ds] = {"status": "skipped", "status_ar": "⏭️ لم يحن موعده", "count": None}
                continue
            if ds in NEEDS_DEPARTMENTS and not ctx.departments:
                ctx.fail(ds, None, "تم التخطي لأن اكتشاف الأقسام فشل")
                results[ds] = {"status": "failed", "status_ar": "❌ فشل (لا أقسام)", "count": None}
                continue
            log.info("▶ %s", ds)
            n_fail_before = len(ctx.failures)
            try:
                module = _scraper_module(ds, site_mode)
                if module is None:
                    ctx.fail(ds, None, f"هذا المصدر غير مدعوم على الموقع {'القديم' if site_mode == 'legacy' else 'الجديد'}")
                    results[ds] = {"status": "failed", "status_ar": "❌ غير مدعوم لهذا الموقع", "count": None}
                    continue
                records = module.run(ctx)
            except Exception as e:  # noqa: BLE001 — فشل مصدر واحد لا يوقف الباقي
                log.error("✖ %s: %s\n%s", ds, e, traceback.format_exc())
                ctx.fail(ds, None, f"{type(e).__name__}: {e}")
                results[ds] = {"status": "failed", "status_ar": "❌ فشل", "count": None}
                continue
            if not records:
                if len(ctx.failures) == n_fail_before:
                    ctx.fail(ds, None, "لم يُستخرج أي سجل")
                results[ds] = {"status": "failed", "status_ar": "❌ بدون بيانات", "count": 0}
                continue
            records, ov_notes = apply_overrides(ds, records, overrides, term=term, authority=ctx.authority,
                                                category=src.get("category", ds))
            override_notes += ov_notes
            _dedupe_keys(records)
            for r in records:
                if r.get("collection_method") == "manual_override":
                    r["source_site"] = "manual"
                else:
                    r["source_site"] = "web2" if ds in WEB2_ONLY else site_mode
            store.write_dataset(ds, records)
            store.mark_done(ds, len(records))
            baseline, label = find_baseline(store, ds)
            if baseline is not None:
                d = diff_records(baseline, records)
                d["baseline"] = label
                old_sites = {r.get("source_site") for r in baseline if r.get("source_site")}
                new_sites = {r.get("source_site") for r in records} - {"manual"}
                old_sites -= {"manual"}
                d["site_changed"] = bool(old_sites) and bool(new_sites) and old_sites != new_sites
                diffs[ds] = d
            results[ds] = {"status": "ok", "status_ar": "✅", "count": len(records), "records": records}
            log.info("✔ %s: %d سجل", ds, len(records))

        if ctx.documents:
            # ملف documents مشترك بين عدة مصادر. إذا مصدر ما اشتغل هالمرة (--only أو "لم يحن موعده")
            # بنحتفظ بوثائقه من التشغيل السابق بدل ما تنحذف من الملف.
            ran = {sources[d].get("category") for d, r in results.items() if r.get("status") == "ok"}
            new_keys = {r.get("record_key") for r in ctx.documents}
            kept = [r for r in store.load_dataset("documents") or []
                    if r.get("category") not in ran and r.get("record_key") not in new_keys]
            store.write_dataset("documents", kept + ctx.documents)
        for n in override_notes:
            ctx.fail(n["dataset"], None, n["message"])
        store.write_json("failures.json", ctx.failures)
        store.state["_overrides_hash"] = ov_hash
        store.flush()
        report = write_report(store, results, diffs, ctx.failures, term, started)
        log.info("📄 التقرير: %s", report)

        changed = {ds: {"added": [r["record_key"] for r in d["added"]],
                        "removed": [r["record_key"] for r in d["removed"]],
                        "modified": [m["record_key"] for m in d["modified"]],
                        "json_path": str(store.dataset_path(ds))}
                   for ds, d in diffs.items() if d["added"] or d["removed"] or d["modified"]}
        first_time = [ds for ds, r in results.items() if r["status"] == "ok" and ds not in diffs]
        for ds in first_time:
            changed[ds] = {"added": [r["record_key"] for r in results[ds]["records"]], "removed": [], "modified": [],
                           "json_path": str(store.dataset_path(ds))}
        if changed:
            rag_hook.on_data_updated(store.dir, changed, report)

        # ---- طبقة الداتا الموحّدة للمنصة (corpus): المتغيّر + التصحيحات + الثابت ----
        try:
            kb = _build_corpus(cfg, base_dir, store.dir, site_mode)
            kb_line = (f"Corpus: {kb['manifest']['units']} وحدة ({kb['manifest']['usable_units']} صالحة) — "
                       f"فجوات: {kb['manifest']['gaps']}")
        except Exception as e:  # noqa: BLE001
            log.error("فشل بناء الـ corpus: %s\n%s", e, traceback.format_exc())
            kb_line = f"❌ فشل بناء الـ corpus: {e}"

        summary = {ds: {k: v for k, v in r.items() if k != "records"} for ds, r in results.items()}
        store.write_json("last_run_summary.json", {"term": term.folder, "started": started, "site": site_mode, "results": summary,
                                                   "failures": len(ctx.failures), "http": session.stats})
        print("\n" + "=" * 60)
        print(f"الفصل: {term.label_ar}  →  {store.dir}")
        print(f"موقع الجامعة: {'القديم (SharePoint)' if site_mode == 'legacy' else 'الجديد'} — {site_reason}")
        for ds, r in summary.items():
            print(f"  {r['status_ar']:<28} {ds:<24} {r['count'] if r['count'] is not None else ''}")
        print(f"إخفاقات/تحذيرات: {len(ctx.failures)} (التفاصيل في failures.json و changes_report.md)")
        print(kb_line)
        print("=" * 60)
        ok = any(r["status"] == "ok" for r in results.values())
        return 0 if ok or all(r["status"] == "skipped" for r in results.values()) else 1
    finally:
        session.close()


WEB2_ONLY = {"course_schedule", "study_plans", "broken_links_check"}
SITE_SPECIFIC = {"departments", "academic_calendar", "faculty_members", "leadership", "department_governance",
                 "course_descriptions", "announcements", "custom_pages", "student_forms", "department_pages",
                 "regulations", "fees"}


def _scraper_module(ds: str, site_mode: str):
    """الموقع القديم → scrapers/legacy/<ds>.py ، الجديد → scrapers/<ds>.py"""
    if ds in SITE_SPECIFIC and site_mode == "legacy":
        name = f".scrapers.legacy.{ds}"
    else:
        name = f".scrapers.{ds}"
    try:
        return importlib.import_module(name, __package__)
    except ModuleNotFoundError:
        return None


def _dedupe_keys(records: list[dict]) -> None:
    """إذا تكرر record_key (مثلاً نفس الاسم مرتين في جدول) نضيف #2, #3 حتى تبقى المقارنة صحيحة."""
    seen: dict[str, int] = {}
    for r in records:
        k = r["record_key"]
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > 1:
            r["record_key"] = f"{k}#{seen[k]}"
            r["document_id"] = f"{r['document_id']}-{seen[k]}"


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
