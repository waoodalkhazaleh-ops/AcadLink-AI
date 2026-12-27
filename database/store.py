"""كل عمليات قاعدة البيانات. الواجهة والوكلاء لا يكتبون SQL.

قاعدتان لا تُكسران:
- كل قراءة لبيانات طالب تمر بـ user_id، فلا يرى طالب رسائل غيره أو طلباته.
- الرد الشخصي لا يخرج أبداً من public_replies().
قسم "الأدمن" وحده يقرأ بيانات كل الحسابات، ولا يستدعيه إلا صفحات /admin.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from database.backend import Backend
from shared import settings

SCHEMA = Path(__file__).with_name("schema.sql")


def _now() -> str:
    """الوقت الحالي بنفس شكل datetime('now') في SQLite، ويعمل مع Postgres أيضاً."""
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, path: Path | str | None = None, url: str | None = None):
        """بدون url: ملف SQLite (زي قبل). مع url أو DATABASE_URL بـ .env: Postgres أونلاين (Neon مثلاً).
        إذا انعطى path صريح (الاختبارات) بنستعمل SQLite حتى لو في DATABASE_URL."""
        if url is None and path is None:
            url = settings.DATABASE_URL
        self.backend = Backend(url=url, path=path or settings.DATABASE)
        self.path = self.backend.path
        self.IntegrityError = self.backend.IntegrityError
        self.backend.create_schema()
        if not self.backend.postgres:
            self._upgrade_users()
        self._migrate()
        self._dummy = generate_password_hash("no-such-user")

    def _migrate(self) -> None:
        """أعمدة انضافت بعد ما انعملت القاعدة (Neon القديمة مثلاً). ما بتعمل إشي إذا العمود موجود."""
        with self._db() as db:
            if self.backend.postgres:
                db.execute("ALTER TABLE notes ADD COLUMN IF NOT EXISTS expires_on TEXT")
                db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS active INTEGER NOT NULL DEFAULT 1")
                db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TEXT")
                # قاعدة أقدم من دور الأدمن: شرط الدور القديم يرفض 'admin'
                old = db.execute("SELECT conname FROM pg_constraint WHERE conrelid = 'users'::regclass AND contype = 'c' "
                                 "AND pg_get_constraintdef(oid) LIKE '%chair%' "
                                 "AND pg_get_constraintdef(oid) NOT LIKE '%admin%'").fetchall()
                for r in old:
                    db.execute(f'ALTER TABLE users DROP CONSTRAINT "{r["conname"]}"')
                    db.execute("ALTER TABLE users ADD CONSTRAINT users_role_check "
                               "CHECK (role IN ('student', 'chair', 'admin'))")
            elif "expires_on" not in {r[1] for r in db.execute("PRAGMA table_info(notes)").fetchall()}:
                db.execute("ALTER TABLE notes ADD COLUMN expires_on TEXT")

    def _db(self):
        return self.backend.connect()

    def _upgrade_users(self) -> None:
        """قاعدة أقدم من دور الأدمن: ننقل جدول الحسابات للشكل الجديد دون فقدان أي بيانات."""
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'users'").fetchone()[0]
            if "'admin'" in sql:
                return
            table = SCHEMA.read_text(encoding="utf-8").split(";")[0].split("CREATE TABLE IF NOT EXISTS users", 1)[1]
            db.execute("PRAGMA foreign_keys = OFF")     # حتى لا يحذف استبدال الجدول رسائل الطلبة
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE users_new" + table)
            db.execute("INSERT INTO users_new (id, username, name, password_hash, role) "
                       "SELECT id, username, name, password_hash, role FROM users")
            db.execute("DROP TABLE users")
            db.execute("ALTER TABLE users_new RENAME TO users")
            db.execute("COMMIT")
        finally:
            db.close()

    # ------------------------------------------------------------ المستخدمون
    def add_user(self, username: str, name: str, password: str, role: str = "student") -> int:
        with self._db() as db:
            return db.execute("INSERT INTO users (username, name, password_hash, role, created_at) "
                              "VALUES (?, ?, ?, ?, ?)",
                              (username.strip(), name.strip(), generate_password_hash(password), role, _now())).lastrowid

    def login(self, username: str, password: str) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE lower(username) = lower(?)", (username.strip(),)).fetchone()
        # نفحص كلمة مرور في كل الحالات حتى لا يكشف زمن الرد إن كان الحساب موجوداً
        valid = check_password_hash(row["password_hash"] if row else self._dummy, password)
        return self._user(row) if row and valid and row["active"] else None

    def microsoft_user(self, email: str, name: str, role: str, password: str) -> dict:
        """حساب لمن دخل بمايكروسوفت: اسم المستخدم هو الإيميل. أول مرة بننشئه، وبعدها بنحدّث الاسم والدور."""
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE lower(username) = lower(?)", (email,)).fetchone()
            if row and row["role"] == "admin":       # الدخول بمايكروسوفت لا ينزّل الأدمن إلى طالب
                role = "admin"
            if row is None:
                db.execute("INSERT INTO users (username, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
                           (email, name, generate_password_hash(password), role, _now()))
            elif (row["name"], row["role"]) != (name, role):
                db.execute("UPDATE users SET name = ?, role = ? WHERE id = ?", (name, role, row["id"]))
            row = db.execute("SELECT * FROM users WHERE lower(username) = lower(?)", (email,)).fetchone()
        return self._user(row)

    def reset_user(self, username: str, name: str, password: str, role: str) -> bool:
        """يحدّث كلمة مرور ودور حساب موجود (للحسابات التجريبية). False إذا الحساب مش موجود."""
        with self._db() as db:
            return db.execute("UPDATE users SET name = ?, password_hash = ?, role = ? WHERE lower(username) = lower(?)",
                              (name, generate_password_hash(password), role, username.strip())).rowcount == 1

    def rename_user(self, old: str, new: str) -> bool:
        """يغيّر اسم المستخدم إذا القديم موجود والجديد مش مأخوذ."""
        with self._db() as db:
            taken = db.execute("SELECT 1 FROM users WHERE lower(username) = lower(?)", (new,)).fetchone()
            if taken:
                return False
            return db.execute("UPDATE users SET username = ? WHERE lower(username) = lower(?)", (new, old)).rowcount == 1

    def user(self, user_id: int) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE id = ? AND active = 1", (user_id,)).fetchone()
        return self._user(row) if row else None

    @staticmethod
    def _user(row) -> dict:
        return {k: row[k] for k in ("id", "username", "name", "role")}

    # ------------------------------------------------------------ الرسائل
    def add_message(self, user_id: int, sender: str, text: str, *, action=None, sources=(), steps=(),
                    request_id=None) -> int:
        with self._db() as db:
            return db.execute(
                "INSERT INTO messages (user_id, sender, text, action, sources, steps, request_id) VALUES (?,?,?,?,?,?,?)",
                (user_id, sender, text, action, json.dumps(list(sources), ensure_ascii=False),
                 json.dumps(list(steps), ensure_ascii=False), request_id)).lastrowid

    def mark_forwarded(self, message_id: int, request_id: int) -> None:
        """اقتراح التحويل اللي وافق عليه الطالب صار تحويلاً فعلياً (حتى ما تظهر أزرار الإرسال مرة ثانية)."""
        with self._db() as db:
            db.execute("UPDATE messages SET action = 'escalate', request_id = ? WHERE id = ? AND action = 'offer'",
                       (request_id, message_id))

    def messages(self, user_id: int, limit: int = 60) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM (SELECT * FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ?) AS m "
                              "ORDER BY id", (user_id, limit)).fetchall()
        return [{**dict(r), "sources": json.loads(r["sources"]), "steps": json.loads(r["steps"])} for r in rows]

    def recent_questions(self, user_id: int, count: int = 2) -> list[str]:
        with self._db() as db:
            rows = db.execute("SELECT text FROM messages WHERE user_id = ? AND sender = 'student' "
                              "ORDER BY id DESC LIMIT ?", (user_id, count)).fetchall()
        return [r["text"] for r in reversed(rows)]

    def clear_messages(self, user_id: int) -> None:
        with self._db() as db:
            db.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))

    # ------------------------------------------------------------ الطلبات
    def add_request(self, user_id: int, question: str, reason: str, linked_to: int | None = None) -> int:
        with self._db() as db:
            return db.execute("INSERT INTO requests (user_id, question, reason, linked_to) VALUES (?, ?, ?, ?)",
                              (user_id, question, reason, linked_to)).lastrowid

    def open_requests(self) -> list[dict]:
        """الطلبات المفتوحة الأصلية (بلا المكررة)، لمقارنة السؤال الجديد بها."""
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM requests WHERE status = 'new' AND linked_to IS NULL ORDER BY id")]

    def student_requests(self, user_id: int) -> list[dict]:
        with self._db() as db:
            rows = db.execute(
                "SELECT q.*, r.text AS reply, r.created_at AS replied_at, r.is_public FROM requests q "
                "LEFT JOIN replies r ON r.id = (SELECT MAX(id) FROM replies WHERE request_id = q.id) "
                "WHERE q.user_id = ? ORDER BY q.id DESC", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def unseen_replies(self, user_id: int) -> int:
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM requests WHERE user_id = ? AND status = 'answered' AND seen = 0",
                              (user_id,)).fetchone()[0]

    def mark_seen(self, user_id: int) -> None:
        with self._db() as db:
            db.execute("UPDATE requests SET seen = 1 WHERE user_id = ? AND status = 'answered'", (user_id,))

    def request(self, request_id: int) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT q.*, u.name AS student, u.username AS student_username FROM requests q JOIN users u ON u.id = q.user_id "
                             "WHERE q.id = ?", (request_id,)).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------ رئيسة القسم
    def queue(self) -> list[dict]:
        """الأسئلة المحوّلة: طلب واحد لكل سؤال، مع عدد من سألوه."""
        with self._db() as db:
            rows = db.execute(
                "SELECT q.*, u.name AS student, u.username AS student_username, 1 + (SELECT COUNT(*) FROM requests x WHERE x.linked_to = q.id "
                "AND x.status = 'new') AS askers FROM requests q JOIN users u ON u.id = q.user_id "
                "WHERE q.status = 'new' AND q.linked_to IS NULL ORDER BY askers DESC, q.id").fetchall()
        return [dict(r) for r in rows]

    def askers(self, request_id: int) -> list[dict]:
        """كل الطلبة اللي سألوا هالسؤال (صاحب الطلب والمربوطين فيه)، لشاشة رئيسة القسم."""
        with self._db() as db:
            rows = db.execute(
                "SELECT u.name, u.username FROM requests q JOIN users u ON u.id = q.user_id "
                "WHERE (q.id = ? OR (q.linked_to = ? AND q.status = 'new')) ORDER BY q.id",
                (request_id, request_id)).fetchall()
        return [{"name": r["name"], "username": r["username"]} for r in rows]

    def reply(self, request_id: int, text: str, *, public: bool, expires_on: str | None = None) -> int:
        """يحفظ الرد ويوصله. الرد العام يصل لكل من سأل السؤال نفسه، والشخصي لصاحبه فقط."""
        with self._db() as db:
            row = db.execute("SELECT * FROM requests WHERE id = ? AND status = 'new'", (request_id,)).fetchone()
            if row is None:
                raise LookupError("الطلب غير موجود أو تم الرد عليه")
            linked = [r["id"] for r in db.execute(
                "SELECT id FROM requests WHERE linked_to = ? AND status = 'new' ORDER BY id", (request_id,))]
            for rid in [request_id, *(linked if public else [])]:
                # نسخة واحدة فقط عامة، حتى لا يتكرر الرد في المحفوظات
                db.execute("INSERT INTO replies (request_id, text, is_public, expires_on) VALUES (?, ?, ?, ?)",
                           (rid, text, int(public and rid == request_id), expires_on if public else None))
                db.execute("UPDATE requests SET status = 'answered', seen = 0 WHERE id = ?", (rid,))
            if linked and not public:             # بقي من ينتظر: أول المكررين يصبح الطلب الأصلي
                head, *rest = linked
                db.execute("UPDATE requests SET linked_to = NULL WHERE id = ?", (head,))
                db.executemany("UPDATE requests SET linked_to = ? WHERE id = ?", [(head, r) for r in rest])
            return 1 + (len(linked) if public else 0)

    def public_replies(self, today: dt.date | None = None) -> list[dict]:
        """الردود العامة السارية فقط."""
        today = (today or dt.date.today()).isoformat()
        return [r for r in self.saved_replies() if r["expires_on"] >= today]

    def saved_replies(self) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT r.*, q.question FROM replies r JOIN requests q ON q.id = r.request_id "
                "WHERE r.is_public = 1 ORDER BY r.id DESC")]

    def update_reply(self, reply_id: int, text: str, expires_on: str) -> bool:
        with self._db() as db:
            return db.execute("UPDATE replies SET text = ?, expires_on = ? WHERE id = ? AND is_public = 1",
                              (text, expires_on, reply_id)).rowcount == 1

    def retire_reply(self, reply_id: int) -> bool:
        """يوقف استخدام الرد مع طلبة جدد. يبقى ظاهراً لمن وصله."""
        with self._db() as db:
            return db.execute("UPDATE replies SET is_public = 0 WHERE id = ? AND is_public = 1",
                              (reply_id,)).rowcount == 1

    # ------------------------------------------------------------ الأدمن
    def accounts(self, search: str = "") -> list[dict]:
        like = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT u.id, u.username, u.name, u.role, u.active, u.created_at, "
                "(SELECT COUNT(*) FROM messages m WHERE m.user_id = u.id AND m.sender = 'student') AS questions, "
                "(SELECT COUNT(*) FROM requests q WHERE q.user_id = u.id) AS requests, "
                "(SELECT MAX(created_at) FROM messages m WHERE m.user_id = u.id) AS last_seen "
                "FROM users u WHERE lower(u.username) LIKE lower(?) ESCAPE '\\' OR lower(u.name) LIKE lower(?) ESCAPE '\\' "
                "ORDER BY CASE u.role WHEN 'admin' THEN 0 WHEN 'chair' THEN 1 ELSE 2 END, u.id", (like, like))]

    def set_password(self, user_id: int, password: str) -> bool:
        with self._db() as db:
            return db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                              (generate_password_hash(password), user_id)).rowcount == 1

    def set_active(self, user_id: int, active: bool) -> bool:
        with self._db() as db:
            return db.execute("UPDATE users SET active = ? WHERE id = ?", (int(active), user_id)).rowcount == 1

    def stats(self) -> dict:
        with self._db() as db:
            one = lambda sql: db.execute(sql).fetchone()[0]  # noqa: E731
            return {"students": one("SELECT COUNT(*) FROM users WHERE role = 'student' AND active = 1"),
                    "questions": one("SELECT COUNT(*) FROM messages WHERE sender = 'student'"),
                    "answered": one("SELECT COUNT(*) FROM messages WHERE action = 'answer'"),
                    "errors": one("SELECT COUNT(*) FROM messages WHERE action = 'error'"),
                    "requests": one("SELECT COUNT(*) FROM requests"),
                    "waiting": one("SELECT COUNT(*) FROM requests WHERE status = 'new'"),
                    "public": one("SELECT COUNT(*) FROM replies WHERE is_public = 1")}

    def activity(self, action: str | None = None, limit: int = 50) -> list[dict]:
        """آخر الأسئلة مع ما فعله النظام بكل سؤال، لاكتشاف الأخطاء."""
        with self._db() as db:
            rows = db.execute(
                "SELECT m.id, m.text, m.action, m.steps, m.sources, m.request_id, m.created_at, u.name, u.username, "
                "(SELECT q.text FROM messages q WHERE q.user_id = m.user_id AND q.sender = 'student' AND q.id < m.id "
                "ORDER BY q.id DESC LIMIT 1) AS question, "
                "(SELECT r.status FROM requests r WHERE r.id = m.request_id) AS status "
                "FROM messages m JOIN users u ON u.id = m.user_id WHERE m.sender = 'assistant' "
                "AND (CAST(? AS TEXT) IS NULL OR m.action = ?) ORDER BY m.id DESC LIMIT ?", (action, action, limit)).fetchall()
        return [{**dict(r), "steps": json.loads(r["steps"]), "sources": json.loads(r["sources"])} for r in rows]

    # ------------------------------------------------------------ الإعدادات
    def settings(self) -> dict:
        with self._db() as db:
            return {r["key"]: r["value"] for r in db.execute("SELECT key, value FROM settings")}

    def save_settings(self, values: dict) -> None:
        with self._db() as db:
            db.executemany("INSERT INTO settings (key, value) VALUES (?, ?) "
                           "ON CONFLICT (key) DO UPDATE SET value = excluded.value", list(values.items()))

    def latest_reply(self, user_id: int) -> dict | None:
        """آخر رد لم يره الطالب بعد، لإشعاره."""
        with self._db() as db:
            row = db.execute("SELECT q.id, q.question, (SELECT MAX(r.id) FROM replies r WHERE r.request_id = q.id) AS reply_id "
                             "FROM requests q WHERE q.user_id = ? AND q.status = 'answered' AND q.seen = 0 "
                             "ORDER BY reply_id DESC LIMIT 1", (user_id,)).fetchone()
        return dict(row) if row else None

    def latest_request(self) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT id, question FROM requests WHERE status = 'new' ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------ تحديث البيانات
    def start_run(self, user_id: int) -> int:
        with self._db() as db:
            return db.execute("INSERT INTO data_runs (user_id) VALUES (?)", (user_id,)).lastrowid

    def finish_run(self, run_id: int, status: str, *, passages: int, note: str = "", added: int = 0, modified: int = 0,
                   removed: int = 0) -> None:
        with self._db() as db:
            db.execute("UPDATE data_runs SET status = ?, passages = ?, note = ?, added = ?, modified = ?, removed = ?, "
                       "finished_at = ? WHERE id = ?",
                       (status, passages, note, added, modified, removed, _now(), run_id))

    def close_broken_runs(self) -> None:
        """تشغيل توقف لأن الموقع أُغلق أثناءه."""
        with self._db() as db:
            db.execute("UPDATE data_runs SET status = 'failed', note = 'أُغلق الموقع قبل أن ينتهي التحديث.', "
                       "finished_at = ? WHERE status = 'running'", (_now(),))

    # ------------------------------------------------------------ صورة الحساب
    def set_avatar(self, user_id: int, mime: str, data: bytes) -> None:
        with self._db() as db:
            db.execute("DELETE FROM avatars WHERE user_id = ?", (user_id,))
            db.execute("INSERT INTO avatars (user_id, mime, data) VALUES (?, ?, ?)", (user_id, mime, data))

    def avatar(self, user_id: int) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT mime, data FROM avatars WHERE user_id = ?", (user_id,)).fetchone()
        return {"mime": row["mime"], "data": bytes(row["data"])} if row else None

    def has_avatar(self, user_id: int) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM avatars WHERE user_id = ?", (user_id,)).fetchone() is not None

    def remove_avatar(self, user_id: int) -> bool:
        with self._db() as db:
            return db.execute("DELETE FROM avatars WHERE user_id = ?", (user_id,)).rowcount == 1

    def save_kb(self, run_id: int, files: dict[str, str], keep: int = 2) -> None:
        """يحفظ ملفات البيانات الجديدة (مسار نسبي ← نص) لتحديث ناجح، ويخلي آخر `keep` نسخ بس."""
        with self._db() as db:
            db.executemany("INSERT INTO kb_files (run_id, name, content) VALUES (?, ?, ?)",
                           [(run_id, name, content) for name, content in files.items()])
            kept = [r[0] for r in db.execute("SELECT DISTINCT run_id FROM kb_files ORDER BY run_id DESC").fetchall()][:keep]
            db.execute("DELETE FROM kb_files WHERE run_id NOT IN (" + ",".join("?" * len(kept)) + ")", kept)

    def latest_kb(self) -> dict | None:
        """آخر نسخة بيانات محفوظة من تحديث ناجح: {run_id, finished_at, files}."""
        with self._db() as db:
            row = db.execute("SELECT r.id, r.finished_at FROM data_runs r WHERE r.status = 'ok' AND EXISTS "
                             "(SELECT 1 FROM kb_files k WHERE k.run_id = r.id) ORDER BY r.id DESC LIMIT 1").fetchone()
            if not row:
                return None
            files = {r["name"]: r["content"] for r in db.execute("SELECT name, content FROM kb_files WHERE run_id = ?",
                                                                   (row["id"],)).fetchall()}
        return {"run_id": row["id"], "finished_at": row["finished_at"], "files": files}

    def runs(self, limit: int = 20) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT r.*, u.name AS who FROM data_runs r LEFT JOIN users u ON u.id = r.user_id "
                "ORDER BY r.id DESC LIMIT ?", (limit,))]

    def run_counts(self) -> dict:
        with self._db() as db:
            rows = {r[0]: r[1] for r in db.execute("SELECT status, COUNT(*) FROM data_runs GROUP BY status").fetchall()}
        return {"all": sum(rows.values()), "ok": rows.get("ok", 0), "failed": rows.get("failed", 0)}

    # ------------------------------------------------------------ بيانات تضيفها رئيسة القسم
    def add_note(self, title: str, text: str, category: str, source_url: str | None = None,
                 expires_on: str | None = None) -> int:
        with self._db() as db:
            return db.execute("INSERT INTO notes (title, text, category, source_url, expires_on) VALUES (?, ?, ?, ?, ?)",
                              (title, text, category, source_url or None, expires_on)).lastrowid

    def notes(self, active_only: bool = False, today: dt.date | None = None) -> list[dict]:
        """active_only: الفعّالة واللي ما انتهى تاريخها (هاي اللي بتدخل البحث)."""
        where, params = "", ()
        if active_only:
            where = " WHERE n.active = 1 AND (n.expires_on IS NULL OR n.expires_on >= ?)"
            params = ((today or dt.date.today()).isoformat(),)
        with self._db() as db:
            sql = ("SELECT n.*, f.id AS file_id, f.filename, f.size AS file_size, f.text AS file_text FROM notes n "
                   "LEFT JOIN note_files f ON f.note_id = n.id" + where + " ORDER BY n.active DESC, n.id DESC")
            return [dict(r) for r in db.execute(sql, params)]

    def set_note_file(self, note_id: int, filename: str, mime: str, data: bytes, text: str) -> int:
        """يحفظ ملف المعلومة (ملف واحد لكل معلومة؛ الجديد بيحل محل القديم)."""
        with self._db() as db:
            db.execute("DELETE FROM note_files WHERE note_id = ?", (note_id,))
            return db.execute("INSERT INTO note_files (note_id, filename, mime, size, data, text) VALUES (?, ?, ?, ?, ?, ?)",
                              (note_id, filename, mime, len(data), data, text)).lastrowid

    def remove_note_file(self, note_id: int) -> bool:
        with self._db() as db:
            return db.execute("DELETE FROM note_files WHERE note_id = ?", (note_id,)).rowcount == 1

    def note_file(self, file_id: int) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT f.*, n.active FROM note_files f JOIN notes n ON n.id = f.note_id WHERE f.id = ?",
                             (file_id,)).fetchone()
        if not row:
            return None
        out = dict(row)
        out["data"] = bytes(out["data"])            # Postgres بيرجع memoryview
        return out

    def update_note(self, note_id: int, title: str, text: str, category: str, source_url: str | None = None,
                    expires_on: str | None = None) -> bool:
        with self._db() as db:
            return db.execute("UPDATE notes SET title = ?, text = ?, category = ?, source_url = ?, expires_on = ?, "
                              "active = 1, updated_at = ? WHERE id = ?",
                              (title, text, category, source_url or None, expires_on, _now(), note_id)).rowcount == 1

    def retire_note(self, note_id: int) -> bool:
        with self._db() as db:
            return db.execute("UPDATE notes SET active = 0 WHERE id = ? AND active = 1", (note_id,)).rowcount == 1
