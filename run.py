"""تشغيل المنصة:  python run.py   ثم افتحي http://127.0.0.1:8000"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from app.server import create_app
from shared import settings


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    (settings.ROOT / "logs").mkdir(exist_ok=True)
    handler = RotatingFileHandler(settings.ROOT / "logs" / "acadlink.log", maxBytes=1_000_000, backupCount=3,
                                  encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = create_app()
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
    print(f"الصياغة: {'Gemini (' + settings.GEMINI_MODEL + ')' if settings.GEMINI_API_KEY else 'محلية، لا يوجد مفتاح Gemini في .env'}")
    print(f"قاعدة البيانات: {'Postgres أونلاين (DATABASE_URL)' if settings.DATABASE_URL else 'ملف SQLite محلي'}")
    print(f"افتحي: http://{host}:{port}")
    from waitress import serve
    serve(app, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
