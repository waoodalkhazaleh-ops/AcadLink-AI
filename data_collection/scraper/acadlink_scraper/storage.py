"""تخزين المخرجات داخل مجلد الفصل:

data_collection/scraped/<term>/
├── raw/<dataset>/...html       نسخة HTML الأصلية (snapshot)
├── <dataset>.json / .csv       البيانات النظيفة
├── documents/                  ملفات PDF/DOCX المرفوعة على الموقع
├── page_manifest.json          hash لكل صفحة تم جلبها
├── run_state.json              متى جُمع كل مصدر آخر مرة (للتكرار الأسبوعي)
├── failures.json               ما فشل وسبب الفشل
├── changes_report.md           تقرير التغييرات
└── logs/run_<time>.log
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import shutil
from pathlib import Path
from urllib.parse import urlparse

from .text import page_text_hash, slugify_en


def _json_load(p: Path, default):
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return default


class TermStore:
    def __init__(self, output_root: Path, term_folder: str):
        self.root = output_root
        self.dir = output_root / term_folder
        self.term_folder = term_folder
        for sub in ("raw", "documents", "logs", "previous_runs"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.dir / "page_manifest.json"
        self.manifest: dict = _json_load(self.manifest_path, {})
        self.state_path = self.dir / "run_state.json"
        self.state: dict = _json_load(self.state_path, {})
        self.site_mode: str | None = None
        self.site_reason: str = ""

    # ---------- raw snapshots ----------
    def save_raw(self, dataset: str, url: str, html: str, name_hint: str | None = None) -> str:
        p = urlparse(url)
        base = name_hint or slugify_en((p.path.strip("/").split("/")[-1] or p.netloc) + "_" + (p.query or ""))
        rel = Path("raw") / dataset / f"{slugify_en(base, 90)}.html"
        (self.dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / rel).write_text(html, encoding="utf-8")
        old = self.manifest.get(url, {})
        h = page_text_hash(html)
        self.manifest[url] = {
            "dataset": dataset,
            "raw_file": rel.as_posix(),
            "text_hash": h,
            "previous_text_hash": old.get("text_hash") if old.get("text_hash") != h else old.get("previous_text_hash"),
            "changed_since_last_fetch": bool(old) and old.get("text_hash") != h,
            "fetched_at": dt.datetime.now().isoformat(timespec="seconds"),
        }
        return rel.as_posix()

    # ---------- clean outputs ----------
    def dataset_path(self, dataset: str, ext: str = "json") -> Path:
        return self.dir / f"{dataset}.{ext}"

    def load_dataset(self, dataset: str) -> list[dict] | None:
        p = self.dataset_path(dataset)
        return _json_load(p, None)

    def write_dataset(self, dataset: str, records: list[dict]) -> None:
        jp = self.dataset_path(dataset)
        if jp.exists():  # احتفظ بالنسخة السابقة داخل نفس الفصل (للمقارنة الأسبوعية)
            stamp = dt.datetime.fromtimestamp(jp.stat().st_mtime).strftime("%Y%m%d_%H%M%S")
            dst = self.dir / "previous_runs" / f"{dataset}__{stamp}.json"
            shutil.copy2(jp, dst)
        jp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        self._write_csv(self.dataset_path(dataset, "csv"), records)

    @staticmethod
    def _write_csv(path: Path, records: list[dict]) -> None:
        cols: list[str] = []
        for r in records:
            for k in r:
                if k not in cols:
                    cols.append(k)
        # utf-8-sig حتى يفتح Excel العربي صح
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in records:
                w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
                            for k, v in r.items()})

    def save_document(self, content: bytes, file_name: str) -> str:
        rel = Path("documents") / file_name
        (self.dir / rel).write_bytes(content)
        return rel.as_posix()

    # ---------- state ----------
    def mark_done(self, dataset: str, count: int) -> None:
        self.state[dataset] = {"last_success": dt.datetime.now().isoformat(timespec="seconds"),
                               "records": count}

    def days_since(self, dataset: str) -> float | None:
        s = self.state.get(dataset)
        if not s:
            return None
        last = dt.datetime.fromisoformat(s["last_success"])
        return (dt.datetime.now() - last).total_seconds() / 86400

    def flush(self) -> None:
        self.manifest_path.write_text(json.dumps(self.manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        self.state_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def write_json(self, name: str, data) -> None:
        (self.dir / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- الفصل السابق ----------
    def previous_term_dir(self) -> Path | None:
        terms = sorted(p for p in self.root.iterdir()
                       if p.is_dir() and p.name != self.term_folder and p.name[:4].isdigit() and p.name < self.term_folder)
        return terms[-1] if terms else None
