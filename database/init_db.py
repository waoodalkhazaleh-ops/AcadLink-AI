import sqlite3
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "acadlink.db"
DATA_DIR = BASE_DIR.parent / "data_collection"
CORPUS_PATH = DATA_DIR / "corpus" / "documents.jsonl"
CHUNKS_PATH = DATA_DIR / "preprocessed" / "chunks.jsonl"


def init_db():

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    try:

        conn.executescript("""

            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                university_id TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK(role IN ('student', 'admin')),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS documents (
                doc_uid TEXT PRIMARY KEY,
                document_title TEXT NOT NULL,
                category TEXT,
                source_url TEXT,
                verification_status TEXT,
                metadata TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_uid TEXT NOT NULL,
                text TEXT NOT NULL,
                text_normalized TEXT NOT NULL,
                category TEXT,
                verification_status TEXT,
                needs_review INTEGER,
                metadata TEXT NOT NULL,
                FOREIGN KEY(doc_uid)
                    REFERENCES documents(doc_uid)
            );

            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id)
                    REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                sender TEXT NOT NULL
                    CHECK(sender IN ('student', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(conversation_id)
                    REFERENCES conversations(conversation_id)
            );

            CREATE TABLE IF NOT EXISTS requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                status TEXT DEFAULT 'new'
                    CHECK(status IN (
                        'new', 'in_review', 'answered'
                    )),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id)
                    REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS request_replies (
                reply_id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                admin_id INTEGER NOT NULL,
                reply TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(request_id)
                    REFERENCES requests(request_id),
                FOREIGN KEY(admin_id)
                    REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS knowledge_gaps (
                gap_id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS announcements (
                announcement_id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                admin_id INTEGER NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
                    CHECK(is_active IN (0, 1)),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(admin_id)
                    REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS document_versions (
                version_id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_uid TEXT NOT NULL,
                version_number INTEGER NOT NULL
                    CHECK(version_number >= 1),
                document_title TEXT NOT NULL,
                category TEXT,
                source_url TEXT,
                verification_status TEXT,
                content TEXT NOT NULL,
                metadata TEXT NOT NULL,
                updated_by INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(doc_uid, version_number),
                FOREIGN KEY(doc_uid)
                    REFERENCES documents(doc_uid),
                FOREIGN KEY(updated_by)
                    REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS reindex_queue (
                job_id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_uid TEXT NOT NULL,
                version_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN (
                        'pending',
                        'processing',
                        'completed',
                        'failed'
                    )),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,
                FOREIGN KEY(doc_uid)
                    REFERENCES documents(doc_uid),
                FOREIGN KEY(version_id)
                    REFERENCES document_versions(version_id)
            );

            CREATE INDEX IF NOT EXISTS idx_chunks_doc
                ON chunks(doc_uid);

            CREATE INDEX IF NOT EXISTS idx_chunks_category
                ON chunks(category);

            CREATE INDEX IF NOT EXISTS idx_requests_user
                ON requests(user_id);

            CREATE INDEX IF NOT EXISTS idx_document_versions
                ON document_versions(doc_uid);

            CREATE INDEX IF NOT EXISTS idx_reindex_status
                ON reindex_queue(status);

            CREATE INDEX IF NOT EXISTS idx_announcements_active
                ON announcements(is_active);

        """)

        # The new corpus uses kb_id instead of doc_uid.
        # Keep all corpus records for traceability, including excluded records.
        with CORPUS_PATH.open(encoding="utf-8") as file:
            for line in file:
                if not line.strip():
                    continue
                doc = json.loads(line)
                status = doc.get("effective_status") or doc.get("verification_status")
                metadata = json.dumps(doc, ensure_ascii=False)
                values = (
                    doc["kb_id"], doc["title"], doc.get("category"),
                    doc.get("source_url"), status, metadata
                )
                conn.execute("""
                    INSERT INTO documents (
                        doc_uid, document_title, category, source_url,
                        verification_status, metadata
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(doc_uid) DO NOTHING
                """, values)

                # The first version contains the corpus text, not joined chunks.
                conn.execute("""
                    INSERT INTO document_versions (
                        doc_uid, version_number, document_title,
                        category, source_url, verification_status,
                        content, metadata, updated_by
                    ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, NULL)
                    ON CONFLICT(doc_uid, version_number) DO NOTHING
                """, (
                    doc["kb_id"], doc["title"], doc.get("category"),
                    doc.get("source_url"), status, doc.get("text") or "",
                    metadata
                ))

        # Only the prepared retrieval chunks are imported.
        with CHUNKS_PATH.open(encoding="utf-8") as file:
            for line in file:
                if not line.strip():
                    continue
                chunk = json.loads(line)
                status = chunk.get("effective_status") or chunk.get("verification_status")
                if status not in ("Verified", "Pending"):
                    raise ValueError("Unexpected retrieval chunk status: " + str(status))
                conn.execute("""
                    INSERT INTO chunks (
                        chunk_id, doc_uid, text, text_normalized, category,
                        verification_status, needs_review, metadata
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chunk_id) DO NOTHING
                """, (
                    chunk["chunk_id"], chunk["kb_id"], chunk["text"],
                    " ".join(chunk["tokens"]), chunk.get("category"),
                    status, int(status != "Verified"),
                    json.dumps(chunk, ensure_ascii=False)
                ))

        conn.commit()

        print("Database initialized successfully!")

        tables = [
            "users",
            "documents",
            "chunks",
            "conversations",
            "messages",
            "requests",
            "request_replies",
            "knowledge_gaps",
            "announcements",
            "document_versions",
            "reindex_queue"
        ]

        for table in tables:

            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(f"{table}: {count}")

        print(
            "Database integrity:",
            conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]
        )

        foreign_key_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        print(
            "Foreign key errors:",
            len(foreign_key_errors)
        )

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


if __name__ == "__main__":
    init_db()
