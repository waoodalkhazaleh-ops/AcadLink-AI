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


# ---------------------------------------------------------------- Render: التحديث بينحفظ بقاعدة البيانات ويرجع بعد إعادة التشغيل
NEW = {"chunk_id": "calendar-render-1", "title": "بداية التسجيل للفصل الصيفي 2027",
       "text": "التقويم الجامعي: بداية التسجيل للفصل الصيفي 2027\nالموعد: الأحد 20/06/2027", "category": "academic_calendar",
       "term": "2026-2027-S3", "source_url": "https://aabu.edu.jo/ar/pages/academiccalendar.aspx", "collected_at": "2027-06-01",
       "reviewed": True, "starts_on": "2027-06-20", "ends_on": "2027-06-20"}


def scrape_into(root, built="2027-06-01T09:00:00"):
    """سكرابر وهمي: بيضيف مقطع جديد وبيحدّث تاريخ البناء، زي ما الجمع الحقيقي بيعمل."""
    import json

    def step(args):
        if args[0].startswith("scraper"):
            return
        chunks = root / "data" / "chunks" / "chunks.jsonl"
        lines = [l for l in chunks.read_text(encoding="utf-8").splitlines() if "calendar-render-1" not in l]
        chunks.write_text("\n".join(lines + [json.dumps(NEW, ensure_ascii=False)]) + "\n", encoding="utf-8")
        manifest = root / "data" / "corpus" / "manifest.json"
        m = json.loads(manifest.read_text(encoding="utf-8-sig"))
        m["generated_at"] = built
        manifest.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return step


def test_a_good_run_is_saved_in_the_database_and_comes_back_after_a_restart(store, root, tmp_path_factory):
    import shutil as sh
    from agent.orchestrator import Orchestrator
    from retrieval.search import Searcher
    r = Refresher(store, lambda: None, root, scrape_into(root))
    r.start(store.chair)
    finish(r)
    saved = store.latest_kb()
    assert saved and "calendar-render-1" in saved["files"]["data/chunks/chunks.jsonl"]
    store.add_note("مكتب القسم", "مكتب قسم علم البيانات بالطابق الثاني غرفة 214.", "department_info")

    fresh = tmp_path_factory.mktemp("render-restart")           # Render بعد إعادة التشغيل: ملفات الريبو القديمة بس
    for name in ("corpus", "chunks"):
        sh.copytree(ROOT / "data" / name, fresh / "data" / name)
    orch = Orchestrator(store, Searcher(fresh / "data" / "chunks" / "chunks.jsonl", today=TODAY), None, TODAY)
    app = create_app(store, orch, data_root=fresh)
    app.testing = True
    assert "calendar-render-1" in (fresh / "data" / "chunks" / "chunks.jsonl").read_text(encoding="utf-8")
    student, _ = enter(app, "mariam", "secret-1")
    assert "20/06/2027" in ask(student, "متى بداية التسجيل للفصل الصيفي 2027؟").json["html"]
    assert "214" in ask(student, "وين مكتب قسم علم البيانات؟").json["html"]      # معلومات رئيسة القسم ما راحت


def test_newer_data_pushed_by_the_team_wins_over_an_older_saved_run(store, root, tmp_path_factory):
    import json
    import shutil as sh
    from app.refresh import restore_saved_data
    r = Refresher(store, lambda: None, root, scrape_into(root, built="2027-01-01T09:00:00"))
    r.start(store.chair)
    finish(r)
    fresh = tmp_path_factory.mktemp("team-push")
    for name in ("corpus", "chunks"):
        sh.copytree(ROOT / "data" / name, fresh / "data" / name)
    manifest = fresh / "data" / "corpus" / "manifest.json"
    m = json.loads(manifest.read_text(encoding="utf-8-sig"))
    m["generated_at"] = "2027-03-01T09:00:00"                    # الفريق جمع بعدها ورفع على GitHub
    manifest.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    assert restore_saved_data(store, fresh) is False
    assert "calendar-render-1" not in (fresh / "data" / "chunks" / "chunks.jsonl").read_text(encoding="utf-8")


def test_failed_run_saves_nothing_and_only_two_copies_are_kept(store, root):
    def broken(args):
        raise RuntimeError("موقع الجامعة واقع")
    r = Refresher(store, lambda: None, root, broken)
    r.start(store.chair)
    finish(r)
    assert store.latest_kb() is None
    for k in range(3):
        r = Refresher(store, lambda: None, root, scrape_into(root, built=f"2027-0{k + 1}-01T09:00:00"))
        r.start(store.chair)
        finish(r)
    with store._db() as db:
        assert db.execute("SELECT COUNT(DISTINCT run_id) FROM kb_files").fetchone()[0] == 2
    assert '"2027-03-01T09:00:00"' in store.latest_kb()["files"]["data/corpus/manifest.json"]


def test_render_shows_the_server_instructions_not_the_windows_command(store, searcher, monkeypatch):
    from app import refresh
    monkeypatch.setattr(refresh.Refresher, "missing", staticmethod(lambda: ["lxml"]))
    store.add_user("boss", "مسؤول", "secret-9", "admin")
    for render, expect, absent in [(True, "requirements-server.txt", ".venv"), (False, ".venv", "requirements-server.txt")]:
        monkeypatch.setattr("app.server.ON_RENDER", render)
        app = create_app(store, Orchestrator(store, searcher, None, TODAY))
        app.testing = True
        admin, _ = enter(app, "boss", "secret-9")
        page = admin.get("/admin/data").text
        assert expect in page and absent not in page


def test_the_next_run_after_a_restart_continues_from_the_saved_scrape(store, root, tmp_path_factory):
    """الخلل: بعد إعادة التشغيل كانت ملفات الجمع ترجع لنسخة الريبو، فالتحديث التالي يبني من القديم ويمحو الجديد."""
    import json
    from app.refresh import restore_saved_data
    term = "data/scraped/2026-2027_S2"

    def write(base, rel, content):
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content, ensure_ascii=False) if not isinstance(content, str) else content, encoding="utf-8")

    def repo(base):
        write(base, f"{term}/fees.json", [{"fee": "قديم"}])
        write(base, f"{term}/run_state.json", {"fees": {"last_success": "2026-12-19T09:00:00", "records": 1}})

    def scrape(args):
        scrape_into(root)(args)
        if args[0].startswith("scraper"):
            write(root, f"{term}/fees.json", [{"fee": "جديد"}])
            write(root, f"{term}/run_state.json", {"fees": {"last_success": "2027-06-01T09:00:00", "records": 1}})
            write(root, "data/text_cache/abc.txt", "نص تعليمات جديدة")
            write(root, "data/text_cache/index.json", {"abc": {"method": "direct_pdf"}})

    repo(root)
    r = Refresher(store, lambda: None, root, scrape)
    r.start(store.chair)
    finish(r)
    assert store.runs()[0]["status"] == "ok"

    fresh = tmp_path_factory.mktemp("restart-then-update")
    for name in ("corpus", "chunks"):
        shutil.copytree(ROOT / "data" / name, fresh / "data" / name)
    repo(fresh)
    assert restore_saved_data(store, fresh) is True
    seen = {}

    def nothing_is_due(args):              # السكرابر يتخطى المصدر، والبناء يقرأ الملفات الموجودة
        if args[0].startswith("scraper"):
            seen["fees"] = json.loads((fresh / term / "fees.json").read_text(encoding="utf-8"))
            seen["state"] = json.loads((fresh / term / "run_state.json").read_text(encoding="utf-8"))

    r = Refresher(store, lambda: None, fresh, nothing_is_due)
    r.start(store.chair)
    finish(r)
    assert store.runs()[0]["status"] == "ok"
    assert seen["fees"] == [{"fee": "جديد"}] and seen["state"]["fees"]["last_success"].startswith("2027-06")
    assert (fresh / "data/text_cache/abc.txt").read_text(encoding="utf-8") == "نص تعليمات جديدة"
    assert "calendar-render-1" in store.latest_kb()["files"]["data/chunks/chunks.jsonl"]
    assert restore_saved_data(store, fresh) is False          # نفس النسخة: ما في إشي يرجع
