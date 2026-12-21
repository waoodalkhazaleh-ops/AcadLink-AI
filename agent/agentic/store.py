"""Inquiry storage and the inquiry status state machine.

SQLite (Python standard library) keeps the module dependency-free; the
backend (Part 5) can swap it for its own database behind the same
methods.

Status machine (FR-10):

    NEW ──answered by agent──▶ ANSWERED ──closed──▶ CLOSED
     │                            │ ▲
     │ escalated                  │ │ chair replied
     ▼                            ▼ │
    UNDER_REVIEW ◀──reopened (answer not helpful)
     │
     └──closed──▶ CLOSED
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from .schemas import Inquiry, InquiryStatus as S

ALLOWED_TRANSITIONS: dict[S, set[S]] = {
    S.NEW: {S.ANSWERED, S.UNDER_REVIEW, S.CLOSED},
    S.UNDER_REVIEW: {S.ANSWERED, S.CLOSED},
    S.ANSWERED: {S.UNDER_REVIEW, S.CLOSED},
    S.CLOSED: set(),
}


class InvalidTransition(ValueError):
    pass


class AccessDenied(PermissionError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


_SCHEMA = """
CREATE TABLE IF NOT EXISTS inquiries (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id        TEXT NOT NULL,
    question          TEXT NOT NULL,
    status            TEXT NOT NULL,
    category          TEXT,
    action            TEXT NOT NULL,
    bot_answer        TEXT,
    chair_answer      TEXT,
    escalation_reason TEXT,
    flags             TEXT NOT NULL DEFAULT '[]',
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    answered_at       TEXT,
    parent_id         INTEGER REFERENCES inquiries(id)  -- same question already under review
);
CREATE INDEX IF NOT EXISTS idx_inq_student ON inquiries(student_id);
CREATE INDEX IF NOT EXISTS idx_inq_status  ON inquiries(status);

CREATE TABLE IF NOT EXISTS inquiry_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    inquiry_id  INTEGER NOT NULL REFERENCES inquiries(id),
    actor       TEXT NOT NULL,          -- agent / student / chair
    event       TEXT NOT NULL,          -- created / status_changed / note
    from_status TEXT,
    to_status   TEXT,
    detail      TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evt_inquiry ON inquiry_events(inquiry_id);

-- Answers approved by the chair, reused for future students
CREATE TABLE IF NOT EXISTS learned_answers (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    question          TEXT NOT NULL,
    answer            TEXT NOT NULL,
    category          TEXT,
    source_inquiry_id INTEGER REFERENCES inquiries(id),
    approved_by       TEXT NOT NULL DEFAULT 'chair',
    active            INTEGER NOT NULL DEFAULT 1,
    times_used        INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
"""


class InquiryStore:
    def __init__(self, path: str = ":memory:"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self._migrate()

    def close(self) -> None:
        self.conn.close()

    def __del__(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def _migrate(self) -> None:
        """Add columns introduced after a database file was first created."""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(inquiries)")}
        if "parent_id" not in cols:
            self.conn.execute("ALTER TABLE inquiries ADD COLUMN parent_id INTEGER")
            self.conn.commit()

    # ------------------------------------------------------------ helpers
    def _row(self, row: sqlite3.Row) -> Inquiry:
        return Inquiry(
            id=row["id"], student_id=row["student_id"], question=row["question"],
            status=S(row["status"]), category=row["category"], action=row["action"],
            bot_answer=row["bot_answer"], chair_answer=row["chair_answer"],
            escalation_reason=row["escalation_reason"],
            flags=json.loads(row["flags"]), created_at=row["created_at"],
            updated_at=row["updated_at"], answered_at=row["answered_at"],
            parent_id=row["parent_id"],
        )

    def _log(self, inquiry_id: int, actor: str, event: str, *,
             from_status: S | None = None, to_status: S | None = None,
             detail: str | None = None, at: datetime | None = None) -> None:
        self.conn.execute(
            "INSERT INTO inquiry_events (inquiry_id, actor, event, from_status,"
            " to_status, detail, created_at) VALUES (?,?,?,?,?,?,?)",
            (inquiry_id, actor, event,
             from_status.value if from_status else None,
             to_status.value if to_status else None,
             detail, _iso(at or _now())),
        )

    # ------------------------------------------------------------ create / read
    def create(self, student_id: str, question: str, *, category: str | None,
               action: str, flags: list[str] | None = None,
               at: datetime | None = None) -> Inquiry:
        ts = _iso(at or _now())
        cur = self.conn.execute(
            "INSERT INTO inquiries (student_id, question, status, category, action,"
            " flags, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (student_id, question, S.NEW.value, category, action,
             json.dumps(flags or [], ensure_ascii=False), ts, ts),
        )
        inquiry_id = cur.lastrowid
        self._log(inquiry_id, "agent", "created", to_status=S.NEW, at=at)
        self.conn.commit()
        return self.get(inquiry_id)

    def get(self, inquiry_id: int) -> Inquiry:
        row = self.conn.execute("SELECT * FROM inquiries WHERE id=?",
                                (inquiry_id,)).fetchone()
        if row is None:
            raise KeyError(f"inquiry {inquiry_id} not found")
        return self._row(row)

    def get_for_student(self, inquiry_id: int, student_id: str) -> Inquiry:
        """FR-09: a student can only see their own inquiries."""
        inquiry = self.get(inquiry_id)
        if inquiry.student_id != student_id:
            raise AccessDenied("this inquiry belongs to another student")
        return inquiry

    def list_for_student(self, student_id: str) -> list[Inquiry]:
        rows = self.conn.execute(
            "SELECT * FROM inquiries WHERE student_id=? ORDER BY id DESC",
            (student_id,)).fetchall()
        return [self._row(r) for r in rows]

    def children(self, parent_id: int) -> list[Inquiry]:
        """Inquiries linked to an earlier inquiry with the same question."""
        rows = self.conn.execute(
            "SELECT * FROM inquiries WHERE parent_id=? ORDER BY id",
            (parent_id,)).fetchall()
        return [self._row(r) for r in rows]

    def list_by_status(self, *statuses: S) -> list[Inquiry]:
        marks = ",".join("?" * len(statuses))
        rows = self.conn.execute(
            f"SELECT * FROM inquiries WHERE status IN ({marks}) ORDER BY id",
            [s.value for s in statuses]).fetchall()
        return [self._row(r) for r in rows]

    def all(self) -> list[Inquiry]:
        return [self._row(r) for r in
                self.conn.execute("SELECT * FROM inquiries ORDER BY id")]

    def events(self, inquiry_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM inquiry_events WHERE inquiry_id=? ORDER BY id",
            (inquiry_id,)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------ updates
    def transition(self, inquiry_id: int, to: S, *, actor: str,
                   detail: str | None = None, at: datetime | None = None,
                   **fields) -> Inquiry:
        """Move an inquiry to a new status, enforcing ALLOWED_TRANSITIONS."""
        current = self.get(inquiry_id)
        if to not in ALLOWED_TRANSITIONS[current.status]:
            raise InvalidTransition(
                f"{current.status.value} -> {to.value} is not allowed")
        ts = _iso(at or _now())
        sets = {"status": to.value, "updated_at": ts}
        if to is S.ANSWERED:
            sets["answered_at"] = ts
        if "flags" in fields:
            fields["flags"] = json.dumps(fields["flags"], ensure_ascii=False)
        sets.update(fields)
        cols = ", ".join(f"{k}=?" for k in sets)
        self.conn.execute(f"UPDATE inquiries SET {cols} WHERE id=?",
                          [*sets.values(), inquiry_id])
        self._log(inquiry_id, actor, "status_changed", from_status=current.status,
                  to_status=to, detail=detail, at=at)
        self.conn.commit()
        return self.get(inquiry_id)

    def update_fields(self, inquiry_id: int, **fields) -> Inquiry:
        """Update columns that are not the status (question, action, flags)."""
        allowed = {"question", "category", "action", "flags", "parent_id"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"cannot update {unknown}")
        if "flags" in fields:
            fields["flags"] = json.dumps(fields["flags"], ensure_ascii=False)
        fields["updated_at"] = _iso(_now())
        cols = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE inquiries SET {cols} WHERE id=?",
                          [*fields.values(), inquiry_id])
        self.conn.commit()
        return self.get(inquiry_id)

    def note(self, inquiry_id: int, actor: str, detail: str) -> None:
        self._log(inquiry_id, actor, "note", detail=detail)
        self.conn.commit()

    def add_flags(self, inquiry_id: int, *flags: str) -> Inquiry:
        inquiry = self.get(inquiry_id)
        merged = list(dict.fromkeys([*inquiry.flags, *flags]))
        self.conn.execute("UPDATE inquiries SET flags=? WHERE id=?",
                          (json.dumps(merged, ensure_ascii=False), inquiry_id))
        self.conn.commit()
        return self.get(inquiry_id)

    # ------------------------------------------------------------ follow-up
    def overdue(self, sla_hours: int, now: datetime | None = None) -> list[Inquiry]:
        """Inquiries waiting for the chair longer than the SLA."""
        limit = (now or _now()) - timedelta(hours=sla_hours)
        return [i for i in self.list_by_status(S.UNDER_REVIEW)
                if datetime.fromisoformat(i.updated_at) < limit]

    # ------------------------------------------------------------ learned answers
    def add_learned(self, question: str, answer: str, *, category: str | None,
                    source_inquiry_id: int | None = None,
                    approved_by: str = "chair") -> dict:
        ts = _iso(_now())
        cur = self.conn.execute(
            "INSERT INTO learned_answers (question, answer, category, source_inquiry_id,"
            " approved_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
            (question, answer, category, source_inquiry_id, approved_by, ts, ts))
        self.conn.commit()
        return self.get_learned(cur.lastrowid)

    def get_learned(self, learned_id: int) -> dict:
        row = self.conn.execute("SELECT * FROM learned_answers WHERE id=?",
                                (learned_id,)).fetchone()
        if row is None:
            raise KeyError(f"learned answer {learned_id} not found")
        return dict(row)

    def list_learned(self, active_only: bool = True) -> list[dict]:
        sql = "SELECT * FROM learned_answers"
        if active_only:
            sql += " WHERE active=1"
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY id")]

    def update_learned(self, learned_id: int, **fields) -> dict:
        allowed = {"question", "answer", "category", "active"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"cannot update {unknown}")
        fields["updated_at"] = _iso(_now())
        cols = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE learned_answers SET {cols} WHERE id=?",
                          [*fields.values(), learned_id])
        self.conn.commit()
        return self.get_learned(learned_id)

    def count_learned_use(self, learned_id: int) -> None:
        self.conn.execute("UPDATE learned_answers SET times_used = times_used + 1"
                          " WHERE id=?", (learned_id,))
        self.conn.commit()
