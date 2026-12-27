import sqlite3

import pytest

from database.store import SCHEMA, Store
from tests.test_app import ask, enter, web  # noqa: F401

OLD = SCHEMA.read_text(encoding="utf-8").replace("('student', 'chair', 'admin')),", "('student', 'chair'))").split("\n")
OLD = "\n".join(x for x in OLD if not x.strip().startswith(("active ", "created_at    TEXT  ")))


@pytest.fixture
def boss(web, store):  # noqa: F811
    store.boss = store.add_user("boss", "مسؤول النظام", "secret-4", "admin")
    return enter(web, "boss", "secret-4")[0]


def act(c, path, **data):
    return c.post(path, data={"csrf": c.token, **data}, follow_redirects=True)


def test_only_the_admin_opens_admin_pages(web, boss):  # noqa: F811
    for path in ("/admin", "/admin/users", "/admin/log"):
        assert web.test_client().get(path).status_code == 302
        for who in (("mariam", "secret-1"), ("chair", "secret-3")):
            assert enter(web, *who)[0].get(path).status_code == 403
        assert boss.get(path).status_code == 200
    assert boss.get("/").headers["Location"] == "/admin"
    student, _ = enter(web, "mariam", "secret-1")
    assert act(student, "/admin/users", username="x", name="x", password="12345678", role="admin").status_code == 403


def test_add_account_then_login_and_duplicates(web, boss):  # noqa: F811
    assert "أُضيف حساب" in act(boss, "/admin/users", username="2100900001", name="سارة", password="long-pass", role="student").text
    assert enter(web, "2100900001", "long-pass")[1].status_code == 302
    assert "موجود من قبل" in act(boss, "/admin/users", username="2100900001", name="سارة", password="long-pass", role="student").text
    assert act(boss, "/admin/users", username="2", name="س", password="short", role="student").status_code == 400
    assert act(boss, "/admin/users", username="2", name="س", password="long-pass", role="king").status_code == 400
    page = boss.get("/admin/users?q=2100900001").text
    assert "سارة" in page and "هالة التجريبية" not in page


def test_stopped_account_is_out_at_once_and_can_return(web, boss, store):  # noqa: F811
    student, _ = enter(web, "mariam", "secret-1")
    act(boss, f"/admin/users/{store.mariam}", do="stop")
    assert student.get("/ask").status_code == 302 and store.login("mariam", "secret-1") is None
    act(boss, f"/admin/users/{store.mariam}", do="start")
    assert store.login("mariam", "secret-1")
    assert act(boss, f"/admin/users/{store.boss}", do="stop").status_code == 400


def test_password_reset(boss, store):
    act(boss, f"/admin/users/{store.hala}", do="password", password="brand-new-1")
    assert store.login("hala", "secret-2") is None and store.login("hala", "brand-new-1")


def test_log_shows_what_happened(web, boss):  # noqa: F811
    student, _ = enter(web, "mariam", "secret-1")
    ask(student, "متى السحب والإضافة؟")
    ask(student, "بدي استثناء لتسجيل مادة مغلقة")
    assert "متى السحب والإضافة؟" in boss.get("/admin/log").text
    only = boss.get("/admin/log?show=escalate").text
    assert "بدي استثناء" in only and "متى السحب" not in only


def test_old_database_is_upgraded_without_losing_anything(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(OLD)
    assert "admin" not in db.execute("SELECT sql FROM sqlite_master WHERE name = 'users'").fetchone()[0]
    db.execute("INSERT INTO users (id, username, name, password_hash, role) VALUES (7, 'old', 'قديم', 'x', 'student')")
    db.execute("INSERT INTO messages (user_id, sender, text) VALUES (7, 'student', 'سؤال قديم')")
    db.execute("INSERT INTO requests (user_id, question, reason) VALUES (7, 'طلب قديم', 'personal')")
    db.commit()
    db.close()
    for _ in range(2):
        store = Store(path)
    assert store.user(7)["name"] == "قديم" and store.messages(7)[0]["text"] == "سؤال قديم"
    assert store.student_requests(7)[0]["question"] == "طلب قديم"
    store.add_user("new-admin", "أدمن", "12345678", "admin")
    with store._db() as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO messages (user_id, sender, text) VALUES (999, 'student', 'x')")
