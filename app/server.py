"""واجهة الويب: شاشات الطالب (الدخول، اسأل، طلباتي) وشاشات رئيسة القسم (الأسئلة المحوّلة، الردود المحفوظة، بيانات القسم)،
وشاشات الأدمن (نظرة عامة، البيانات، الحسابات، سجل الأسئلة)، والإعدادات."""
from __future__ import annotations

import datetime as dt
import io
import logging
import os
import re
import secrets
import time
from collections import defaultdict, deque
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.exceptions import HTTPException

from agent.orchestrator import Orchestrator
from app.file_text import TYPES, FileError, clean, extract, kind_of, needs_ocr
from app.formatting import (MAX_AVATAR, academic_years, answer_html, ar_day, ar_stamp, avatar_type, initials, short_name,
                            student_number)
from app.microsoft_auth import MicrosoftLogin, random_password
from app.refresh import CATEGORIES, ON_RENDER, Refresher, overview, restore_saved_data
from database.store import Store
from retrieval.arabic import normalize
from retrieval.search import Searcher
from shared.settings import ROOT

MAX_QUESTION, MAX_REPLY = 500, 2000
REASONS = {"personal": "يحتاج قراراً", "insufficient": "جوابه ليس في الوثائق",
           "unverified": "لم يتأكد الجواب من مصدره", "student": "طلب الطالب تحويله"}
ROLES = {"student": "طالب", "chair": "رئيسة القسم", "admin": "أدمن"}
ACTIONS = {"answer": "أُجيب", "escalate": "حُوّل", "offer": "اقتُرح التحويل", "reply": "رد مباشر", "error": "خطأ"}
HOME = {"student": "ask", "chair": "desk", "admin": "admin"}
MIN_PASSWORD = 8
PER_PAGE = 20
# كتابة صفحة البداية. يغيّرها الأدمن من الإعدادات، وهذه القيم عند أول تشغيل: (القيمة، أقصى طول)
SITE = {"name": ("AcadLink", 30), "tagline": ("مع طلبة علم البيانات والذكاء الاصطناعي", 80),
        "intro": ("اسأل بلهجتك عن خطتك ومواعيدك وتعليمات جامعتك، وخذ جواباً موثّقاً.", 220)}
MAX_NOTE = 4000
NEVER = "9999-12-31"          # رد عام بدون تاريخ انتهاء (أبعد تاريخ، فبيضل مستعمل)
STAFF_EVENT = ("هيئة التدريس", "الهيئة التدريسية", "مجلس", "مجالس", "إدخال نتائج", "تقديم نتائج")


def secret_key() -> str:
    """مفتاح توقيع الجلسات: من البيئة، أو ملف محلي يُنشأ مرة واحدة ولا يُرفع على GitHub."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = ROOT / "database" / ".secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


class Throttle:
    """حد بسيط في الذاكرة: كم محاولة مسموحة خلال مدة."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds, self.hits = limit, seconds, defaultdict(deque)

    def blocked(self, key) -> bool:
        now, q = time.monotonic(), self.hits[key]
        while q and now - q[0] > self.seconds:
            q.popleft()
        return len(q) >= self.limit

    def hit(self, key) -> None:
        self.hits[key].append(time.monotonic())


def create_app(store: Store | None = None, orchestrator: Orchestrator | None = None, run_step=None,
               microsoft: MicrosoftLogin | None = None, ocr=None, data_root: Path = ROOT) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY=secret_key(), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1", MAX_CONTENT_LENGTH=6 * 1024 * 1024,   # ملف المعلومة لحد 5 ميغا
                      PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=8), SEND_FILE_MAX_AGE_DEFAULT=31536000)
    store = store or Store()
    # آخر تحديث من زر "حدّث الآن" محفوظ بقاعدة البيانات: بيرجع قبل ما البحث يقرأ الملفات
    restored = restore_saved_data(store, data_root) if orchestrator is None or data_root != ROOT else False
    engine = orchestrator or Orchestrator.from_env(store)
    engine.refresh_notes()                     # معلومات رئيسة القسم المحفوظة تدخل البحث من أول تشغيل
    # OCR للصور والـ PDF الممسوح: Gemini إذا في مفتاح (نفس المفتاح)، وإلا الملف بينحفظ بدون نص
    ocr = ocr or (engine.model.transcribe if engine.model is not None and hasattr(engine.model, "transcribe") else None)
    logins, asks = Throttle(6, 300), Throttle(12, 60)
    microsoft = microsoft or MicrosoftLogin.from_env()

    def reload_data() -> None:
        """بعد تحديث البيانات: نبني الوكلاء على المقاطع الجديدة دون إيقاف الموقع."""
        fresh = Orchestrator(engine.store, Searcher(data_root / "data" / "chunks" / "chunks.jsonl", today=engine.fixed_today),
                             engine.model, engine.fixed_today)
        fresh.confirm_escalation = engine.confirm_escalation
        fresh.refresh_notes()                  # معلومات رئيسة القسم تبقى في البحث بعد التحديث
        engine.__dict__.update(fresh.__dict__)

    refresher = Refresher(store, reload_data, root=data_root, run_step=run_step)
    if restored and orchestrator is not None:
        reload_data()

    def site() -> dict:
        saved = store.settings()
        return {k: saved.get(k) or default for k, (default, _) in SITE.items()}

    version = str(int(max(p.stat().st_mtime for p in (Path(app.root_path) / "static").rglob("*") if p.is_file())))
    app.jinja_env.filters.update(answer=answer_html, day=ar_day, stamp=ar_stamp, title=academic_years,
                                  student_no=student_number, short_name=short_name, initials=initials)
    app.jinja_env.globals.update(askers=store.askers)

    # ------------------------------------------------------------ حماية مشتركة
    @app.before_request
    def protect():
        if request.endpoint == "static":
            return
        g.user = store.user(session["uid"]) if "uid" in session else None
        session.setdefault("csrf", secrets.token_urlsafe(24))
        if request.method == "POST":
            sent = request.headers.get("X-CSRF") or request.form.get("csrf", "")
            if not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
                abort(400, "انتهت صلاحية الصفحة. حدّث الصفحة وأعد المحاولة.")

    @app.after_request
    def headers(r):
        r.headers["Content-Security-Policy"] = ("default-src 'none'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                                                "font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; "
                                                "frame-ancestors 'none'; manifest-src 'self'")
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint not in ("static", "avatar") or r.status_code >= 400:
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.context_processor
    def shared():
        user = g.get("user")
        return {"user": user, "csrf": session.get("csrf", ""), "v": version, "reasons": REASONS, "roles": ROLES, "site": site(),
                "microsoft": microsoft, "has_avatar": bool(user) and store.has_avatar(user["id"]),
                "unseen": store.unseen_replies(user["id"]) if user and user["role"] == "student" else 0,
                "waiting": len(store.queue()) if user and user["role"] == "chair" else 0}

    def only(role: str):
        def wrap(view):
            @wraps(view)
            def inner(*a, **k):
                if not g.user:
                    return redirect(url_for("login"))
                if g.user["role"] != role:
                    abort(403)
                return view(*a, **k)
            return inner
        return wrap

    @app.errorhandler(HTTPException)
    def http_error(e):
        text = {403: "هذه الصفحة ليست متاحة لحسابك.", 404: "لا توجد صفحة بهذا العنوان."}.get(e.code) or (
            e.description if e.code == 400 else "حدث خطأ. أعد المحاولة بعد قليل.")
        if request.path.startswith("/api/"):
            return jsonify(error=text), e.code
        return render_template("error.html", code=e.code, text=text), e.code

    # ------------------------------------------------------------ الدخول
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("home"))
        error, username = None, ""
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            key = (request.remote_addr, username.lower())
            if logins.blocked(key):
                error = "محاولات كثيرة. انتظر خمس دقائق ثم أعد المحاولة."
            else:
                user = store.login(username, request.form.get("password", ""))
                if user:
                    session.clear()
                    session["uid"], session.permanent = user["id"], True
                    return redirect(url_for("home"))
                logins.hit(key)
                error = "اسم المستخدم أو كلمة المرور غير صحيحة."
        return render_template("login.html", error=error, username=username, upcoming=upcoming(1)), 401 if error else 200

    @app.get("/login/microsoft")
    def login_microsoft():
        """يحوّل الطالب لصفحة دخول مايكروسوفت. أول دخول بيعمل الحساب (sign up)، وبعدها دخول عادي."""
        if not microsoft.enabled:
            return render_template("login.html", error="الدخول بحساب مايكروسوفت لسا مش مفعّل على هاد الموقع. "
                                   "ادخل باسم المستخدم وكلمة المرور.", username="", upcoming=upcoming(1)), 503
        if g.user:
            return redirect(url_for("home"))
        url, pending = microsoft.start(microsoft.redirect_uri(request.url_root))
        session["microsoft"] = pending
        return redirect(url)

    @app.get("/login/microsoft/callback")
    def login_microsoft_callback():
        """مايكروسوفت بترجع الطالب هون. السيرفر بيتأكد من كل إشي قبل ما يفتح الجلسة."""
        if not microsoft.enabled:
            abort(404)
        pending = session.pop("microsoft", None)

        def fail(text, code=401):
            return render_template("login.html", error=text, username="", upcoming=upcoming(1)), code

        if request.args.get("error"):          # الطالب لغى، أو الجامعة ما وافقت على التطبيق
            reason = request.args.get("error_description", "")[:300]
            logging.getLogger(__name__).info("مايكروسوفت رجعت خطأ: %s %s", request.args.get("error"), reason)
            if "AADSTS65001" in reason or "consent" in reason.lower():
                return fail("حساب الجامعة بيحتاج موافقة مسؤول الأنظمة على التطبيق. ادخل بكلمة المرور هلأ.", 403)
            return fail("ما كمل الدخول بمايكروسوفت. جرّب مرة ثانية.")
        if not pending or not secrets.compare_digest(request.args.get("state", ""), pending.get("state", "")):
            return fail("انتهت صلاحية محاولة الدخول. جرّب مرة ثانية.", 400)
        key = (request.remote_addr, "microsoft")
        if logins.blocked(key):
            return fail("محاولات كثيرة. انتظر خمس دقائق ثم أعد المحاولة.", 429)
        try:
            claims = microsoft.finish(request.args.get("code", ""), pending)
            email, name, role = microsoft.account(claims)
        except PermissionError as e:
            logins.hit(key)
            return fail(str(e), 403)
        except Exception:
            logging.getLogger(__name__).warning("فشل الدخول بمايكروسوفت", exc_info=True)
            logins.hit(key)
            return fail("ما قدرنا نتأكد من دخولك بمايكروسوفت. جرّب مرة ثانية.")
        user = store.microsoft_user(email, name, role, random_password())
        if not store.user(user["id"]):          # أوقفه الأدمن
            return fail("هذا الحساب موقوف. راجع القسم.", 403)
        session.clear()
        session["uid"], session.permanent = user["id"], True
        return redirect(url_for("home"))

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    def home():
        if not g.user:
            return redirect(url_for("login"))
        return redirect(url_for(HOME[g.user["role"]]))

    # ------------------------------------------------------------ الطالب
    def upcoming(count: int) -> list[dict]:
        """أقرب المواعيد التي تهم الطالب، من التقويم الرسمي."""
        today = (engine.fixed_today or dt.date.today()).isoformat()
        events = [c for c in engine.searcher.chunks if c.starts_on and c.starts_on >= today
                  and not any(w in c.title for w in STAFF_EVENT)]
        events.sort(key=lambda c: c.starts_on)
        return [{"title": academic_years(c.title), "start": c.starts_on,
                 "end": c.ends_on if c.ends_on != c.starts_on else None, "url": c.source_url} for c in events[:count]]

    @app.get("/ask")
    @only("student")
    def ask():
        return render_template("ask.html", messages=store.messages(g.user["id"]), upcoming=upcoming(4),
                               limit=MAX_QUESTION)

    @app.post("/api/ask")
    @only("student")
    def api_ask():
        question = " ".join(((request.get_json(silent=True) or {}).get("question") or "").split())
        if not question:
            return jsonify(error="اكتب سؤالك أولاً."), 400
        if len(question) > MAX_QUESTION:
            return jsonify(error=f"السؤال أطول من {MAX_QUESTION} حرف. اختصره قليلاً."), 400
        if asks.blocked(g.user["id"]):
            return jsonify(error="أسئلة كثيرة في وقت قصير. انتظر دقيقة ثم أعد المحاولة."), 429
        asks.hit(g.user["id"])
        engine.ask(g.user["id"], question)
        return jsonify(html=render_template("_entry.html", q=question, m=store.messages(g.user["id"], 1)[0]))

    @app.post("/api/forward")
    @only("student")
    def api_forward():
        """الطالب يحوّل سؤاله بنفسه: من زر "حوّله لرئيسة القسم"، أو بعد ما وافق على اقتراح التحويل (وعدّل رسالته)."""
        body = request.get_json(silent=True) or {}
        wanted = body.get("message")
        messages = store.messages(g.user["id"], 200)
        i = next((i for i, m in enumerate(messages) if m["id"] == wanted and m["sender"] == "assistant"), 0)
        if not i:
            return jsonify(error="لم أجد هذا السؤال."), 404
        m = messages[i]
        reason = "student"
        if m["action"] == "offer":
            reason = next((s["reason"] for s in m["steps"] if s.get("reason")), "student")
        question = " ".join((body.get("text") or "").split()) or messages[i - 1]["text"]
        if len(question) > MAX_QUESTION:
            return jsonify(error=f"الرسالة أطول من {MAX_QUESTION} حرف. اختصرها قليلاً."), 400
        request_id, text = engine.escalation.run(g.user["id"], question, reason)
        store.mark_forwarded(m["id"], request_id)
        return jsonify(text=text, request_id=request_id, url=url_for("requests_page"))

    @app.post("/ask/clear")
    @only("student")
    def clear():
        store.clear_messages(g.user["id"])
        return redirect(url_for("ask"))

    @app.get("/requests")
    @only("student")
    def requests_page():
        rows = store.student_requests(g.user["id"])
        page = render_template("requests.html", rows=rows)
        store.mark_seen(g.user["id"])
        return page

    # ------------------------------------------------------------ رئيسة القسم
    def term_end() -> str:
        """تاريخ الانتهاء المقترح للرد العام: نهاية الفصل القادم حسب التقويم."""
        ends = sorted(c.ends_on for c in engine.searcher.chunks if c.ends_on and "الامتحانات النهائية للفصل" in c.title)
        today = dt.date.today().isoformat()
        return next((e for e in ends if e > today), (dt.date.today() + dt.timedelta(days=120)).isoformat())

    def read_reply() -> tuple[str, str]:
        text, expires = request.form.get("text", "").strip(), request.form.get("expires_on", "")
        if not text or len(text) > MAX_REPLY:
            abort(400, "اكتب الرد أولاً، وبحد أقصى 2000 حرف.")
        return text, expires

    def valid_expiry(value: str) -> str:
        if request.form.get("lasts") == "forever":
            return NEVER
        try:
            if dt.date.fromisoformat(value) >= dt.date.today():
                return value
        except ValueError:
            pass
        abort(400, "اختر تاريخ انتهاء صحيحاً، اليوم أو بعده.")

    @app.get("/desk")
    @only("chair")
    def desk():
        return render_template("desk.html", queue=store.queue(), term_end=term_end(), today=dt.date.today().isoformat())

    @app.post("/desk/<int:request_id>")
    @only("chair")
    def reply(request_id: int):
        text, expires = read_reply()
        public = request.form.get("scope") == "public"
        try:
            sent = store.reply(request_id, text, public=public, expires_on=valid_expiry(expires) if public else None)
        except LookupError as e:
            flash(f"{e}.")
            return redirect(url_for("desk"))
        flash(f"وصل الرد إلى {'الطالب' if sent == 1 else f'{sent} طلبة'}"
              + ("، وحُفظ للأسئلة المشابهة." if public else "."))
        return redirect(url_for("desk"))

    @app.get("/desk/replies")
    @only("chair")
    def replies():
        return render_template("replies.html", rows=store.saved_replies(), today=dt.date.today().isoformat(), never=NEVER)

    @app.post("/desk/replies/<int:reply_id>")
    @only("chair")
    def edit_reply(reply_id: int):
        if request.form.get("do") == "retire":
            flash("توقّف استخدام الرد." if store.retire_reply(reply_id) else "الرد غير موجود.")
        else:
            text, expires = read_reply()
            flash("حُفظ التعديل." if store.update_reply(reply_id, text, valid_expiry(expires)) else "الرد غير موجود.")
        return redirect(url_for("replies"))

    # ------------------------------------------------------------ بيانات القسم (رئيسة القسم)
    @app.get("/desk/data")
    @only("chair")
    def data():
        q, cat = request.args.get("q", "").strip()[:200], request.args.get("category", "")
        base = engine.searcher.base
        # التصنيفات من البيانات نفسها: إذا السكرابر جاب تصنيف جديد بيظهر لحاله
        names = {**CATEGORIES, **{c.category: c.category for c in base if c.category not in CATEGORIES}}
        counts = {k: sum(1 for c in base if c.category == k) for k in names}
        if q:
            found, label = engine.searcher.search(q, k=20), f"نتائج البحث عن «{q}»"
        elif cat in names:
            found, label = [c for c in engine.searcher.chunks if c.category == cat][:60], names[cat]
        else:
            found, label = [], ""
        return render_template("data.html", notes=store.notes(), categories=CATEGORIES, browse=names, counts=counts,
                               total=len(base), found=found, label=label, q=q, category=cat, term_end=term_end(),
                               today=dt.date.today().isoformat(), never=NEVER)

    def read_note() -> tuple[str, str, str, str | None, str]:
        title = " ".join(request.form.get("title", "").split())[:150]
        text = request.form.get("text", "").strip()
        category = request.form.get("category", "")
        url = request.form.get("source_url", "").strip() or None
        if not title or len(text) > MAX_NOTE:
            abort(400, "اكتبي عنوان المعلومة، والنص بحد أقصى 4000 حرف.")
        if category not in CATEGORIES:
            abort(400, "اختاري تصنيف المعلومة.")
        if url and not re.match(r"^https?://[^\s]+$", url):
            abort(400, "رابط المصدر لازم يبلّش بـ https://")
        if not request.form.get("lasts") and not request.form.get("expires_on"):
            return title, text, category, url, NEVER          # بدون اختيار: ما بتنتهي
        return title, text, category, url, valid_expiry(request.form.get("expires_on", ""))

    def read_file():
        """(اسم الملف، نوعه، محتواه، النص) أو None إذا ما في ملف. الملف اختياري.
        النص: من الملف مباشرة، أو بالـ OCR إذا صورة أو PDF ممسوح."""
        f = request.files.get("file")
        if not f or not f.filename:
            return None
        name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", f.filename.strip())[-120:]
        data = f.read()
        try:
            text = extract(name, data)
        except FileError as e:
            abort(400, str(e))
        g.ocr = None
        if needs_ocr(name, text):
            if ocr is None:
                g.ocr = "off"
            else:
                try:
                    read = clean(ocr(TYPES[kind_of(name)], data))
                    if read:
                        text, g.ocr = read, "done"
                    else:
                        g.ocr = "empty"
                except Exception:
                    logging.getLogger(__name__).warning("فشل OCR للملف", exc_info=True)
                    g.ocr = "failed"
        return name, TYPES[kind_of(name)], data, text

    def file_flash(file) -> str:
        if not file:
            return ""
        state = g.get("ocr")
        if state == "done":
            return " قرأنا النص من الملف (OCR) ودخل بالبحث."
        if file[3]:
            return ""
        return {"off": " الملف انحفظ، بس قراءة النص من الصور بدها مفتاح Gemini، فما دخل بالبحث.",
                "failed": " الملف انحفظ، بس قراءة النص منه فشلت هلأ. جربي ترفعيه كمان مرة بعد شوي.",
                }.get(state, " الملف انحفظ، بس ما فيه نص نقدر نقرأه، فما دخل بالبحث.")

    @app.post("/desk/data")
    @only("chair")
    def add_note():
        title, text, category, url, expires = read_note()
        file = read_file()
        if not text and not file:
            abort(400, "اكتبي المعلومة، أو ارفعي ملف فيها.")
        note_id = store.add_note(title, text, category, url, expires)
        if file:
            store.set_note_file(note_id, *file)
        engine.refresh_notes()
        flash("انحفظت المعلومة، والمساعد صار يجاوب منها." + file_flash(file))
        return redirect(url_for("data"))

    @app.post("/desk/data/<int:note_id>")
    @only("chair")
    def edit_note(note_id: int):
        file = None
        if request.form.get("do") == "retire":
            done = store.retire_note(note_id)
            msg = "توقّف استعمال المعلومة." if done else "المعلومة غير موجودة."
        else:
            title, text, category, url, expires = read_note()
            file = read_file()
            current = next((n for n in store.notes() if n["id"] == note_id), None)
            keeps_file = bool(current and current.get("file_id")) and not request.form.get("remove_file")
            if not text and not file and not keeps_file:
                abort(400, "اكتبي المعلومة، أو خلي ملف فيها.")
            done = store.update_note(note_id, title, text, category, url, expires)
            if done and file:
                store.set_note_file(note_id, *file)
            elif done and request.form.get("remove_file"):
                store.remove_note_file(note_id)
            msg = ("انحفظ التعديل." + file_flash(file)) if done else "المعلومة غير موجودة."
        engine.refresh_notes()
        flash(msg)
        return redirect(url_for("data"))

    @app.get("/files/<int:file_id>")
    def note_file(file_id: int):
        """ملف أرفقته رئيسة القسم: بيفتح من رابط المصدر بالجواب. لازم تسجيل دخول."""
        if not g.user:
            return redirect(url_for("login"))
        f = store.note_file(file_id)
        if not f or (not f["active"] and g.user["role"] != "chair"):
            abort(404)
        return send_file(io.BytesIO(f["data"]), mimetype=f["mime"], as_attachment=True, download_name=f["filename"])

    # ------------------------------------------------------------ الإعدادات والإشعارات
    def signed_in(view):
        @wraps(view)
        def inner(*a, **k):
            return view(*a, **k) if g.user else redirect(url_for("login"))
        return inner

    @app.get("/settings")
    @signed_in
    def settings():
        return render_template("settings.html", least=MIN_PASSWORD, limits={k: n for k, (_, n) in SITE.items()})

    @app.post("/settings/avatar")
    def change_avatar():
        """صورة الحساب: رفع (PNG/JPEG/WebP لحد 1 ميغا) أو إزالة."""
        if not g.user:
            return redirect(url_for("login"))
        if request.form.get("do") == "remove":
            store.remove_avatar(g.user["id"])
            flash("انشالت الصورة.")
            return redirect(url_for("settings"))
        f = request.files.get("photo")
        data = f.read(MAX_AVATAR + 1) if f and f.filename else b""
        if not data:
            abort(400, "اختاري صورة.")
        if len(data) > MAX_AVATAR:
            abort(400, "الصورة أكبر من 1 ميغا.")
        mime = avatar_type(data)
        if not mime:
            abort(400, "الصورة لازم تكون PNG أو JPG أو WebP.")
        store.set_avatar(g.user["id"], mime, data)
        flash("انحفظت الصورة.")
        return redirect(url_for("settings"))

    @app.get("/avatar/<int:user_id>")
    def avatar(user_id: int):
        """صورة الحساب: صاحبها، ورئيسة القسم والأدمن بس."""
        if not g.user:
            abort(404)
        if user_id != g.user["id"] and g.user["role"] not in ("chair", "admin"):
            abort(404)
        pic = store.avatar(user_id)
        if not pic:
            abort(404)
        r = send_file(io.BytesIO(pic["data"]), mimetype=pic["mime"])
        r.headers["Cache-Control"] = "private, max-age=300"
        return r

    @app.post("/settings/password")
    @signed_in
    def change_password():
        key = (request.remote_addr, g.user["username"].lower())
        if logins.blocked(key):
            abort(400, "محاولات كثيرة. انتظر خمس دقائق ثم أعد المحاولة.")
        if not store.login(g.user["username"], request.form.get("current", "")):
            logins.hit(key)
            abort(400, "كلمة المرور الحالية غير صحيحة.")
        store.set_password(g.user["id"], read_password())
        flash("تغيّرت كلمة المرور.")
        return redirect(url_for("settings"))

    @app.post("/settings/site")
    @only("admin")
    def change_site():
        values = {k: " ".join(request.form.get(k, "").split()) for k in SITE}
        for k, value in values.items():
            if not value or len(value) > SITE[k][1]:
                abort(400, "أكمل الاسم والجملة والوصف، ولا تتجاوز الطول المسموح.")
        store.save_settings(values)
        flash("تغيّرت كتابة الموقع.")
        return redirect(url_for("settings"))

    @app.get("/api/news")
    @signed_in
    def news():
        """يسأل عنه المتصفح كل فترة: هل وصل رد للطالب، أو سؤال لرئيسة القسم؟"""
        if g.user["role"] == "student":
            last, count = store.latest_reply(g.user["id"]), store.unseen_replies(g.user["id"])
            return jsonify(count=count, key=f"r{last['reply_id']}" if last else "", title="ردّت رئيسة القسم على سؤالك",
                           text=last["question"] if last else "", url=url_for("requests_page"))
        if g.user["role"] == "chair":
            last = store.latest_request()
            return jsonify(count=len(store.queue()), key=f"q{last['id']}" if last else "", title="وصلك سؤال جديد",
                           text=last["question"] if last else "", url=url_for("desk"))
        return jsonify(count=0, key="", title="", text="", url="")

    @app.get("/manifest.webmanifest")
    def manifest():
        name, icon = site()["name"], lambda f: url_for("static", filename=f"img/{f}.png", v=version)
        r = jsonify(name=name, short_name=name, description=site()["tagline"], lang="ar", dir="rtl", id="/", start_url="/",
                    scope="/", display="standalone", background_color="#F4F7FB", theme_color="#14203A",
                    icons=[{"src": icon("app-192"), "sizes": "192x192", "type": "image/png"},
                           {"src": icon("app-512"), "sizes": "512x512", "type": "image/png"},
                           {"src": icon("app-512"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"}])
        r.mimetype = "application/manifest+json"
        return r

    @app.get("/sw.js")
    def service_worker():
        return app.send_static_file("sw.js")

    # ------------------------------------------------------------ الأدمن
    @app.get("/admin")
    @only("admin")
    def admin():
        return render_template("admin.html", stats=store.stats(), errors=store.activity("error", 5), actions=ACTIONS)

    @app.get("/admin/users")
    @only("admin")
    def admin_users():
        search = request.args.get("q", "").strip()[:60]
        return render_template("admin_users.html", rows=store.accounts(search), search=search, least=MIN_PASSWORD)

    def read_password() -> str:
        password = request.form.get("password", "")
        if not MIN_PASSWORD <= len(password) <= 128:
            abort(400, f"كلمة المرور {MIN_PASSWORD} خانات على الأقل.")
        return password

    @app.post("/admin/users")
    @only("admin")
    def add_account():
        username, name = (" ".join(request.form.get(k, "").split()) for k in ("username", "name"))
        role = request.form.get("role", "")
        if not username or not name or " " in username or len(username) > 40 or len(name) > 80 or role not in ROLES:
            abort(400, "أكمل الاسم واسم المستخدم والدور. اسم المستخدم بلا فراغات.")
        try:
            store.add_user(username, name, read_password(), role)
            flash(f"أُضيف حساب {name}.")
        except store.IntegrityError:
            flash(f"اسم المستخدم {username} موجود من قبل.")
        return redirect(url_for("admin_users"))

    @app.post("/admin/users/<int:user_id>")
    @only("admin")
    def edit_account(user_id: int):
        do = request.form.get("do")
        if do == "password":
            done, text = store.set_password(user_id, read_password()), "تغيّرت كلمة المرور."
        elif do == "stop" and user_id == g.user["id"]:
            abort(400, "لا يمكنك إيقاف حسابك وأنت داخل منه.")
        elif do in ("stop", "start"):
            done, text = store.set_active(user_id, do == "start"), "عاد الحساب للعمل." if do == "start" else "توقّف الحساب."
        else:
            abort(400, "طلب غير معروف.")
        flash(text if done else "الحساب غير موجود.")
        return redirect(url_for("admin_users"))

    @app.get("/admin/data")
    @only("admin")
    def admin_data():
        return render_template("admin_data.html", d=overview(engine.searcher.chunks, data_root / "data"), runs=store.runs(),
                               counts=store.run_counts(), running=refresher.running, stage=refresher.stage,
                               missing=refresher.missing(), on_render=ON_RENDER)

    @app.post("/admin/data/refresh")
    @only("admin")
    def refresh_data():
        if refresher.missing() and run_step is None:
            abort(400, "مكتبات الجمع غير مثبّتة على هذا الجهاز.")
        started = refresher.start(g.user["id"], everything=request.form.get("everything") == "1")
        flash("بدأ التحديث. يمكنك متابعة عملك، والموقع يبقى شغّالاً." if started else "يوجد تحديث يعمل الآن.")
        return redirect(url_for("admin_data"))

    @app.get("/admin/data/status")
    @only("admin")
    def refresh_status():
        return jsonify(running=refresher.running, stage=refresher.stage)

    @app.get("/admin/data/items")
    @only("admin")
    def admin_items():
        category = request.args.get("category")
        category = category if category in CATEGORIES else ""
        search = request.args.get("q", "").strip()[:60]
        rows = [c for c in engine.searcher.chunks if (not category or c.category == category)
                and (not search or normalize(search) in normalize(f"{c.title} {c.text}"))]
        pages = max(1, -(-len(rows) // PER_PAGE))
        page = min(max(request.args.get("page", 1, type=int), 1), pages)
        return render_template("admin_items.html", rows=rows[(page - 1) * PER_PAGE:page * PER_PAGE], total=len(rows), page=page,
                               pages=pages, category=category, search=search, categories=CATEGORIES)

    @app.get("/admin/log")
    @only("admin")
    def admin_log():
        show = request.args.get("show")
        show = show if show in ACTIONS else None
        return render_template("admin_log.html", rows=store.activity(show), show=show, actions=ACTIONS)

    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    return app
