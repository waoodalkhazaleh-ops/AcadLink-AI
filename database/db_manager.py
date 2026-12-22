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


# Knowledge and announcement management

import json


def get_documents(admin_id):

    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        rows = conn.execute(
            """
            SELECT *
            FROM documents
            ORDER BY document_title
                            """
        ).fetchall()

        return [dict(row) for row in rows]


def add_document(
    admin_id, title, category,
    source_url, content
):

    if not title.strip() or not content.strip():
        raise ValueError("Title and content are required")

    doc_uid = "DOC-" + secrets.token_hex(16)

    metadata = json.dumps(
        {
            "doc_uid": doc_uid,
            "document_title": title.strip(),
            "category": category,
            "source_url": source_url,
            "verification_status": "Pending"
        }, ensure_ascii=False
    )

    with get_connection() as conn:

        require_role(conn, admin_id, "admin")

        conn.execute(
            """
            INSERT INTO documents (doc_uid,
                                   document_title,
                                   category,
                                   source_url,
                                   verification_status,
                                   metadata)
            VALUES (?, ?, ?, ?, ?, ?)
                     """, (
                doc_uid,
                title.strip(),
                category,
                source_url,
                "Pending",
                metadata
            )
        )

        cursor = conn.execute(
            """
            INSERT INTO document_versions (doc_uid,
                                           version_number,
                                           document_title,
                                           category,
                                           source_url,
                                           verification_status,
                                           content,
                                           metadata,
                                           updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                              """, (
                doc_uid,
                1,
                title.strip(),
                category,
                source_url,
                "Pending",
                content.strip(),
                metadata,
                admin_id
            )
        )

        version_id = cursor.lastrowid

        conn.execute(
            """
            INSERT INTO reindex_queue (doc_uid,
                                       version_id)
            VALUES (?, ?)
                     """, (doc_uid, version_id)
        )

        return doc_uid


def update_document(
    admin_id, doc_uid, title,
    category, source_url, content
):

    if not title.strip() or not content.strip():
        raise ValueError("Title and content are required")

    with get_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        require_role(conn, admin_id, "admin")

        document = conn.execute(
            """
            SELECT *
            FROM documents
            WHERE doc_uid = ?
                                """, (doc_uid,)
        ).fetchone()

        if not document:
            raise ValueError("Document not found")

        version_number = conn.execute(
            """
            SELECT COALESCE(MAX(version_number), 0) + 1
            FROM document_versions
            WHERE doc_uid = ?
                                      """, (doc_uid,)
        ).fetchone()[0]

        metadata = json.loads(document["metadata"])

        metadata.update({
            "document_title": title.strip(),
            "category": category,
            "source_url": source_url,
            "verification_status": "Pending"
        })

        metadata = json.dumps(
            metadata,
            ensure_ascii=False
        )

        conn.execute(
            """
            UPDATE documents
            SET document_title      = ?,
                category            = ?,
                source_url          = ?,
                verification_status = ?,
                metadata            = ?
            WHERE doc_uid = ?
                     """, (
                title.strip(),
                category,
                source_url,
                "Pending",
                metadata,
                doc_uid
            )
        )

        cursor = conn.execute(
            """
            INSERT INTO document_versions (doc_uid,
                                           version_number,
                                           document_title,
                                           category,
                                           source_url,
                                           verification_status,
                                           content,
                                           metadata,
                                           updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                              """, (
                doc_uid,
                version_number,
                title.strip(),
                category,
                source_url,
                "Pending",
                content.strip(),
                metadata,
                admin_id
            )
        )

        version_id = cursor.lastrowid

        conn.execute(
            """
            INSERT INTO reindex_queue (doc_uid,
                                       version_id)
            VALUES (?, ?)
                     """, (doc_uid, version_id)
        )

        return version_number


def get_document_versions(admin_id, doc_uid):

    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        rows = conn.execute(
            """
            SELECT *
            FROM document_versions
            WHERE doc_uid = ?
            ORDER BY version_number DESC
                            """, (doc_uid,)
        ).fetchall()

        return [dict(row) for row in rows]


# Academic announcements

def add_announcement(admin_id, title, content):

    if not title.strip() or not content.strip():
        raise ValueError("Title and content are required")

    with get_connection() as conn:

        require_role(conn, admin_id, "admin")

        cursor = conn.execute(
            """
            INSERT INTO announcements (title,
                                       content,
                                       admin_id)
            VALUES (?, ?, ?)
                              """, (
                title.strip(),
                content.strip(),
                admin_id
            )
        )

        return cursor.lastrowid


def update_announcement(
    admin_id, announcement_id,
    title, content, is_active=True
):

    if not title.strip() or not content.strip():
        raise ValueError("Title and content are required")

    with get_connection() as conn:

        require_role(conn, admin_id, "admin")

        cursor = conn.execute(
            """
            UPDATE announcements
            SET title      = ?,
                content    = ?,
                is_active  = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE announcement_id = ?
                              """, (
                title.strip(),
                content.strip(),
                int(is_active),
                announcement_id
            )
        )

        if cursor.rowcount == 0:
            raise ValueError("Announcement not found")


def get_announcements(user_id):

    with get_connection() as conn:

        user = conn.execute(
            """
            SELECT role
            FROM users
            WHERE user_id = ?
                            """, (user_id,)
        ).fetchone()

        if not user:
            raise PermissionError("Access denied")

        if user["role"] == "admin":

            rows = conn.execute(
                """
                SELECT *
                FROM announcements
                ORDER BY announcement_id DESC
                                """
            ).fetchall()

        else:

            rows = conn.execute(
                """
                SELECT *
                FROM announcements
                WHERE is_active = 1
                ORDER BY announcement_id DESC
                                """
            ).fetchall()

        return [dict(row) for row in rows]


# Re-indexing management

def get_reindex_jobs(admin_id):

    with get_connection() as conn:
        require_role(conn, admin_id, "admin")

        rows = conn.execute(
            """
            SELECT reindex_queue.*,
                   documents.document_title,
                   document_versions.version_number
            FROM reindex_queue
                     JOIN documents
                          ON reindex_queue.doc_uid =
                             documents.doc_uid
                     JOIN document_versions
                          ON reindex_queue.version_id =
                             document_versions.version_id
            ORDER BY job_id DESC
                            """
        ).fetchall()

        return [dict(row) for row in rows]


if __name__ == "__main__":
    with get_connection() as conn:
        print("Database connection: OK")

        print("Database integrity:",
              conn.execute(
                  "PRAGMA integrity_check"
              ).fetchone()[0])

        print("Database manager loaded successfully!")