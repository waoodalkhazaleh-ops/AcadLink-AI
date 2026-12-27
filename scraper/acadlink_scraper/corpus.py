"""طبقة الداتا الموحّدة (Corpus) — data/corpus/

تبني من الصفر، في كل تشغيل، نسخة واحدة نظيفة من كل داتا المشروع، جاهزة لمرحلة الـ preprocessing:

  مصادر الإدخال
  ├── المتغيّر  : آخر بيانات الـ scraping للفصل الحالي (+ التصحيحات اليدوية manual_overrides.yaml)
  └── الثابت    : مجلدات الفريق (أي مجلد فيه sources.json) + ملفات المعرفة المقطّعة + أسئلة الطلبة
                  (نصوص الملفات الصعبة من static_text_cache/: تحويل .doc و OCR)

  قواعد الدمج
  ├── تصنيف موحّد لكل وحدة (taxonomy.py)
  ├── المتغيّر يغلب: النسخة اليدوية القديمة لفئة متغيّرة (جدول/تقويم/هيئة/رئاسة) → effective_status = Superseded
  ├── إزالة التكرار: نفس الملف (sha256) أو نفس النص → effective_status = Duplicate (نُبقي الأوثق)
  └── لا حذف ولا تخمين: كل شي يبقى مع سبب حالته

  المخرجات (corpus/)
  ├── documents.jsonl     وحدة معرفة بكل سطر (نص + مصدر + تاريخ تحديث + تصنيف + حالة)
  ├── questions.jsonl     أسئلة الطلبة الموحّدة (intent + needs_human + حالة الإجابة)
  ├── gaps.csv            أسئلة ما إلها جواب بأي مصدر → تُسأل للقسم (يفتح بـ Excel)
  ├── conflicts.json      تعارضات بين المصادر
  ├── quality_report.md   تقرير الجودة والتغطية
  ├── data_dictionary.md  شرح كل حقل
  ├── manifest.json / changes.json   ملخص + شو تغيّر من آخر بناء (FR-14)
"""
from __future__ import annotations

import re
import csv
import datetime as dt
import hashlib
import json
import logging
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

from .extract import TextCache, extract_with_fallbacks
from .render import _group_study_plans, render   # قوالب تحويل السجلات لنص عربي
from .taxonomy import (CATEGORIES, COVERED_BY_SCRAPING, SUPERSEDABLE, classify_scraped, classify_team, freshness,
                       label, question_intent)
from .scope import exclusion, is_name_list, page_title
from .text import content_hash, normalize_ar

log = logging.getLogger(__name__)

SKIP_DIRS = {"scraped", "scraper", "corpus", "knowledge_base", "static_text_cache", ".git", "__pycache__", ".venv"}
SKIP_DATASETS = {"broken_links_check", "page_manifest", "run_state", "failures", "last_run_summary"}
USABLE = {"Verified", "Pending"}     # الحالات اللي المنصة تعتمدها (effective_status)

FIELDS = ["kb_id", "origin", "category", "category_ar", "subcategory", "tags", "granularity", "freshness",
          "title", "text", "text_status", "text_method", "text_quality", "char_count", "language",
          "source_url", "source_authority", "publication_date", "last_updated", "collection_date",
          "academic_year", "term", "verification_status", "effective_status", "status_reason",
          "file_path", "file_sha256", "record_key", "document_id", "owner", "dataset", "notes", "content_hash"]


_GENERIC_TITLES = {"تحميل", "تحميل.pdf", "studyplans", "الخطة الدراسية للبرنامج", "الخطط الاسترشادية"}


def _file_title(r: dict) -> str | None:
    """اسم الملف كما هو على الموقع. بعض السجلات عنوانها "تحميل" أو اسم الصفحة، وهذا لا يفيد الطالب ولا البحث."""
    name = r.get("original_file_name") or unquote((r.get("source_url") or "").rsplit("/", 1)[-1])
    name = re.sub(r"\.(pdf|docx?|aspx)$", "", name, flags=re.I)
    return re.sub(r"\s*(\(\d+\)|_\d{4})\s*$", "", name.replace("_", " ")).strip() or None


def _title(r: dict) -> str | None:
    title = (r.get("document_title") or r.get("title") or "").strip()
    if page_title(title):
        return page_title(title)
    if title in _GENERIC_TITLES or title.endswith("_aspx"):
        return _file_title(r) if r.get("file_name") or r.get("original_file_name") else r.get("page_title") or title
    return re.sub(r"\.(pdf|docx?)$", "", title, flags=re.I)


def _kb_id(*parts) -> str:
    return "KB-" + hashlib.sha1("|".join(str(p).replace("\\", "/") for p in parts).encode("utf-8")).hexdigest()[:16].upper()


def _sha(path: Path | None) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path and path.exists() else None


def _unit(**kw) -> dict:
    u = {k: kw.get(k) for k in FIELDS}
    u["tags"] = sorted(set(kw.get("tags") or []))
    u["category_ar"] = label(u["category"])
    u["freshness"] = freshness(u["category"])
    u["char_count"] = len(u["text"] or "")
    u["effective_status"] = u["verification_status"] or "Pending"
    u["content_hash"] = content_hash({k: u[k] for k in ("title", "text", "source_url", "verification_status",
                                                        "category", "file_sha256")})
    return u


def _load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:  # noqa: BLE001
        return None


# ================================================================== المتغيّر: scraping

def scraped_units(term_dir: Path | None, cache: TextCache) -> list[dict]:
    if not term_dir or not term_dir.exists():
        return []
    units = []
    for jp in sorted(term_dir.glob("*.json")):
        ds = jp.stem
        if ds in SKIP_DATASETS:
            continue
        records = _load_json(jp)
        if not isinstance(records, list):
            continue
        gran = "record"
        if ds == "study_plans":
            sched = _load_json(term_dir / "course_schedule.json") or []
            names = {s["course_code"]: s["course_name"] for s in sched if s.get("course_code")}
            desc = _load_json(term_dir / "course_descriptions.json") or []
            names |= {s["course_code"]: s["course_name"] for s in desc if s.get("course_code")}
            records, gran = _group_study_plans(records, names), "group"
        for r in records:
            text = r.pop("_text", None) or render(ds, r)
            cat, tags = classify_scraped(ds, r)
            info = {"status": "ok", "method": "rendered_record", "quality": "good", "note": None}
            fpath, fsha = None, None
            gran = "group" if ds == "study_plans" else "record"
            fname = r.get("file_name")
            if ds == "custom_pages" and _title(r) and text.startswith(r.get("page_title") or "\0") is False:
                text = re.sub(r"^\S+_aspx", _title(r), text)
            if ds in ("documents", "student_forms") and _title(r):
                text = _title(r) if ds == "documents" else text.replace(f"نموذج: {r.get('form_label')}", _title(r), 1)
            cached = cache.by_sha(r.get("sha256"))
            if fname and not (term_dir / "documents" / fname).exists() and cached[0]:
                # الملف الأصلي غير موجود على هذا الجهاز (لا يُرفع على GitHub) → نستخدم نصه المحفوظ
                fpath, fsha = f"scraped/{term_dir.name}/documents/{fname}", r["sha256"]
                text = f"{text}\n\n{cached[0]}"
                info = {"status": "from_cache", "method": cached[1].get("method"),
                        "quality": cached[1].get("quality"), "note": None}
                gran = "document"
            elif fname and (term_dir / "documents" / fname).exists():
                f = term_dir / "documents" / fname
                fpath, fsha = f"scraped/{term_dir.name}/documents/{fname}", _sha(f)
                if r.get("text_file") and (term_dir / r["text_file"]).exists():
                    body, info = (term_dir / r["text_file"]).read_text(encoding="utf-8"), \
                        {"status": "ok", "method": "direct_pdf", "quality": "good", "note": None}
                else:
                    body, info = extract_with_fallbacks(f, cache)
                if body:
                    text = f"{text}\n\n{body}"
                    cache.put(fsha, body, info.get("method"), info.get("quality"), fpath)
                gran = "document"
            origin = "manual_override" if r.get("collection_method") == "manual_override" else "scraped"
            notes = "; ".join(x for x in [r.get("notes"), info.get("note")] if x) or None
            unit = _unit(
                kb_id=_kb_id("scraped", ds, r.get("record_key"), *filter(None, [r.get("_kind")])), origin=origin, category=cat, tags=tags,
                subcategory=r.get("record_type") or ds, granularity=r.get("_kind") or gran, title=_title(r),
                text=text, text_status=info["status"], text_method=info["method"], text_quality=info["quality"],
                language=r.get("language"), source_url=r.get("source_url"), source_authority=r.get("source_authority"),
                publication_date=r.get("publication_date"),
                last_updated=r.get("last_updated") or r.get("verified_on") or r.get("collection_date"),
                collection_date=r.get("collection_date"), academic_year=r.get("academic_year"), term=r.get("term"),
                verification_status=r.get("verification_status"), file_path=fpath, file_sha256=fsha or r.get("sha256"),
                record_key=r.get("record_key"), document_id=r.get("document_id"), owner=r.get("source_site"),
                dataset=ds, notes=notes)
            _apply_scope(unit, r)
            units.append(unit)
    return units


def _apply_scope(unit: dict, r: dict) -> None:
    """يطبّق قواعد scope.py: قديم، أو يخص قسماً آخر، أو له مرجع أحدث."""
    out = exclusion(unit, r, _file_title(r) or "" if r else "")
    if out:
        unit["effective_status"], unit["status_reason"] = out


def link_sources(units: list[dict], links_path: Path) -> int:
    """روابط رسمية لوثائق الفريق التي حُفظت بلا رابط (data/manual/source_links.json)."""
    links = _load_json(links_path) or {}
    files, n = links.get("files", {}), 0
    for u in units:
        if u["source_url"]:
            continue
        name = (u["file_path"] or "").rsplit("/", 1)[-1]
        prefix = next((f for p, f in links.get("title_prefixes", {}).items() if (u["title"] or "").startswith(p)), None)
        url = files.get(name) or files.get(prefix or "")
        if url:
            u["source_url"], n = url, n + 1
    return n


# ================================================================== الثابت: الفريق

def team_units(root: Path, cache: TextCache) -> tuple[list[dict], list[str]]:
    units, notes = [], []
    rank = {"Verified": 0, "Pending": 1, "Conflicting": 2, "Outdated": 3}
    for sp in sorted(root.rglob("sources.json")):
        rel = sp.relative_to(root).parts
        if any(p in SKIP_DIRS for p in rel):
            continue
        folder, owner = sp.parent, rel[0]
        data = _load_json(sp)
        items = data if isinstance(data, list) else (data or {}).get("sources", [])
        # ملف واحد ممكن يكون مدعوم بأكثر من مصدر (supported_files) → وحدة واحدة لكل ملف، والمصادر مجمّعة
        by_file: dict = {}
        no_file = []
        for it in items:
            if not isinstance(it, dict):
                continue
            files = []
            for key in ("file_path", "file_name"):
                if it.get(key):
                    files.append(it[key])
                    break
            files += [f for f in (it.get("supported_files") or []) if f not in files]
            found = False
            for f in files:
                cand = next((c for c in (folder / f, folder / "documents" / f) if c.exists()), None)
                if cand:
                    by_file.setdefault(cand, []).append(it)
                    found = True
                else:
                    notes.append(f"{owner}: الملف '{f}' المذكور في {sp.relative_to(root)} غير موجود")
            if not found:
                no_file.append(it)
        groups = list(by_file.items()) + [(None, [it]) for it in no_file]
        for p, its in groups:
            its = sorted(its, key=lambda x: rank.get(x.get("verification_status"), 9))
            it = its[0]
            if p:
                text, info = extract_with_fallbacks(p, cache)
            else:
                text, info = None, {"status": "metadata_only", "method": None, "quality": None,
                                    "note": "لا يوجد ملف — وصف فقط"}
            cat, tags = classify_team(it.get("category"), it.get("subcategory"), it.get("document_title"),
                                      p.name if p else "")
            head = it.get("document_title") or (p.stem if p else "")
            if len(its) > 1 and p and p.suffix.lower() == ".md":
                head = next((ln.lstrip("# ").strip() for ln in (text or "").splitlines() if ln.startswith("#")), head)
            body = "\n".join(x for x in [head, it.get("information_supported") if not text else None, text] if x)
            extra = [f"{x.get('document_id')}: {x.get('source_url')}" for x in its[1:] if x.get("source_url")]
            note_parts = [x.get("notes") for x in its if x.get("notes")] + [info.get("note")]
            if extra:
                note_parts.append("مصادر إضافية: " + " | ".join(extra))
            units.append(_unit(
                kb_id=_kb_id("team", owner, p.relative_to(root) if p else it.get("document_id")), origin="team_static",
                category=cat, tags=tags, subcategory=it.get("subcategory") or it.get("category"),
                granularity="document", title=head, text=body, text_status=info["status"],
                text_method=info["method"], text_quality=info["quality"], language=it.get("language"),
                source_url=it.get("source_url"), source_authority=it.get("source_authority"),
                publication_date=it.get("publication_date"),
                last_updated=max((x.get("last_updated") or "" for x in its), default="") or None,
                collection_date=max((x.get("collection_date") or "" for x in its), default="") or None,
                academic_year=it.get("academic_year"), verification_status=it.get("verification_status"),
                file_path=p.relative_to(root).as_posix() if p else None, file_sha256=_sha(p),
                document_id=",".join(str(x.get("document_id")) for x in its), owner=owner, dataset=f"team:{owner}",
                notes="; ".join(x for x in note_parts if x) or None))
    # ملفات المعرفة المقطّعة (JSON فيه content)
    for jp in sorted(root.rglob("*.json")):
        rel = jp.relative_to(root).parts
        if any(p in SKIP_DIRS for p in rel) or jp.name == "sources.json":
            continue
        data = _load_json(jp)
        if not (isinstance(data, list) and data and isinstance(data[0], dict) and "content" in data[0]):
            continue
        for it in data:
            cat, tags = classify_team(it.get("category"), None, it.get("document_title"), it.get("file_name"))
            units.append(_unit(
                kb_id=_kb_id("team-chunk", jp.name, it.get("record_id") or it.get("id")), origin="team_static",
                category=cat, tags=tags, subcategory=it.get("topic"), granularity="chunk",
                title=" — ".join(x for x in [it.get("document_title"), it.get("topic"), it.get("part")] if x),
                text=it.get("content"), text_status="ok", text_method="team_written_chunk", text_quality="good",
                language=it.get("language"), source_url=it.get("source_url"),
                source_authority=it.get("source_authority"), last_updated=it.get("last_updated"),
                academic_year=it.get("academic_year"), verification_status=it.get("verification_status"),
                file_path=jp.relative_to(root).as_posix(), record_key=it.get("record_id"), document_id=it.get("document_id"),
                owner=rel[0], dataset=f"team:{rel[0]}", notes=it.get("notes")))
    return units, notes


# ================================================================== الدمج

_STUDENT_ID = re.compile(r"(?<!\d)(?!0|962)\d{10,13}(?!\d)")   # أرقام جامعية (مش هواتف)


def exclude_personal_data(units: list[dict]) -> int:
    """أي وحدة فيها قائمة أرقام جامعية (3 أو أكثر) أو كشف أسماء = بيانات شخصية للطلبة (كشوفات امتحانات،
    نماذج معبّاة بأسماء طلاب). ما بتدخل المنصة، ونصها بينمسح من الـ corpus."""
    n = 0
    for u in units:
        text = u.get("text") or ""
        if len(_STUDENT_ID.findall(text)) >= 3 or is_name_list(text):
            u["text"], u["char_count"] = "", 0
            u["effective_status"] = "Excluded"
            u["status_reason"] = "فيها أسماء/أرقام جامعية لطلبة (بيانات شخصية) — مستبعدة حسب شروط المشروع"
            n += 1
    return n


def apply_merge_rules(units: list[dict]) -> list[dict]:
    """Superseded + Duplicate. يرجع قائمة تعارضات لتقرير الجودة."""
    conflicts = []
    # فئة متغيّرة بتعتبر "مغطاة" بس لما مصدرها الأساسي نجح فعلاً (مش لأن إعلان فيه كلمة "تقويم")
    primary = {"course_schedule": {"course_schedule"}, "academic_calendar": {"academic_calendar"},
               "faculty": {"faculty_members"}, "department_leadership": {"leadership", "department_governance"}}
    scraped_cats = {u["category"] for u in units if u["origin"] in ("scraped", "manual_override")
                    and u["dataset"] in primary.get(u["category"], {u["dataset"]})}
    for u in units:      # وثائق الفريق: نفس قواعد النطاق المطبّقة على بيانات الموقع
        if u["origin"] == "team_static" and u["effective_status"] in USABLE:
            _apply_scope(u, {})
    # 1) المتغيّر يغلب الثابت القديم
    for u in units:
        if u["origin"] == "team_static" and u["category"] in SUPERSEDABLE and u["category"] in scraped_cats:
            u["effective_status"] = "Superseded"
            u["status_reason"] = (f"فئة متغيّرة ({u['category_ar']}) — المرجع الحالي هو بيانات الـ scraping للفصل "
                                  f"الحالي. النسخة اليدوية محفوظة للأرشيف.")
    # 2) نفس الملف (sha256) في أكثر من مكان → نبقي الأوثق
    rank = {"Verified": 0, "Pending": 1, "Conflicting": 2, "Outdated": 3}
    by_sha = defaultdict(list)
    for u in units:
        if u["file_sha256"] and u["granularity"] == "document":
            by_sha[u["file_sha256"]].append(u)
    for group in by_sha.values():
        group = [u for u in group if u["effective_status"] in USABLE]
        if len(group) < 2:
            continue
        group.sort(key=lambda x: (rank.get(x["verification_status"], 9), x["origin"] != "team_static",
                                  x["dataset"] == "documents"))
        keep = group[0]
        for d in group[1:]:
            if d["effective_status"] in USABLE:
                d["effective_status"] = "Duplicate"
                d["status_reason"] = f"نفس الملف موجود في {keep['kb_id']} ({keep['owner']})"
    # 3) نفس النص حرفياً
    by_text = defaultdict(list)
    for u in units:
        if u["effective_status"] in USABLE and u["text"] and len(u["text"]) > 80:
            by_text[content_hash(u["text"])].append(u)
    for group in by_text.values():
        group.sort(key=lambda x: (rank.get(x["verification_status"], 9), x["origin"] != "team_static"))
        for d in group[1:]:
            d["effective_status"] = "Duplicate"
            d["status_reason"] = f"نفس النص موجود في {group[0]['kb_id']}"
    # 4) حالات الفريق (التعارض الموسوم من الفريق يُجمّع لكل وثيقة)
    team_conf: dict = {}
    for u in units:
        if u["verification_status"] == "Conflicting":
            key = (u["owner"], (u["document_id"] or u["title"] or "").split(",")[0])
            g = team_conf.setdefault(key, {"type": "team_marked_conflicting", "kb_ids": [], "title":
                                           (u["title"] or "").split(" — ")[0], "owner": u["owner"], "details": []})
            g["kb_ids"].append(u["kb_id"])
            if u["notes"] and u["notes"] not in g["details"]:
                g["details"].append(u["notes"])
        if u["origin"] == "scraped" and u["notes"] and "تعارض" in u["notes"]:
            conflicts.append({"type": "website_internal_conflict", "kb_id": u["kb_id"], "title": u["title"],
                              "owner": "scraper", "details": u["notes"]})
        if u["origin"] in ("scraped", "manual_override") and u["notes"] and "تصحيح يدوي" in u["notes"]:
            conflicts.append({"type": "resolved_by_manual_override", "kb_id": u["kb_id"], "title": u["title"],
                              "owner": "manual_overrides.yaml", "details": u["notes"]})
        if u["text_status"] in ("needs_conversion", "needs_ocr", "missing_file", "error") and not u["status_reason"]:
            u["status_reason"] = f"النص غير متاح: {u['notes'] or u['text_status']}"
    for g in team_conf.values():
        g["details"] = " || ".join(g["details"]) or None
        g["units"] = len(g["kb_ids"])
        conflicts.append(g)
    return conflicts


# ================================================================== الأسئلة والفجوات

def _answer_status(r: dict) -> str:
    s = normalize_ar(f"{r.get('status') or ''} {r.get('answer') or ''}")
    if "متعارض" in s:
        return "conflicting"
    if "غير متوفر" in s:
        return "unavailable"
    if "جزي" in s:
        return "partial"
    if r.get("answer"):
        return "answered"
    return "unanswered"


def team_questions(root: Path) -> list[dict]:
    out, seen = [], set()
    for p in sorted(list(root.rglob("*.csv")) + list(root.rglob("*.json"))):
        rel = p.relative_to(root).parts
        if any(x in SKIP_DIRS for x in rel) or p.name == "sources.json" or p.match(ANSWERS_GLOB):
            continue
        rows = []
        if p.suffix == ".csv":
            try:
                with p.open(encoding="utf-8-sig", newline="") as f:
                    rows = list(csv.DictReader(f))
            except Exception:  # noqa: BLE001
                continue
        else:
            data = _load_json(p)
            if isinstance(data, dict):
                data = data.get("questions")
            rows = data if isinstance(data, list) else []
        if not rows or not isinstance(rows[0], dict) or "question" not in rows[0]:
            continue
        for r in rows:
            q = (r.get("question") or "").strip()
            key = (rel[0], normalize_ar(q))
            if not q or key in seen:
                continue
            seen.add(key)
            intent = question_intent(r.get("category"), r.get("subcategory"))
            status = _answer_status(r)
            nh = r.get("needs_human")
            out.append({
                "question_id": f"{rel[0]}-{r.get('id') or r.get('question_id')}", "owner": rel[0], "question": q,
                "intent": intent, "intent_ar": label(intent), "subcategory": r.get("subcategory"),
                "team_category": r.get("category"), "answer": r.get("answer") or None, "answer_status": status,
                "needs_human": (str(nh).strip().lower() == "true") if nh not in (None, "") else None,
                "expected_source": "scraping" if intent in COVERED_BY_SCRAPING else "department",
                "source_ids": r.get("sources") or r.get("source_id") or None,
                "community_note": r.get("community_note") or None, "source_file": str(p.relative_to(root))})
    return out


ANSWERS_GLOB = "*department_answers*.csv"


def department_answers(root: Path) -> tuple[list[dict], dict]:
    """أجوبة القسم على الفجوات: نفس ملف gaps.csv بعد تعبئة عمود "الجواب" وحفظه باسم
    department_answers.csv داخل مجلد أي عضوة (مثلاً Mariam/department_answers.csv).
    كل جواب → وحدة معرفة Verified، والسؤال المقابل يصير answered."""
    units, answered = [], {}
    for p in sorted(root.rglob(ANSWERS_GLOB)):
        rel = p.relative_to(root).parts
        if any(x in SKIP_DIRS for x in rel):
            continue
        with p.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                ans = (row.get("الجواب (يُعبّأ من القسم)") or row.get("answer") or "").strip()
                q = (row.get("السؤال") or row.get("question") or "").strip()
                if not ans or not q:
                    continue
                qid = row.get("question_id")
                cat = {v[0]: k for k, v in CATEGORIES.items()}.get((row.get("الفئة") or "").strip(), "general")
                src = (row.get("المصدر/المرجع (يُعبّأ)") or row.get("source") or "").strip() or None
                answered[qid] = ans
                units.append(_unit(
                    kb_id=_kb_id("dept-answer", qid or q), origin="team_static", category=cat,
                    subcategory=row.get("التصنيف الفرعي"), granularity="qa", title=q, text=f"س: {q}\nج: {ans}",
                    text_status="ok", text_method="department_answer", text_quality="good", language="ar",
                    source_url=src if src and src.startswith("http") else None,
                    source_authority=src if src and not src.startswith("http") else "قسم علم البيانات والذكاء الاصطناعي",
                    last_updated=dt.date.fromtimestamp(p.stat().st_mtime).isoformat(), verification_status="Verified",
                    file_path=p.relative_to(root).as_posix(), record_key=qid, owner=rel[0], dataset=f"team:{rel[0]}"))
    return units, answered


def find_gaps(questions: list[dict]) -> list[dict]:
    """فجوة حقيقية = سؤال بلا جواب، وفئته مش مغطاة بالـ scraping (أو متعارض)."""
    gaps = []
    for q in questions:
        if q["answer_status"] == "conflicting" or (
                q["answer_status"] in ("unavailable", "unanswered") and q["expected_source"] == "department"):
            gaps.append(q)
    return gaps


# ================================================================== التقارير

DATA_DICTIONARY = """# قاموس البيانات — corpus/documents.jsonl

كل سطر = وحدة معرفة (JSON). الحقول:

| الحقل | المعنى |
|---|---|
| kb_id | معرّف ثابت للوحدة (يبقى نفسه بين التشغيلات طالما المصدر نفسه) |
| origin | `scraped` من موقع الجامعة تلقائياً · `manual_override` تصحيح الفريق · `team_static` داتا الفريق اليدوية |
| category / category_ar | التصنيف الموحّد (انظري taxonomy.py) |
| subcategory | تصنيف فرعي من المصدر |
| tags | تصنيفات ثانوية (مثلاً تعليمات تخص التدريب الميداني: category=regulations, tags=[field_training]) |
| granularity | `record` سجل واحد (شعبة، حدث، عضو) · `group` مجموعة (مجموعة خطة) · `document` ملف كامل · `chunk` مقطع كتبه الفريق · `qa` جواب القسم على سؤال |
| freshness | `dynamic` يتغيّر كل فصل · `static` ثابت نسبياً |
| title / text | العنوان والنص العربي الجاهز للـ preprocessing |
| text_status | `ok` · `from_cache` (تحويل .doc أو OCR محفوظ) · `needs_conversion` · `needs_ocr` · `missing_file` · `metadata_only` |
| text_method / text_quality | طريقة استخراج النص وجودته (`good` / `low` للـ OCR) |
| char_count | طول النص |
| source_url / source_authority | المصدر الرسمي (لذكره في الجواب) |
| publication_date / last_updated / collection_date | تواريخ النشر والتحديث والجمع (لذكر "تاريخ التحديث" في الجواب) |
| academic_year / term | السنة الجامعية / الفصل (مثل 2026-2027_S2) |
| verification_status | الحالة الأصلية: Verified · Pending · Conflicting · Outdated |
| effective_status | **الحالة اللي تعتمدها المنصة**: Verified · Pending · Superseded · Duplicate · Conflicting · Outdated · OutOfScope · Excluded |
| status_reason | سبب الحالة (مثلاً ليش Superseded) |
| file_path / file_sha256 | الملف الأصلي وبصمته |
| record_key / document_id | مفاتيح الربط مع المصدر |
| owner / dataset | الجهة (عضوة الفريق أو الموقع) ومجموعة البيانات |
| notes | ملاحظات (تعارض، تصحيح يدوي، مشاكل استخراج) |
| content_hash | بصمة المحتوى (لكشف التغيير) |

## قاعدة الاستخدام في المنصة
- **ادخلي للفهرس:** `effective_status ∈ {Verified, Pending}` و `char_count > 0`.
- **بكل جواب اذكري:** `source_url` + `last_updated` (أو `collection_date`).
- Superseded/Duplicate/Outdated: لا تدخل الفهرس (محفوظة للأرشيف والتتبع فقط).

## questions.jsonl
| الحقل | المعنى |
|---|---|
| question_id, question | السؤال كما كتبه الطلبة |
| intent / intent_ar | التصنيف (لتدريب نموذج تصنيف الأسئلة — NLP) |
| answer, answer_status | الجواب المتوفر وحالته: answered · partial · unavailable · conflicting · unanswered |
| needs_human | هل السؤال بطبيعته يحتاج قرار بشري (→ الـ Agent يحوّله لرئيسة القسم) |
| expected_source | `scraping` (المعلومة متاحة بالموقع) · `department` (لازم تنطلب من القسم) |
"""


def quality_report(units, questions, gaps, conflicts, team_notes, term_name, site) -> str:
    L = [f"# تقرير جودة الداتا — {dt.date.today().isoformat()}", "",
         f"- الفصل (بيانات الـ scraping): `{term_name or 'لا يوجد بعد — شغّلي الـ scraper'}` — الموقع: {site or '—'}",
         f"- وحدات المعرفة: **{len(units)}** — الصالحة للمنصة (Verified/Pending): "
         f"**{sum(u['effective_status'] in USABLE for u in units)}**",
         f"- أسئلة الطلبة: **{len(questions)}** — فجوات تحتاج القسم: **{len(gaps)}**", ""]
    L += ["## التغطية حسب الفئة", "", "| الفئة | نوعها | من الـ scraping | من الفريق | صالحة للمنصة | Superseded/Duplicate |",
          "|---|---|---|---|---|---|"]
    by = defaultdict(Counter)
    for u in units:
        c = by[u["category"]]
        c["scraped" if u["origin"] != "team_static" else "team"] += 1
        c["usable"] += u["effective_status"] in USABLE
        c["hidden"] += u["effective_status"] in ("Superseded", "Duplicate")
    for cat, c in sorted(by.items(), key=lambda x: -x[1]["usable"]):
        L.append(f"| {label(cat)} | {freshness(cat)} | {c['scraped']} | {c['team']} | {c['usable']} | {c['hidden']} |")
    st = Counter(u["text_status"] for u in units)
    L += ["", "## حالة النصوص", ""] + [f"- `{k}`: {v}" for k, v in st.most_common()]
    low = [u for u in units if u["text_quality"] == "low"]
    if low:
        L += ["", "### نصوص جودتها منخفضة (OCR) — راجعيها"] + [f"- {u['title']} ({u['file_path']})" for u in low]
    bad = [u for u in units if u["text_status"] in ("needs_conversion", "needs_ocr", "missing_file", "error")]
    if bad:
        L += ["", "### ملفات بدون نص"] + [f"- {u['file_path'] or u['title']}: {u['notes']}" for u in bad]
    if team_notes:
        L += ["", "### ملاحظات على ملفات الفريق"] + [f"- {n}" for n in team_notes]
    L += ["", "## التعارضات", ""]
    names = {"team_marked_conflicting": "موسوم من الفريق", "website_internal_conflict": "تعارض داخل موقع الجامعة",
             "resolved_by_manual_override": "انحل بتصحيح يدوي"}
    L += [f"- **{names.get(c['type'], c['type'])}** — {c['title']} ({c['owner']}"
          + (f"، {c['units']} وحدة" if c.get("units") else "") + f"): {(c['details'] or '')[:400]}"
          for c in conflicts] or ["- لا يوجد"]
    L += ["", "## الأسئلة", "", "| intent | العدد | بجواب | جزئي | بدون جواب | needs_human |", "|---|---|---|---|---|---|"]
    qb = defaultdict(Counter)
    for q in questions:
        c = qb[q["intent"]]
        c["n"] += 1
        c[q["answer_status"]] += 1
        c["human"] += bool(q["needs_human"])
    for k, c in sorted(qb.items(), key=lambda x: -x[1]["n"]):
        L.append(f"| {label(k)} | {c['n']} | {c['answered']} | {c['partial']} | "
                 f"{c['unavailable'] + c['unanswered']} | {c['human']} |")
    L += ["", f"## الفجوات ({len(gaps)}) — التفاصيل في gaps.csv", ""]
    gb = Counter((g["intent_ar"], g["subcategory"]) for g in gaps)
    L += [f"- {a} / {b or '—'}: {n}" for (a, b), n in gb.most_common()]
    L += ["", "> أسئلة فئاتها مغطاة بالـ scraping (التقويم، الجدول، الخطة...) **مش محسوبة فجوات** لأن جوابها "
          "بيجي من بيانات الموقع المحدّثة."]
    return "\n".join(L) + "\n"


# ================================================================== البناء

def build_corpus(term_dir: Path | None, team_root: Path, out_dir: Path, *, cache_dir: Path | None = None,
                 site: str | None = None, include_questions: bool = False) -> dict:
    """include_questions=False (الافتراضي): أسئلة الطلبة اللي كتبها الفريق ما بتدخل —
    الـ corpus فيه بس الملفات والمعلومات الرسمية. الأسئلة الحقيقية بتيجي من المنصة لاحقاً."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = TextCache(cache_dir)
    units = scraped_units(term_dir, cache)
    t_units, t_notes = team_units(team_root, cache)
    units += t_units
    a_units, answered = department_answers(team_root)
    units += a_units
    uniq = {}
    for u in units:
        uniq[u["kb_id"]] = u
    units = list(uniq.values())
    link_sources(units, team_root.parent / "manual" / "source_links.json")
    excluded = exclude_personal_data(units)
    if excluded:
        log.warning("استُبعدت %d وحدة فيها بيانات شخصية لطلبة", excluded)
    conflicts = apply_merge_rules(units)
    for u in units:   # الـ hash بعد قواعد الدمج (الحالة الفعلية جزء من التغيير)
        u["content_hash"] = content_hash({"h": u["content_hash"], "e": u["effective_status"]})
    questions = team_questions(team_root) if include_questions else []
    for q in questions:   # أسئلة جاوبها القسم
        if q["question_id"] in answered:
            q["answer"], q["answer_status"], q["expected_source"] = answered[q["question_id"]], "answered", "department_answer"
    gaps = find_gaps(questions)

    state_path = out_dir / "corpus_state.json"
    old = _load_json(state_path) or {}
    new_state = {u["kb_id"]: u["content_hash"] for u in units}
    now = dt.datetime.now().isoformat(timespec="seconds")
    changes = {"generated_at": now, "added": [k for k in new_state if k not in old],
               "removed": [k for k in old if k not in new_state],
               "modified": [k for k in new_state if k in old and old[k] != new_state[k]]}

    units.sort(key=lambda x: (x["category"], x["origin"], x["kb_id"]))
    with (out_dir / "documents.jsonl").open("w", encoding="utf-8") as f:
        for u in units:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")
    if include_questions:
        with (out_dir / "questions.jsonl").open("w", encoding="utf-8") as f:
            for q in questions:
                f.write(json.dumps(q, ensure_ascii=False) + "\n")
    with (out_dir / "gaps.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["question_id", "الفئة", "التصنيف الفرعي", "السؤال", "الحالة", "يحتاج قرار بشري",
                    "ملاحظة الطلبة", "الجواب (يُعبّأ من القسم)", "المصدر/المرجع (يُعبّأ)"])
        for g in sorted(gaps, key=lambda x: (x["intent"], x["subcategory"] or "", x["question_id"])):
            w.writerow([g["question_id"], g["intent_ar"], g["subcategory"], g["question"], g["answer_status"],
                        "نعم" if g["needs_human"] else "", g["community_note"] or "", "", ""])
    (out_dir / "conflicts.json").write_text(json.dumps(conflicts, ensure_ascii=False, indent=2), encoding="utf-8")
    term_name = term_dir.name if term_dir else None
    (out_dir / "quality_report.md").write_text(quality_report(units, questions, gaps, conflicts, t_notes, term_name,
                                                              site), encoding="utf-8")
    (out_dir / "data_dictionary.md").write_text(DATA_DICTIONARY, encoding="utf-8")
    manifest = {
        "generated_at": now, "term": term_name, "university_site": site, "units": len(units),
        "usable_units": sum(u["effective_status"] in USABLE for u in units),
        "by_origin": dict(Counter(u["origin"] for u in units)),
        "by_category": dict(Counter(u["category"] for u in units)),
        "by_effective_status": dict(Counter(u["effective_status"] for u in units)),
        "by_text_status": dict(Counter(u["text_status"] for u in units)),
        "questions": len(questions), "gaps": len(gaps), "conflicts": len(conflicts),
        "changes": {k: len(v) for k, v in changes.items() if isinstance(v, list)}}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "changes.json").write_text(json.dumps(changes, ensure_ascii=False, indent=2), encoding="utf-8")
    state_path.write_text(json.dumps(new_state, ensure_ascii=False), encoding="utf-8")
    log.info("📚 Corpus: %d وحدة (%d صالحة)، %d سؤال، %d فجوة → %s", len(units), manifest["usable_units"],
             len(questions), len(gaps), out_dir)
    return {"manifest": manifest, "changes": changes}
