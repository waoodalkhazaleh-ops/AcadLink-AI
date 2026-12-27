"""تحديث البيانات من موقع الجامعة بضغطة زر، وقراءة ملخصاتها لصفحة الأدمن.

يشغّل أوامر الفريق كما هي (scraper ثم chunker) في الخلفية، ولا يعدّل عليها.
قبل البدء تُنسخ البيانات، وإذا فشلت خطوة أو نقصت المقاطع كثيراً تعود النسخة السابقة.
"""
from __future__ import annotations

import collections
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from shared.settings import ROOT

log = logging.getLogger(__name__)
NEEDED = {"bs4": "beautifulsoup4", "lxml": "lxml", "yaml": "PyYAML", "pypdf": "pypdf", "requests": "requests"}
FOLDERS = ("scraped", "corpus", "chunks")
KEEP_AT_LEAST = 0.8            # أقل من هذا من المقاطع السابقة = جمع ناقص، فلا نعتمده
# الملفات اللي بيقرأها الموقع بعد التحديث. بتنحفظ بقاعدة البيانات لأن ملفات Render بتضيع مع كل تشغيل
PERSIST = ("data/chunks/chunks.jsonl", "data/corpus/manifest.json", "data/corpus/changes.json",
           "data/corpus/corpus_state.json")
ON_RENDER = bool(os.environ.get("RENDER"))
LIMIT = 60 * 60                # ساعة لكل خطوة
CATEGORIES = {"course_schedule": "الشعب والمواد", "study_plan": "الخطط الدراسية", "student_services": "خدمات الطلبة",
              "regulations": "الأنظمة والتعليمات", "academic_calendar": "التقويم الجامعي", "field_training": "التدريب الميداني",
              "faculty": "الهيئة التدريسية", "registration_admission": "القبول والتسجيل", "department_info": "معلومات القسم",
              "fees_financial": "الرسوم", "forms_general": "النماذج", "announcements": "الإعلانات",
              "graduation_project": "مشروع التخرج", "department_leadership": "رئاسة القسم واللجان", "general": "عام"}
STATUSES = {"OutOfScope": "خارج نطاق القسم", "Superseded": "لها نسخة أحدث", "Outdated": "قديمة", "Summary": "ملخصات كتبها الفريق",
            "Duplicate": "مكررة", "Conflicting": "متعارضة مع وثيقة أخرى", "NotPublic": "ليست من صفحة عامة",
            "Excluded": "فيها بيانات شخصية", "NoText": "ملفات بلا نص"}
SOURCES = {"departments": "الأقسام", "course_schedule": "جريدة المواد", "academic_calendar": "التقويم الجامعي",
           "faculty_members": "الهيئة التدريسية", "leadership": "رئاسة القسم والكلية", "department_governance": "اللجان والمجالس",
           "course_descriptions": "وصف المساقات", "study_plans": "الخطط الدراسية", "announcements": "الإعلانات",
           "department_pages": "صفحات الأقسام", "custom_pages": "صفحات الكلية", "student_forms": "نماذج الطلبة",
           "regulations": "الأنظمة والتعليمات", "fees": "الرسوم"}


def _json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def overview(chunks, data: Path = ROOT / "data") -> dict:
    """كل أرقام صفحة البيانات، من ملفات الفريق والمقاطع المحمّلة فعلاً."""
    manifest = _json(data / "corpus" / "manifest.json", {})
    terms = sorted(p for p in (data / "scraped").glob("*_S*") if p.is_dir()) if (data / "scraped").exists() else []
    state = _json(terms[-1] / "run_state.json", {}) if terms else {}
    failures = _json(terms[-1] / "failures.json", []) if terms else []
    usable = collections.Counter(c.category for c in chunks)
    sources = [{"name": SOURCES.get(k, k), "records": v.get("records"), "last": v.get("last_success", "")[:10]}
               for k, v in state.items() if isinstance(v, dict) and v.get("last_success")]
    units, ready = manifest.get("units", 0), manifest.get("usable_units", 0)
    return {"passages": len(chunks), "links": len({c.source_url for c in chunks if c.source_url}),
            "reviewed": sum(c.reviewed for c in chunks), "units": units, "usable": ready,
            "built": manifest.get("generated_at", "")[:10], "term": manifest.get("term", ""),
            "conflicts": manifest.get("conflicts", 0), "changes": manifest.get("changes", {}),
            "categories": [{"key": k, "name": CATEGORIES.get(k, k), "count": n} for k, n in usable.most_common()],
            "left_out": sorted(((STATUSES.get(k, k), n) for k, n in manifest.get("by_effective_status", {}).items()
                                if k not in ("Verified", "Pending")), key=lambda x: -x[1]),
            "sources": sorted(sources, key=lambda s: s["last"], reverse=True),
            "failures": [{"name": SOURCES.get(f.get("dataset"), f.get("dataset")), "reason": f.get("reason", ""),
                          "url": f.get("url")} for f in failures]}


def saved_files(root: Path) -> list[Path]:
    """كل ملف يلزم حتى يكمل التحديث التالي من آخر نسخة: ما يقرأه الموقع، وحالة الجمع، ونصوص الملفات المنزّلة.
    بدون حالة الجمع، السكرابر بعد إعادة التشغيل يتخطى ما "لم يحن موعده" ويبني من ملفات الريبو القديمة."""
    data = root / "data"
    terms = sorted(p for p in (data / "scraped").glob("*_S*") if p.is_dir())[-2:]     # الفصل الحالي والسابق للمقارنة
    found = [root / rel for rel in PERSIST]
    for term in terms:
        found += sorted(term.glob("*.json"))
    cache = data / "text_cache"
    found += [*sorted(cache.glob("*.txt")), cache / "index.json"]
    return [p for p in found if p.is_file()]


class Refresher:
    """تشغيل واحد في كل مرة، وحالته محفوظة في قاعدة البيانات."""

    def __init__(self, store, reload, root: Path = ROOT, run_step=None):
        self.store, self.reload, self.root = store, reload, root
        self.run_step = run_step or self._command
        self.lock, self.stage = threading.Lock(), ""
        store.close_broken_runs()

    @staticmethod
    def missing() -> list[str]:
        return [name for module, name in NEEDED.items() if importlib.util.find_spec(module) is None]

    @property
    def running(self) -> bool:
        return self.lock.locked()

    def start(self, user_id: int, everything: bool = False) -> bool:
        if not self.lock.acquire(blocking=False):
            return False
        try:
            run_id = self.store.start_run(user_id)
            self.stage = "نجمع الصفحات من موقع الجامعة"
            threading.Thread(target=self._run, args=(run_id, everything), daemon=True).start()
        except BaseException:
            self.lock.release()
            raise
        return True

    def _run(self, run_id: int, everything: bool) -> None:
        data, before = self.root / "data", self._passages()
        backup = Path(tempfile.mkdtemp(prefix="acadlink-data-"))
        try:
            for name in FOLDERS:
                if (data / name).exists():
                    shutil.copytree(data / name, backup / name, ignore=shutil.ignore_patterns("raw", "documents", "logs"))
            try:
                self.run_step(["scraper/run_scraper.py", *(["--force"] if everything else [])])
                self.stage = "نجهّز البيانات للبحث"
                self.run_step(["-m", "retrieval.chunker"])
                after = self._passages()
                if after < before * KEEP_AT_LEAST:
                    raise RuntimeError(f"الجمع ناقص: {after} مقطع بدل {before}")
                self.stage = "نحفظ البيانات الجديدة"
                self._persist(run_id)
                self.stage = "نحمّل البيانات الجديدة"
                self.reload()
            except Exception as e:
                log.exception("فشل تحديث البيانات")
                self._restore(backup, data)
                self.store.finish_run(run_id, "failed", passages=before, note=str(e)[:300])
                return
            changes = _json(data / "corpus" / "changes.json", {})
            self.store.finish_run(run_id, "ok", passages=after, note="",
                                  **{k: len(changes.get(k, [])) for k in ("added", "modified", "removed")})
        except Exception as e:
            log.exception("تعذّر تحديث البيانات")
            self.store.finish_run(run_id, "failed", passages=before, note=str(e)[:300])
        finally:
            shutil.rmtree(backup, ignore_errors=True)
            self.stage = ""
            self.lock.release()

    def _persist(self, run_id: int) -> None:
        """يحفظ نسخة البيانات بقاعدة البيانات حتى ترجع بعد إعادة التشغيل (Render)."""
        files = {p.relative_to(self.root).as_posix(): p.read_text(encoding="utf-8") for p in saved_files(self.root)}
        if "data/chunks/chunks.jsonl" not in files:
            raise RuntimeError("ما انعمل ملف المقاطع.")
        self.store.save_kb(run_id, files)

    @staticmethod
    def _restore(backup: Path, data: Path) -> None:
        for name in FOLDERS:
            if (backup / name).exists():
                shutil.copytree(backup / name, data / name, dirs_exist_ok=True)

    def _passages(self) -> int:
        path = self.root / "data" / "chunks" / "chunks.jsonl"
        return sum(1 for line in path.open(encoding="utf-8") if line.strip()) if path.exists() else 0

    def _command(self, args: list[str]) -> None:
        done = subprocess.run([sys.executable, *args], cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=LIMIT, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        log.info("%s\n%s", args[0], (done.stdout or "")[-4000:])
        if done.returncode:
            log.error("%s", (done.stderr or "")[-4000:])
            raise RuntimeError("لم نصل إلى موقع الجامعة، أو لم يرجع أي بيانات. تأكدي من الإنترنت ثم أعيدي المحاولة."
                               if "scraper" in args[0] else "تعذّر تجهيز البيانات للبحث.")


def _built_at(manifest_text: str | None) -> str:
    try:
        return str(json.loads(manifest_text or "{}").get("generated_at", ""))
    except ValueError:
        return ""


def restore_saved_data(store, root: Path = ROOT) -> bool:
    """عند التشغيل: إذا آخر تحديث محفوظ بقاعدة البيانات أحدث من ملفات الريبو، بنرجّع ملفاته.
    إذا الفريق رفع بيانات أحدث على GitHub (manifest أحدث)، ملفات الريبو بتربح. يرجّع True إذا رجّع إشي."""
    try:
        saved = store.latest_kb()
    except Exception:
        log.exception("ما قدرنا نقرأ البيانات المحفوظة")
        return False
    if not saved or "data/chunks/chunks.jsonl" not in saved["files"]:
        return False
    manifest = root / "data" / "corpus" / "manifest.json"
    repo_built = _built_at(manifest.read_text(encoding="utf-8-sig") if manifest.exists() else None)
    saved_built = _built_at(saved["files"].get("data/corpus/manifest.json"))
    if repo_built and saved_built and repo_built > saved_built:
        return False                                  # بيانات الريبو أحدث
    changed = {rel: content for rel, content in saved["files"].items()
               if not (root / rel).exists() or (root / rel).read_text(encoding="utf-8") != content}
    if not changed:
        return False                                  # نفسها
    for rel, content in changed.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    log.info("رجّعنا بيانات التحديث رقم %s من قاعدة البيانات", saved["run_id"])
    return True
