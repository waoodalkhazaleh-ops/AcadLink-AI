"""كل عمليات قاعدة البيانات. الواجهة والوكلاء لا يكتبون SQL.

قاعدتان لا تُكسران:
- كل قراءة لبيانات طالب تمر بـ user_id، فلا يرى طالب رسائل غيره أو طلباته.
- الرد الشخصي لا يخرج أبداً من public_replies().
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from database.backend import Backend
from shared import settings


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
        self._migrate()
        self._dummy = generate_password_hash("no-such-user")

    def _migrate(self) -> None:
        """أعمدة انضافت بعد ما انعملت القاعدة (Neon القديمة مثلاً). ما بتعمل إشي إذا العمود موجود."""
        with self._db() as db:
            if self.backend.postgres:
                db.execute("ALTER TABLE notes ADD COLUMN IF NOT EXISTS expires_on TEXT")
            elif "expires_on" not in {r[1] for r in db.execute("PRAGMA table_info(notes)").fetchall()}:
                db.execute("ALTER TABLE notes ADD COLUMN expires_on TEXT")

    def _db(self):
        return self.backend.connect()

    # ------------------------------------------------------------ المستخدمون
    def add_user(self, username: str, name: str, password: str, role: str = "student") -> int:
        with self._db() as db:
            return db.execute("INSERT INTO users (username, name, password_hash, role) VALUES (?, ?, ?, ?)",
                              (username.strip(), name.strip(), generate_password_hash(password), role)).lastrowid

    def login(self, username: str, password: str) -> dict | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE lower(username) = lower(?)", (username.strip(),)).fetchone()
        # نفحص كلمة مرور في كل الحالات حتى لا يكشف زمن الرد إن كان الحساب موجوداً
        valid = check_password_hash(row["password_hash"] if row else self._dummy, password)
        return self._user(row) if row and valid else None

    def microsoft_user(self, email: str, name: str, role: str, password: str) -> dict:
        """حساب لمن دخل بمايكروسوفت: اسم المستخدم هو الإيميل. أول مرة بننشئه، وبعدها بنحدّث الاسم والدور."""
        with self._db() as db:
            row = db.execute("SELECT * FROM users WHERE lower(username) = lower(?)", (email,)).fetchone()
            if row is None:
                db.execute("INSERT INTO users (username, name, password_hash, role) VALUES (?, ?, ?, ?)",
                           (email, name, generate_password_hash(password), role))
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
            row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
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
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        with self._db() as db:
            return db.execute("UPDATE notes SET title = ?, text = ?, category = ?, source_url = ?, expires_on = ?, "
                              "active = 1, updated_at = ? WHERE id = ?",
                              (title, text, category, source_url or None, expires_on, now, note_id)).rowcount == 1

    def retire_note(self, note_id: int) -> bool:
        with self._db() as db:
            return db.execute("UPDATE notes SET active = 0 WHERE id = ? AND active = 1", (note_id,)).rowcount == 1
