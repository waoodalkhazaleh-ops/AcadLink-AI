import sqlite3
import hashlib
import secrets
import hmac
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path(__file__).resolve().parent / "acadlink.db"


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# Password security

def hash_password(password):
    salt = secrets.token_hex(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        600000
    ).hex()

    return salt + ":" + hashed


def verify_password(password, stored_password):
    salt, saved_hash = stored_password.split(":", 1)

    calculated_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        600000
    ).hex()

    return hmac.compare_digest(
        calculated_hash, saved_hash
    )


# User management

def create_user(university_id, full_name,
                password, role="student"):

    if role not in ("student", "admin"):
        raise ValueError("Invalid role")

    if not university_id.strip() or not full_name.strip():
        raise ValueError("Missing user information")

    if len(password) < 8:
        raise ValueError("Password is too short")

    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO users
            (university_id, full_name, password_hash, role)
            VALUES (?, ?, ?, ?)
        """, (
            university_id.strip(),
            full_name.strip(),
            hash_password(password),
            role
        ))

        return cursor.lastrowid


def login(university_id, password):
    with get_connection() as conn:
        user = conn.execute("""
            SELECT * FROM users
            WHERE university_id = ?
        """, (university_id,)).fetchone()

        if user and verify_password(
            password, user["password_hash"]
        ):
            return {
                "user_id": user["user_id"],
                "full_name": user["full_name"],
                "university_id": user["university_id"],
                "role": user["role"]
            }

        return None


def require_role(conn, user_id, role):
    user = conn.execute("""
        SELECT role FROM users
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    if not user or user["role"] != role:
        raise PermissionError("Access denied")


# Conversation management

def create_conversation(user_id):
    with get_connection() as conn:
        require_role(conn, user_id, "student")

        cursor = conn.execute("""
            INSERT INTO conversations (user_id)
            VALUES (?)
        """, (user_id,))

        return cursor.lastrowid


def save_message(user_id, conversation_id,
                 sender, content):

    with get_connection() as conn:
        require_role(conn, user_id, "student")

        conversation = conn.execute("""
            SELECT conversation_id
            FROM conversations
            WHERE conversation_id = ?
            AND user_id = ?
        """, (conversation_id, user_id)).fetchone()

        if not conversation:
            raise PermissionError("Access denied")

        conn.execute("""
            INSERT INTO messages
            (conversation_id, sender, content)
            VALUES (?, ?, ?)
        """, (conversation_id, sender, content))


def get_messages(user_id, conversation_id):
    with get_connection() as conn:
        require_role(conn, user_id, "student")

        rows = conn.execute("""
            SELECT messages.*
            FROM messages
            JOIN conversations USING (conversation_id)
            WHERE conversation_id = ?
            AND conversations.user_id = ?
            ORDER BY message_id
        """, (conversation_id, user_id)).fetchall()

        return [dict(row) for row in rows]


# Human intervention requests

def create_request(user_id, question):
    with get_connection() as conn:
        require_role(conn, user_id, "student")

        cursor = conn.execute("""
            INSERT INTO requests
            (user_id, question, status)
            VALUES (?, ?, 'new')
        """, (user_id, question))

        return cursor.lastrowid


def get_student_requests(user_id):
    with get_connection() as conn:
        require_role(conn, user_id, "student")

        rows = conn.execute("""
            SELECT * FROM requests
            WHERE user_id = ?
            ORDER BY request_id DESC
        """, (user_id,)).fetchall()

        return [dict(row) for row in rows]


def get_all_requests(admin_id):
    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        rows = conn.execute("""
            SELECT requests.*, users.full_name,
                   users.university_id
            FROM requests
            JOIN users ON requests.user_id = users.user_id
            ORDER BY request_id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def update_request_status(admin_id, request_id, status):
    if status not in ("new", "in_review"):
        raise ValueError("Invalid status")

    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        conn.execute("""
            UPDATE requests
            SET status = ?
            WHERE request_id = ?
            AND status != 'answered'
        """, (status, request_id))


def reply_to_request(admin_id, request_id, reply):
    if not reply.strip():
        raise ValueError("Reply cannot be empty")

    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        conn.execute("""
            INSERT INTO request_replies
            (request_id, admin_id, reply)
            VALUES (?, ?, ?)
        """, (request_id, admin_id, reply))

        conn.execute("""
            UPDATE requests
            SET status = 'answered'
            WHERE request_id = ?
        """, (request_id,))


def get_request_replies(user_id, request_id):
    with get_connection() as conn:
        require_role(conn, user_id, "student")

        rows = conn.execute("""
            SELECT request_replies.*
            FROM request_replies
            JOIN requests USING (request_id)
            WHERE request_id = ?
            AND requests.user_id = ?
            ORDER BY reply_id
        """, (request_id, user_id)).fetchall()

        return [dict(row) for row in rows]


# Knowledge gaps

def save_knowledge_gap(question):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO knowledge_gaps (question)
            VALUES (?)
        """, (question,))


# Dashboard statistics

def get_statistics(admin_id):
    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        stats = {}

        for table in [
            "documents",
            "chunks",
            "requests",
            "knowledge_gaps"
        ]:
            stats[table] = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

        for status in [
            "new", "in_review", "answered"
        ]:
            stats[status] = conn.execute("""
                SELECT COUNT(*) FROM requests
                WHERE status = ?
            """, (status,)).fetchone()[0]

        return stats


if __name__ == "__main__":
    with get_connection() as conn:
        print("Database connection: OK")

        print("Database integrity:",
              conn.execute(
                  "PRAGMA integrity_check"
              ).fetchone()[0])

        print("Database manager loaded successfully!")