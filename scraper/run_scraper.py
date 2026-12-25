"""نقطة التشغيل.

أمثلة:
    python run_scraper.py                         # تشغيل عادي (يحدد الفصل تلقائياً)
    python run_scraper.py --force                 # اجمع كل شيء حتى لو جُمع هذا الفصل
    python run_scraper.py --only faculty_members leadership
    python run_scraper.py --term 2026-2027_S2     # حددي الفصل يدوياً
    python run_scraper.py --list                  # اعرض المصادر المفعّلة
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from acadlink_scraper.pipeline import ORDER, build_kb_only, load_config, run  # noqa: E402


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # عربي صحيح في طرفية Windows
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description="AcadLink-AI scraper — جمع بيانات كلية IT كل فصل")
    ap.add_argument("--config", default=str(HERE / "config.yaml"))
    ap.add_argument("--term", help="مثل 2026-2027_S1 (S1 أول، S2 ثاني، S3 صيفي)")
    ap.add_argument("--only", nargs="+", choices=ORDER, help="شغّلي مصادر محددة فقط")
    ap.add_argument("--force", action="store_true", help="تجاهلي التكرار واجمعي من جديد")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--kb-only", action="store_true", help="أعيدي بناء الـ corpus فقط (بدون scraping)")
    a = ap.parse_args()
    if a.list:
        cfg = load_config(Path(a.config))
        for ds in ORDER:
            s = cfg["sources"].get(ds, {})
            print(f"{'✅' if s.get('enabled') else '⛔'} {ds:<24} {s.get('frequency', '')}")
        return 0
    if a.kb_only:
        return build_kb_only(Path(a.config), a.term)
    return run(Path(a.config), term_override=a.term, only=a.only, force=a.force)


if __name__ == "__main__":
    raise SystemExit(main())
