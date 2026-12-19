"""Local student account requests; administrators verify identity before approval."""
import db_manager as db

def ensure_table():
    with db.get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS account_requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                university_id TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

def submit(university_id, full_name, password):
    university_id, full_name = university_id.strip(), full_name.strip()
    if not university_id or not full_name or len(university_id) > 80 or len(full_name) > 160:
        raise ValueError("أدخلي الاسم والرقم الجامعي بشكل صحيح.")
    if not 8 <= len(password) <= 128:
        raise ValueError("كلمة المرور يجب أن تكون بين 8 و128 حرفًا.")
    ensure_table()
    hashed = db.hash_password(password)
    with db.get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM users WHERE university_id = ?", (university_id,)).fetchone() or conn.execute("SELECT 1 FROM account_requests WHERE university_id = ?", (university_id,)).fetchone():
            raise ValueError("هذا المعرّف مسجل أو يوجد طلب سابق بانتظار المراجعة.")
        conn.execute("INSERT INTO account_requests (university_id, full_name, password_hash) VALUES (?, ?, ?)", (university_id, full_name, hashed))

def pending(admin_id):
    ensure_table()
    with db.get_connection() as conn:
        db.require_role(conn, admin_id, "admin")
        return [dict(row) for row in conn.execute("SELECT request_id, university_id, full_name, created_at FROM account_requests ORDER BY created_at")]

def decide(admin_id, request_id, approve):
    ensure_table()
    with db.get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        db.require_role(conn, admin_id, "admin")
        row = conn.execute("SELECT * FROM account_requests WHERE request_id = ?", (request_id,)).fetchone()
        if row is None:
            raise ValueError("الطلب غير موجود أو تمت مراجعته مسبقًا.")
        if approve:
            if conn.execute("SELECT 1 FROM users WHERE university_id = ?", (row["university_id"],)).fetchone():
                raise ValueError("يوجد حساب بهذا المعرّف بالفعل.")
            conn.execute("INSERT INTO users (university_id, full_name, password_hash, role) VALUES (?, ?, ?, 'student')", (row["university_id"], row["full_name"], row["password_hash"]))
        conn.execute("DELETE FROM account_requests WHERE request_id = ?", (request_id,))
