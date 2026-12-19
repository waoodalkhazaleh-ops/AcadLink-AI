"""فحص روابط source_url في ملفات sources.json عند الفريق — قراءة فقط.

لا يُعدّل أي ملف لزميلاتك. النتيجة تظهر في changes_report.md تحت
"روابط مصادر معطّلة" حتى يراجعها الفريق (الموقع الجديد غيّر كل روابط .aspx).
"""
from __future__ import annotations

import json
from pathlib import Path

from .common import Context

DATASET = "broken_links_check"
SKIP_DIRS = {"scraped", "scraper"}


def collect_team_urls(root: Path) -> list[dict]:
    out = []
    for p in sorted(root.rglob("sources.json")):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        items = data if isinstance(data, list) else data.get("sources", [])
        for it in items:
            if not isinstance(it, dict):
                continue
            u = it.get("source_url")
            if isinstance(u, str) and "aabu.edu.jo" in u:
                out.append({"team_folder": p.parent.relative_to(root).as_posix(), "team_document_id": it.get("document_id"),
                            "team_verification_status": it.get("verification_status"), "url": u})
    return out


def run(ctx: Context) -> list[dict]:
    root = (ctx.base_dir / ctx.cfg["project"]["team_sources_root"]).resolve()
    entries = collect_team_urls(root)[: int(ctx.cfg["sources"][DATASET].get("max_urls", 120))]
    status_cache: dict[str, tuple] = {}
    records = []
    for e in entries:
        u = e["url"]
        if u not in status_cache:
            try:
                r = ctx.session.get(u, expect_html=False)
                status_cache[u] = (True, r.status, None)
            except Exception as ex:  # noqa: BLE001
                msg = str(ex)
                code = 404 if "404" in msg else None
                status_cache[u] = (False, code, msg[:150])
        ok, code, err = status_cache[u]
        records.append(ctx.record(DATASET, record_key=f"{e['team_folder']}::{e['team_document_id']}::{u}",
                                  title=f"فحص رابط {e['team_document_id']}", source_url=u,
                                  data={**e, "ok": ok, "http_status": code, "error": err}))
    return records
