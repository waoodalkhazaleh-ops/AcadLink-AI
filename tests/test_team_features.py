"""ميزات رئيسة القسم مع ميزات الأدمن: ما يشتغل كل جزء لحاله لازم يضل شغّال مع الثاني."""
import time

from agent.orchestrator import Orchestrator
from app.server import create_app
from database import seed
from database.store import Store
from tests.conftest import TODAY
from tests.test_app import enter


def test_chair_information_stays_in_search_after_admin_refresh(store, searcher):
    store.add_user("admin", "مسؤول النظام", "secret-4", "admin")
    store.add_note("مواقف القسم", "موقف زحليقة مخصص للطلبة", "general", None, "9999-12-31")
    engine = Orchestrator(store, searcher, None, TODAY)
    app = create_app(store, engine, run_step=lambda args: None)
    app.testing = True
    old = engine.searcher
    c, _ = enter(app, "admin", "secret-4")
    c.post("/admin/data/refresh", data={"csrf": c.token})
    for _ in range(300):
        if not c.get("/admin/data/status").json["running"]:
            break
        time.sleep(0.1)
    assert store.runs()[0]["status"] == "ok" and engine.searcher is not old
    assert any("زحليقة" in x.text for x in engine.searcher.chunks)
    assert engine.answering.index is engine.searcher.index


def test_each_role_sees_only_its_data_page(store, searcher):
    store.add_user("admin", "مسؤول النظام", "secret-4", "admin")
    app = create_app(store, Orchestrator(store, searcher, None, TODAY))
    chair, _ = enter(app, "chair", "secret-3")
    admin, _ = enter(app, "admin", "secret-4")
    assert chair.get("/desk/data").status_code == 200 and chair.get("/admin/data").status_code == 403
    assert admin.get("/admin/data").status_code == 200 and admin.get("/desk/data").status_code == 403


def test_microsoft_login_keeps_admin_role(store):
    store.add_user("boss@aabu.edu.jo", "مسؤول", "secret-4", "admin")
    assert store.microsoft_user("Boss@aabu.edu.jo", "Boss", "student", "x")["role"] == "admin"
    new = store.microsoft_user("s@st.aabu.edu.jo", "S", "student", "x")
    row = next(r for r in store.accounts("s@st") if r["id"] == new["id"])
    assert row["active"] == 1 and row["created_at"]


def test_seed_never_resets_the_admin_password(tmp_path, monkeypatch, capsys):
    path = tmp_path / "seed.db"
    monkeypatch.setattr(seed, "Store", lambda: Store(path))
    monkeypatch.setattr("sys.argv", ["seed"])
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **k: None, raising=False)
    for key, value in (("DEMO_PASSWORD", "demo-pass-1"), ("CHAIR_PASSWORD", ""), ("CHAIR_USERNAME", ""), ("ADMIN_PASSWORD", "")):
        monkeypatch.setenv(key, value)
    seed.main()
    store = Store(path)
    admin = store.login("admin", "demo-pass-1")
    assert admin["role"] == "admin" and store.login("suhaila", "demo-pass-1")["role"] == "chair"
    store.set_password(admin["id"], "changed-by-admin")
    seed.main()
    assert store.login("admin", "changed-by-admin") and not store.login("admin", "demo-pass-1")
