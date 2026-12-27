import re
import shutil
import threading
import time

import pytest

from agent.orchestrator import Orchestrator
from app.refresh import Refresher, overview
from app.server import create_app
from shared.settings import ROOT
from tests.conftest import TODAY
from tests.test_app import ask, enter, web  # noqa: F401


@pytest.fixture
def root(tmp_path):
    for name in ("corpus", "chunks"):
        shutil.copytree(ROOT / "data" / name, tmp_path / "data" / name)
    return tmp_path


def finish(r):
    for _ in range(200):
        if not r.running:
            return
        time.sleep(0.05)
    raise AssertionError("لم ينتهِ")


def test_a_good_run_is_recorded_and_reloads(store, root):
    steps, loaded = [], []
    r = Refresher(store, lambda: loaded.append(1), root, steps.append)
    assert r.start(store.chair) and (finish(r) or True)
    assert steps == [["scraper/run_scraper.py"], ["-m", "retrieval.chunker"]] and loaded == [1]
    n_chunks = sum(1 for line in (root / "data" / "chunks" / "chunks.jsonl").open(encoding="utf-8") if line.strip())
    assert store.runs()[0]["status"] == "ok" and store.runs()[0]["passages"] == n_chunks   # عدد المقاطع الفعلي، مش رقم ثابت
    r.start(store.chair, everything=True)
    finish(r)
    assert steps[2] == ["scraper/run_scraper.py", "--force"] and store.run_counts() == {"all": 2, "ok": 2, "failed": 0}


@pytest.mark.parametrize("break_it", ["raise", "shrink"])
def test_a_bad_run_puts_the_old_data_back(store, root, break_it):
    path, loaded = root / "data" / "chunks" / "chunks.jsonl", []
    before = path.read_text(encoding="utf-8")

    def step(args):
        path.write_text("{}\n", encoding="utf-8")
        if break_it == "raise":
            raise RuntimeError("انقطع الاتصال")

    r = Refresher(store, lambda: loaded.append(1), root, step)
    r.start(store.chair)
    finish(r)
    assert path.read_text(encoding="utf-8") == before and not loaded
    assert store.runs()[0]["status"] == "failed" and store.runs()[0]["note"]


def test_only_one_run_at_a_time_and_broken_runs_are_closed(store, root):
    gate = threading.Event()
    r = Refresher(store, lambda: None, root, lambda a: gate.wait(5))
    assert r.start(store.chair) and not r.start(store.chair)
    gate.set()
    finish(r)
    store.start_run(store.chair)
    Refresher(store, lambda: None, root)
    assert store.runs()[0]["status"] == "failed"


def test_overview_matches_the_loaded_passages(searcher):
    d = overview(searcher.chunks)
    assert sum(c["count"] for c in d["categories"]) == d["passages"] == len(searcher.chunks)
    assert d["units"] == d["usable"] + sum(n for _, n in d["left_out"]) and d["sources"]


def test_data_pages_and_button_are_for_the_admin(store, searcher, monkeypatch):
    steps = []
    monkeypatch.setattr("app.refresh.shutil.copytree", lambda *a, **k: None)
    app = create_app(store, Orchestrator(store, searcher, None, TODAY), run_step=steps.append)
    app.testing = True
    store.add_user("boss", "مسؤول", "secret-4", "admin")
    boss, _ = enter(app, "boss", "secret-4")
    student, _ = enter(app, "mariam", "secret-1")
    for path in ("/admin/data", "/admin/data/items", "/admin/data/status"):
        assert boss.get(path).status_code == 200 and student.get(path).status_code == 403
    assert student.post("/admin/data/refresh", data={"csrf": student.token}).status_code == 403
    assert boss.post("/admin/data/refresh", data={"csrf": boss.token}).status_code == 302
    for _ in range(200):
        if not boss.get("/admin/data/status").json["running"]:
            break
        time.sleep(0.05)
    assert len(steps) == 2 and "نجح" in boss.get("/admin/data").text
    assert 'class="entry is-answer"' in ask(student, "متى السحب والإضافة؟").json["html"]      # يجيب بعد إعادة التحميل
    fees = boss.get("/admin/data/items?category=fees_financial&q=موازي").text
    assert "موازي" in fees and boss.get("/admin/data/items?page=9999").status_code == 200


def test_settings_password_and_site_text(web, store):  # noqa: F811
    c, _ = enter(web, "mariam", "secret-1")
    assert c.get("/settings").status_code == 200
    post = lambda who, path, **d: who.post(path, data={"csrf": who.token, **d})  # noqa: E731
    assert post(c, "/settings/password", current="wrong", password="brand-new-1").status_code == 400
    assert post(c, "/settings/password", current="secret-1", password="short").status_code == 400
    assert post(c, "/settings/password", current="secret-1", password="brand-new-1").status_code == 302
    assert store.login("mariam", "brand-new-1")
    text = {"name": "<b>اسم</b>", "tagline": "جملة", "intro": "وصف"}
    assert post(c, "/settings/site", **text).status_code == 403
    store.add_user("boss", "مسؤول", "secret-4", "admin")
    boss, _ = enter(web, "boss", "secret-4")
    assert post(boss, "/settings/site", **{**text, "name": ""}).status_code == 400
    assert post(boss, "/settings/site", **text).status_code == 302
    page = web.test_client().get("/login").text
    assert "&lt;b&gt;اسم&lt;/b&gt;" in page and "<b>اسم</b>" not in page and "جملة" in page


def test_news_for_student_and_chair(web, store):  # noqa: F811
    student, _ = enter(web, "mariam", "secret-1")
    chair, _ = enter(web, "chair", "secret-3")
    assert student.get("/api/news").json["count"] == 0 and web.test_client().get("/api/news").status_code == 302
    rid = store.add_request(store.mariam, "بدي استثناء", "personal")
    assert chair.get("/api/news").json["text"] == "بدي استثناء" and student.get("/api/news").json["key"] == ""
    store.reply(rid, "راجعي القسم", public=False)
    news = student.get("/api/news").json
    assert news["count"] == 1 and news["key"] and news["text"] == "بدي استثناء"
    other, _ = enter(web, "hala", "secret-2")
    assert other.get("/api/news").json["count"] == 0
    student.get("/requests")
    assert student.get("/api/news").json["key"] == ""


def test_the_site_can_be_installed_on_a_phone(web):  # noqa: F811
    c = web.test_client()
    m = c.get("/manifest.webmanifest").json
    assert m["name"] == "AcadLink" and m["display"] == "standalone"
    assert all(c.get(i["src"]).status_code == 200 for i in m["icons"])
    assert "javascript" in c.get("/sw.js").content_type
    assert re.search(r'rel="manifest"', c.get("/login").text)
