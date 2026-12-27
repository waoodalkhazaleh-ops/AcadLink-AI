"""إعدادات التشغيل من ملف .env (لا يُرفع على GitHub)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
DATABASE = Path(os.environ.get("ACADLINK_DB", ROOT / "database" / "acadlink.db"))
# قاعدة أونلاين (Postgres، مثلاً Neon). إذا فاضي بنضل على ملف SQLite فوق.
DATABASE_URL = os.environ.get("DATABASE_URL", "")
