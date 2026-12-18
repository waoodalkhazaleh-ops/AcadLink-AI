import sqlite3
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "acadlink.db"
DATA_DIR = BASE_DIR.parent / "preprocessing" / "output"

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

            CREATE INDEX IF NOT EXISTS idx_chunks_doc
                ON chunks(doc_uid);

            CREATE INDEX IF NOT EXISTS idx_chunks_category
                ON chunks(category);

            CREATE INDEX IF NOT EXISTS idx_requests_user
                ON requests(user_id);
        """)

        catalog = json.loads(
            (DATA_DIR / "documents_catalog.json")
            .read_text(encoding="utf-8")
        )

        for doc in catalog["documents"]:
            conn.execute("""
                INSERT INTO documents
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(doc_uid) DO UPDATE SET
                    document_title = excluded.document_title,
                    category = excluded.category,
                    source_url = excluded.source_url,
                    verification_status =
                        excluded.verification_status,
                    metadata = excluded.metadata
            """, (
                doc["doc_uid"],
                doc["document_title"],
                doc.get("category"),
                doc.get("source_url"),
                doc.get("verification_status"),
                json.dumps(doc, ensure_ascii=False)
            ))

        with (DATA_DIR / "chunks.jsonl").open(
            encoding="utf-8"
        ) as file:

            for line in file:
                if not line.strip():
                    continue

                chunk = json.loads(line)

                conn.execute("""
                    INSERT INTO chunks
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        doc_uid = excluded.doc_uid,
                        text = excluded.text,
                        text_normalized =
                            excluded.text_normalized,
                        category = excluded.category,
                        verification_status =
                            excluded.verification_status,
                        needs_review = excluded.needs_review,
                        metadata = excluded.metadata
                """, (
                    chunk["chunk_id"],
                    chunk["doc_uid"],
                    chunk["text"],
                    chunk["text_normalized"],
                    chunk.get("category"),
                    chunk.get("verification_status"),
                    int(chunk.get("needs_review", False)),
                    json.dumps(chunk, ensure_ascii=False)
                ))

        conn.commit()

        print("Database created successfully!")

        for table in [
            "users",
            "documents",
            "chunks",
            "conversations",
            "messages",
            "requests",
            "request_replies",
            "knowledge_gaps"
        ]:
            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(f"{table}: {count}")

        print("Database integrity:",
              conn.execute(
                  "PRAGMA integrity_check"
              ).fetchone()[0])

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

if __name__ == "__main__":
    init_db()