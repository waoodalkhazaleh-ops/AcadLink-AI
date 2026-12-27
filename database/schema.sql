-- الجداول الأربعة (مرجع الفريق، صفحة 17). الوثائق تبقى في الملفات ولا تتكرر هنا.
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('student', 'chair', 'admin')),
    active        INTEGER NOT NULL DEFAULT 1,     -- الحساب الموقوف لا يدخل، وبياناته تبقى
    created_at    TEXT                            -- فارغ للحسابات الأقدم من هذا العمود
);

CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sender     TEXT NOT NULL CHECK (sender IN ('student', 'assistant')),
    text       TEXT NOT NULL,
    action     TEXT,                              -- answer / escalate / reply / error (رسائل المساعد فقط)
    sources    TEXT NOT NULL DEFAULT '[]',        -- JSON
    steps      TEXT NOT NULL DEFAULT '[]',        -- JSON: خط سير السؤال
    request_id INTEGER REFERENCES requests(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS requests (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question   TEXT NOT NULL,
    reason     TEXT NOT NULL CHECK (reason IN ('personal', 'insufficient', 'unverified', 'student')),
    status     TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'answered')),
    linked_to  INTEGER REFERENCES requests(id),   -- السؤال المكرر مربوط بالطلب المفتوح الأول
    seen       INTEGER NOT NULL DEFAULT 0,        -- هل رأى الطالب الرد؟
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS replies (
    id         INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
    text       TEXT NOT NULL,
    is_public  INTEGER NOT NULL DEFAULT 0,        -- رد عام يُستخدم للأسئلة المشابهة، أو شخصي لصاحبه فقط
    expires_on TEXT,                              -- للرد العام
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (is_public = 0 OR expires_on IS NOT NULL)
);

-- ما يغيّره الأدمن من صفحة الإعدادات: اسم الموقع وكتابة صفحة البداية
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- كل مرة جُمعت فيها البيانات من موقع الجامعة بزر الأدمن
CREATE TABLE IF NOT EXISTS data_runs (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    status      TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'ok', 'failed')),
    passages    INTEGER,
    added       INTEGER NOT NULL DEFAULT 0,
    modified    INTEGER NOT NULL DEFAULT 0,
    removed     INTEGER NOT NULL DEFAULT 0,
    note        TEXT NOT NULL DEFAULT '',
    started_at  TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT
);

-- معلومات أضافتها رئيسة القسم من شاشة "بيانات القسم". بتدخل البحث مع الوثائق، ولها أولوية لأنها الأحدث.
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY,
    title      TEXT NOT NULL,
    text       TEXT NOT NULL,
    category   TEXT NOT NULL,
    source_url TEXT,
    active     INTEGER NOT NULL DEFAULT 1,
    expires_on TEXT,                              -- آخر يوم بتنستعمل فيه (9999-12-31 أو فاضي: ما بتنتهي)
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ملف اختياري مع المعلومة (PDF/Word/نص). النص المستخرج بيدخل البحث، والملف بينزل من رابط المصدر.
CREATE TABLE IF NOT EXISTS note_files (
    id         INTEGER PRIMARY KEY,
    note_id    INTEGER NOT NULL UNIQUE REFERENCES notes(id) ON DELETE CASCADE,
    filename   TEXT NOT NULL,
    mime       TEXT NOT NULL,
    size       INTEGER NOT NULL,
    data       BLOB NOT NULL,
    text       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- نسخة البيانات اللي جابها زر "حدّث الآن" (المقاطع وملخص الجمع). ملفات Render بتضيع مع كل تشغيل،
-- فالنسخة بتنحفظ هون، وبترجع تنكتب على الملفات عند التشغيل إذا كانت أحدث من ملفات الريبو.
CREATE TABLE IF NOT EXISTS kb_files (
    id         INTEGER PRIMARY KEY,
    run_id     INTEGER NOT NULL REFERENCES data_runs(id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    content    TEXT NOT NULL
);

-- صورة الحساب (اختيارية). صورة وحدة لكل حساب، بتنحفظ بقاعدة البيانات حتى ما تضيع على Render.
CREATE TABLE IF NOT EXISTS avatars (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    mime       TEXT NOT NULL,
    data       BLOB NOT NULL
);

CREATE INDEX IF NOT EXISTS messages_by_user ON messages (user_id, id);
CREATE INDEX IF NOT EXISTS requests_by_user ON requests (user_id, id);
CREATE INDEX IF NOT EXISTS requests_open    ON requests (status, linked_to);
CREATE INDEX IF NOT EXISTS replies_by_request ON replies (request_id);
