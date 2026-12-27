"""الاتصال بقاعدة البيانات: SQLite على اللابتوب، أو Postgres أونلاين (مثلاً Neon) إذا في DATABASE_URL.

store.py بيكتب نفس الـ SQL للاثنين (علامات ? للقيم). هون بس الفروقات:
- Postgres بيستعمل %s بدل ?، وما فيه lastrowid، فبنضيف RETURNING id لأوامر INSERT.
- الصفوف بترجع بنفس الشكل: row["name"] و row[0] و dict(row).
- كل `with store._db()` معاملة وحدة: بتنحفظ كلها أو ولا إشي.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).parent


class Row(dict):
    """صف بيتقرأ بالاسم أو بالرقم، زي sqlite3.Row."""

    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._values = values

    def __getitem__(self, key):
        return self._values[key] if isinstance(key, int) else super().__getitem__(key)


class _Cursor:
    def __init__(self, cur, lastrowid=None):
        self._cur, self.lastrowid = cur, lastrowid
        self.rowcount = cur.rowcount

    def _row(self, values):
        return None if values is None else Row([c.name for c in self._cur.description], values)

    def fetchone(self):
        return self._row(self._cur.fetchone()) if self._cur.description else None

    def fetchall(self):
        return [self._row(v) for v in self._cur.fetchall()] if self._cur.description else []

    def __iter__(self):
        return iter(self.fetchall())


class _PostgresConnection:
    _INSERT = re.compile(r"^\s*INSERT\s+INTO\s", re.IGNORECASE)

    def __init__(self, conn):
        self._conn = conn

    @staticmethod
    def _sql(sql: str) -> str:
        return sql.replace("%", "%%").replace("?", "%s")

    def execute(self, sql: str, params=()):
        cur = self._conn.cursor()
        if self._INSERT.match(sql) and "RETURNING" not in sql.upper():
            cur.execute(self._sql(sql) + " RETURNING id", params)
            return _Cursor(cur, lastrowid=cur.fetchone()[0])
        cur.execute(self._sql(sql), params)
        return _Cursor(cur)

    def executemany(self, sql: str, seq):
        cur = self._conn.cursor()
        cur.executemany(self._sql(sql), list(seq))
        return _Cursor(cur)


class Backend:
    """يفتح اتصالات ويعرف أي نوع قاعدة. `IntegrityError` لتكرار اسم مستخدم مثلاً."""

    def __init__(self, url: str | None = None, path: Path | str | None = None):
        self.url = (url or "").strip()
        self.path = Path(path) if path else None
        if self.postgres:
            import psycopg
            from psycopg_pool import ConnectionPool
            self.IntegrityError = psycopg.errors.IntegrityError
            # مجموعة اتصالات مفتوحة: فتح اتصال جديد على Neon لكل سؤال بطيء
            import atexit
            self._pool = ConnectionPool(self.url, min_size=1, max_size=5, timeout=20, open=True,
                                        kwargs={"connect_timeout": 15, "autocommit": False},
                                        check=ConnectionPool.check_connection)
            atexit.register(self.close)          # يسكّر الاتصالات بهدوء لما السيرفر يطفي
        else:
            self.IntegrityError = sqlite3.IntegrityError
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def postgres(self) -> bool:
        return self.url.startswith(("postgres://", "postgresql://"))

    @property
    def name(self) -> str:
        return "Postgres" if self.postgres else f"SQLite ({self.path.name})"

    def create_schema(self) -> None:
        script = (HERE / ("schema_postgres.sql" if self.postgres else "schema.sql")).read_text(encoding="utf-8")
        if self.postgres:
            with self._pool.connection() as conn:
                conn.execute(script)          # بدون قيم، فـ psycopg بيقبل أكثر من أمر
        else:
            with self.connect() as db:
                db.executescript(script)

    @contextmanager
    def connect(self):
        if self.postgres:
            with self._pool.connection() as conn:     # commit عند النجاح، rollback عند الخطأ
                yield _PostgresConnection(conn)
            return
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def close(self) -> None:
        if self.postgres and not self._pool.closed:
            self._pool.close()
