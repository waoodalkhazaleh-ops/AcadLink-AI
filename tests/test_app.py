import re

import pytest

from agent.orchestrator import Orchestrator
from app.server import create_app
from tests.conftest import TODAY


@pytest.fixture
def web(store, searcher):
    app = create_app(store, Orchestrator(store, searcher, None, TODAY))
    app.testing = True
    return app


def enter(app, username, password):
    c = app.test_client()
    c.token = re.search(r'name="csrf" value="([^"]+)"', c.get("/login").text)[1]
    r = c.post("/login", data={"csrf": c.token, "username": username, "password": password})
    page = c.get("/", follow_redirects=True).text
    c.token = re.search(r'name="csrf" value="([^"]+)"', page)[1]
    return c, r


def ask(c, q):
    return c.post("/api/ask", json={"question": q}, headers={"X-CSRF": c.token})


def test_every_sample_question_on_the_first_screen_has_an_answer(web):
    c, _ = enter(web, "mariam", "secret-1")
    samples = re.findall(r'data-ask="([^"]+)"', c.get("/ask").text)
    assert len(samples) == 6
    for q in samples:
        assert 'class="entry is-answer"' in ask(c, q).json["html"], q


def test_pages_need_login_and_the_right_role(web):
    assert web.test_client().get("/ask").status_code == 302
    student, _ = enter(web, "mariam", "secret-1")
    assert student.get("/desk").status_code == 403 and student.get("/desk/replies").status_code == 403
    chair, _ = enter(web, "chair", "secret-3")
    assert chair.get("/ask").status_code == 403 and chair.get("/desk").status_code == 200


def test_wrong_password_then_lock(web):
    for _ in range(6):
        assert enter_fail(web).status_code == 401
    assert "محاولات كثيرة" in enter_fail(web).text


def enter_fail(app):
    c = app.test_client()
    token = re.search(r'name="csrf" value="([^"]+)"', c.get("/login").text)[1]
    return c.post("/login", data={"csrf": token, "username": "mariam", "password": "no"})


def test_post_without_csrf_is_refused(web):
    c, _ = enter(web, "mariam", "secret-1")
    assert c.post("/api/ask", json={"question": "متى السحب والإضافة؟"}).status_code == 400


def test_full_circle_question_reply_and_reuse(web):
    student, _ = enter(web, "mariam", "secret-1")
    assert "is-escalate" in ask(student, "في ورشة بايثون للقسم هالشهر؟").json["html"]
    chair, _ = enter(web, "chair", "secret-3")
    assert "ورشة بايثون" in chair.get("/desk").text
    r = chair.post("/desk/1", data={"csrf": chair.token, "text": "نعم، يوم الثلاثاء.", "scope": "public",
                                    "expires_on": "2099-01-01"}, follow_redirects=True)
    assert "وحُفظ للأسئلة المشابهة" in r.text
    assert "نعم، يوم الثلاثاء." in student.get("/requests").text
    other, _ = enter(web, "hala", "secret-2")
    assert "نعم، يوم الثلاثاء." in ask(other, "هل في ورشة بايثون بالقسم؟").json["html"]
    assert "نعم" not in other.get("/requests").text


def test_student_text_is_escaped(web):
    c, _ = enter(web, "mariam", "secret-1")
    html = ask(c, "<script>alert(1)</script> في ورشة؟").json["html"]
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_limits(web):
    c, _ = enter(web, "mariam", "secret-1")
    assert ask(c, "").status_code == 400 and ask(c, "س" * 501).status_code == 400
    assert [ask(c, "مرحبا").status_code for _ in range(13)][-1] == 429


def test_student_can_forward_only_own_answer(web):
    c, _ = enter(web, "mariam", "secret-1")
    mid = int(re.search(r'data-forward="(\d+)"', ask(c, "متى السحب والإضافة؟").json["html"])[1])
    other, _ = enter(web, "hala", "secret-2")
    assert other.post("/api/forward", json={"message": mid}, headers={"X-CSRF": other.token}).status_code == 404
    assert "بناءً على طلبك" in c.post("/api/forward", json={"message": mid}, headers={"X-CSRF": c.token}).json["text"]


def test_chair_sees_the_student_number_from_the_university_email(web, store):
    uid = store.microsoft_user("2300908118@st.aabu.edu.jo", "مريم غزاوي", "student", "x")["id"]
    other = store.microsoft_user("2300908001@st.aabu.edu.jo", "هالة", "student", "y")["id"]
    first = store.add_request(uid, "بدي استثناء لتسجيل مادة مغلقة", "personal")
    chair, _ = enter(web, "chair", "secret-3")
    page = chair.get("/desk").text
    assert "مريم غزاوي" in page and "2300908118" in page and "@st.aabu.edu.jo" not in page
    store.add_request(uid, "في ورشة بايثون للقسم؟", "insufficient")
    rid = store.open_requests()[-1]["id"]
    store.add_request(other, "في ورشة بايثون بالقسم؟", "insufficient", linked_to=rid)
    page = chair.get("/desk").text
    assert "سأله طالبان" in page and "2300908001" in page
    student1, _ = enter(web, "mariam", "secret-1")          # الطالب ما بيشوف أرقام غيره
    assert "2300908001" not in student1.get("/requests").text


def test_student_number_only_from_digits():
    from app.formatting import student_number
    assert student_number("2300908118@st.aabu.edu.jo") == "2300908118"
    assert student_number("2300908118") == "2300908118"
    assert student_number("student1") == "" and student_number("suhaila") == "" and student_number(None) == ""


# ---------------------------------------------------------------- بيانات القسم: رئيسة القسم بتضيف معلومة محدّثة
def test_chair_adds_new_information_and_the_assistant_answers_from_it(web, store):
    q = "متى آخر موعد لتسليم تقارير التدريب الميداني هالفصل؟"
    student, _ = enter(web, "mariam", "secret-1")
    assert 'is-answer' not in ask(student, q).json["html"] or "15/03/2027" not in ask(student, q).json["html"]
    chair, _ = enter(web, "chair", "secret-3")
    page = chair.get("/desk/data").text
    assert "بيانات القسم" in page and "الوثائق الرسمية المجمّعة" in page
    r = chair.post("/desk/data", data={"csrf": chair.token, "title": "آخر موعد لتسليم تقارير التدريب الميداني",
                                       "text": "آخر موعد لتسليم تقارير التدريب الميداني للفصل الثاني هو الخميس 15/03/2027 لمنسق التدريب.",
                                       "category": "field_training", "source_url": ""}, follow_redirects=True)
    assert "انحفظت المعلومة" in r.text
    out = ask(student, q).json["html"]
    assert "15/03/2027" in out and "is-answer" in out
    assert "آخر موعد لتسليم تقارير التدريب الميداني" in chair.get("/desk/data?q=تقارير التدريب").text

    note = store.notes()[0]
    chair.post(f"/desk/data/{note['id']}", data={"csrf": chair.token, "title": note["title"], "category": "field_training",
                                                 "text": "آخر موعد لتسليم تقارير التدريب الميداني صار الأحد 22/03/2027.",
                                                 "source_url": "https://aabu.edu.jo/training"})
    out = ask(student, "آخر موعد تسليم تقارير التدريب الميداني؟").json["html"]
    assert "22/03/2027" in out and "15/03/2027" not in out

    chair.post(f"/desk/data/{note['id']}", data={"csrf": chair.token, "do": "retire"})
    assert "22/03/2027" not in ask(student, "آخر موعد تسليم تقارير التدريب الميداني؟").json["html"]


def test_only_the_chair_manages_data_and_bad_input_is_refused(web):
    student, _ = enter(web, "mariam", "secret-1")
    assert student.get("/desk/data").status_code == 403
    assert student.post("/desk/data", data={"csrf": student.token, "title": "x", "text": "y",
                                            "category": "general"}).status_code == 403
    chair, _ = enter(web, "chair", "secret-3")
    assert chair.post("/desk/data", data={"csrf": chair.token, "title": "", "text": "y", "category": "general"}).status_code == 400
    assert chair.post("/desk/data", data={"csrf": chair.token, "title": "x", "text": "y", "category": "hack"}).status_code == 400
    assert chair.post("/desk/data", data={"csrf": chair.token, "title": "x", "text": "y", "category": "general",
                                          "source_url": "javascript:alert(1)"}).status_code == 400


def test_public_reply_can_have_no_expiry(web, store):
    import datetime as dt
    from agent.orchestrator import Orchestrator
    student, _ = enter(web, "mariam", "secret-1")
    rid = ask(student, "هل في ورشة بايثون للقسم هالفصل؟").json
    chair, _ = enter(web, "chair", "secret-3")
    assert 'value="forever"' in chair.get("/desk").text
    req = store.open_requests()[0]["id"]
    r = chair.post(f"/desk/{req}", data={"csrf": chair.token, "text": "الورشة كل يوم أحد بمختبر 3.", "scope": "public",
                                         "lasts": "forever", "expires_on": ""}, follow_redirects=True)
    assert r.status_code == 200
    saved = store.saved_replies()[0]
    assert saved["expires_on"] == "9999-12-31"
    assert "بدون تاريخ انتهاء" in chair.get("/desk/replies").text
    later = Orchestrator(store, model=None, today=dt.date(2035, 6, 1))        # بعد سنين لسا مستعمل
    assert later.ask(store.hala, "في ورشة بايثون بالقسم؟").action == "answer"
    # تعديل: من "ما بينتهي" لتاريخ، وبالعكس
    chair.post(f"/desk/replies/{saved['id']}", data={"csrf": chair.token, "text": saved["text"], "lasts": "until",
                                                     "expires_on": "2027-03-01", "do": "save"})
    assert store.saved_replies()[0]["expires_on"] == "2027-03-01"
    chair.post(f"/desk/replies/{saved['id']}", data={"csrf": chair.token, "text": saved["text"], "lasts": "forever",
                                                     "expires_on": "", "do": "save"})
    assert store.saved_replies()[0]["expires_on"] == "9999-12-31"


# ---------------------------------------------------------------- ملف اختياري مع المعلومة
def _docx(paragraphs):
    import io, zipfile
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def _pdf(text):
    """PDF صغير فيه نص لاتيني وأرقام (يكفي لفحص الاستخراج)."""
    import io
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    w = PdfWriter(); page = w.add_blank_page(300, 200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject(); stream.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = w._add_object(stream)
    buf = io.BytesIO(); w.write(buf); return buf.getvalue()


def test_chair_can_attach_a_file_and_the_assistant_answers_from_it(web, store):
    import io
    chair, _ = enter(web, "chair", "secret-3")
    doc = _docx(["تعليمات ورشة البايثون للقسم", "موعد ورشة البايثون يوم الاثنين 08/02/2027 في مختبر 5.",
                 "التسجيل عند منسق الأنشطة."])
    r = chair.post("/desk/data", data={"csrf": chair.token, "title": "ورشة البايثون", "text": "", "category": "announcements",
                                       "file": (io.BytesIO(doc), "ورشة.docx")}, content_type="multipart/form-data",
                   follow_redirects=True)
    assert "انحفظت المعلومة" in r.text and "ورشة.docx" in r.text
    student, _ = enter(web, "mariam", "secret-1")
    out = ask(student, "متى ورشة البايثون؟").json["html"]
    assert "08/02/2027" in out and "is-answer" in out
    fid = store.notes()[0]["file_id"]
    got = student.get(f"/files/{fid}")
    assert got.status_code == 200 and got.data == doc and "attachment" in got.headers["Content-Disposition"]
    assert web.test_client().get(f"/files/{fid}").status_code == 302           # بدون دخول

    note = store.notes()[0]                                                    # شيلي الملف، والنص فاضي → مرفوض
    assert chair.post(f"/desk/data/{note['id']}", data={"csrf": chair.token, "title": note["title"], "text": "",
                      "category": "announcements", "remove_file": "1"}).status_code == 400
    chair.post(f"/desk/data/{note['id']}", data={"csrf": chair.token, "title": note["title"], "category": "announcements",
               "text": "الورشة انلغت.", "remove_file": "1"})
    assert store.notes()[0]["file_id"] is None and "08/02/2027" not in ask(student, "متى ورشة البايثون؟").json["html"]


def test_file_types_and_text_extraction():
    import pytest as _pytest
    from app.file_text import FileError, extract, parts
    assert "Room 5 on 08/02/2027" in extract("a.pdf", _pdf("Room 5 on 08/02/2027"))
    assert "مختبر" in extract("a.docx", _docx(["مختبر 5"]))
    assert extract("a.txt", "سطر أول\n\n  سطر ثاني ".encode()) == "سطر أول\nسطر ثاني"
    with _pytest.raises(FileError):
        extract("a.exe", b"MZ")
    with _pytest.raises(FileError):
        extract("a.pdf", b"not a pdf")
    with _pytest.raises(FileError):
        extract("a.txt", b"x" * (5 * 1024 * 1024 + 1))
    long = "\n".join(f"سطر رقم {i} فيه كلام" for i in range(300))
    pieces = parts(long)
    assert len(pieces) > 1 and all(len(p) <= 900 for p in pieces) and "سطر رقم 299" in pieces[-1]


def test_bad_upload_is_refused_and_note_without_text_or_file_too(web):
    import io
    chair, _ = enter(web, "chair", "secret-3")
    r = chair.post("/desk/data", data={"csrf": chair.token, "title": "x", "text": "", "category": "general",
                                       "file": (io.BytesIO(b"MZ"), "virus.exe")}, content_type="multipart/form-data")
    assert r.status_code == 400 and "مش مدعوم" in r.text
    assert chair.post("/desk/data", data={"csrf": chair.token, "title": "x", "text": "", "category": "general"}).status_code == 400


# ---------------------------------------------------------------- تحديث البيانات كل فصل (السكرابر) بدون ما يضيع إشي
def test_new_semester_data_is_used_after_restart_and_chair_notes_survive(store, tmp_path):
    import json
    from agent.orchestrator import Orchestrator
    from retrieval.chunker import CHUNKS
    from retrieval.search import Searcher
    from tests.conftest import TODAY
    lines = CHUNKS.read_text(encoding="utf-8").splitlines()
    new = {"chunk_id": "calendar-newterm-1", "title": "بداية التسجيل للفصل الصيفي 2027",
           "text": "التقويم الجامعي: بداية التسجيل للفصل الصيفي 2027\nالموعد: الأحد 20/06/2027", "category": "summer_news",
           "term": "2026-2027-S3", "source_url": "https://aabu.edu.jo/ar/pages/academiccalendar.aspx",
           "collected_at": "2027-06-01", "reviewed": True, "starts_on": "2027-06-20", "ends_on": "2027-06-20"}
    (tmp_path / "chunks.jsonl").write_text("\n".join(lines + [json.dumps(new, ensure_ascii=False)]), encoding="utf-8")
    store.add_note("رقم مكتب القسم", "مكتب قسم علم البيانات بالطابق الثاني غرفة 214.", "department_info")

    def restart():                                   # زي ما Render بيعيد التشغيل بعد ما وعود ترفع بيانات جديدة
        orch = Orchestrator(store, Searcher(tmp_path / "chunks.jsonl", today=TODAY), None, TODAY)
        app = create_app(store, orch); app.testing = True
        return app

    app = restart()
    student, _ = enter(app, "mariam", "secret-1")
    assert "20/06/2027" in ask(student, "متى بداية التسجيل للفصل الصيفي 2027؟").json["html"]
    assert "214" in ask(student, "وين مكتب قسم علم البيانات؟").json["html"]      # إضافة الدكتورة ما راحت
    chair, _ = enter(app, "chair", "secret-3")
    assert "summer_news" in chair.get("/desk/data").text                         # تصنيف جديد بيظهر لحاله


# ---------------------------------------------------------------- صور و PDF ممسوح: OCR
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
       b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


def ocr_app(store, searcher, ocr):
    from agent.orchestrator import Orchestrator
    from tests.conftest import TODAY
    app = create_app(store, Orchestrator(store, searcher, None, TODAY), ocr=ocr)
    app.testing = True
    return app


def test_image_is_read_with_ocr_and_answered_later(store, searcher):
    import io
    seen = []

    def fake_ocr(mime, data):
        seen.append(mime)
        return "إعلان: امتحان مادة تعلم الآلة التعويضي يوم الأربعاء 17/02/2027 الساعة 10 بقاعة 103."
    app = ocr_app(store, searcher, fake_ocr)
    chair, _ = enter(app, "chair", "secret-3")
    r = chair.post("/desk/data", data={"csrf": chair.token, "title": "إعلان امتحان تعويضي", "text": "", "category": "announcements",
                                       "file": (io.BytesIO(PNG), "اعلان.png")}, content_type="multipart/form-data",
                   follow_redirects=True)
    assert "قرأنا النص من الملف (OCR)" in r.text and seen == ["image/png"]
    student, _ = enter(app, "mariam", "secret-1")
    out = ask(student, "متى الامتحان التعويضي لتعلم الآلة؟").json["html"]
    assert "17/02/2027" in out and "is-answer" in out


def test_scanned_pdf_goes_to_ocr_but_a_text_pdf_does_not(store, searcher):
    import io
    from tests.test_app import _pdf
    calls = []
    app = ocr_app(store, searcher, lambda mime, data: calls.append(mime) or "نص من الصورة: القاعة 205")
    chair, _ = enter(app, "chair", "secret-3")
    blank = _pdf("")                                                     # PDF بدون نص (زي الممسوح)
    chair.post("/desk/data", data={"csrf": chair.token, "title": "ممسوح", "text": "", "category": "general",
                                   "file": (io.BytesIO(blank), "scan.pdf")}, content_type="multipart/form-data")
    assert calls == ["application/pdf"] and "205" in store.notes()[0]["file_text"]
    chair.post("/desk/data", data={"csrf": chair.token, "title": "نصي", "text": "", "category": "general",
                                   "file": (io.BytesIO(_pdf("Hall 301 opens at 8 every Sunday morning")), "t.pdf")},
               content_type="multipart/form-data")
    assert calls == ["application/pdf"]                                  # ما انطلب OCR للـ PDF اللي فيه نص


def test_without_ocr_or_when_it_fails_the_file_is_kept_with_a_clear_message(store, searcher):
    import io
    chair, _ = enter(ocr_app(store, searcher, None), "chair", "secret-3")
    r = chair.post("/desk/data", data={"csrf": chair.token, "title": "صورة", "text": "", "category": "general",
                                       "file": (io.BytesIO(PNG), "a.png")}, content_type="multipart/form-data",
                   follow_redirects=True)
    assert "بدها مفتاح Gemini" in r.text and store.notes()[0]["file_id"]

    def broken(mime, data):
        raise RuntimeError("down")
    chair2, _ = enter(ocr_app(store, searcher, broken), "chair", "secret-3")
    r = chair2.post("/desk/data", data={"csrf": chair2.token, "title": "صورة 2", "text": "", "category": "general",
                                        "file": (io.BytesIO(PNG), "b.png")}, content_type="multipart/form-data",
                    follow_redirects=True)
    assert "فشلت هلأ" in r.text


def test_gemini_transcribe_sends_the_file_and_reads_the_text(monkeypatch):
    import base64
    from types import SimpleNamespace
    from llm import gemini
    sent = {}

    def post(url, json=None, timeout=None, headers=None):
        sent.update(json)
        return SimpleNamespace(status_code=200, json=lambda: {"candidates": [{"content": {"parts": [{"text": " القاعة 103 \n"}]}}]})
    monkeypatch.setattr(gemini.requests, "post", post)
    g = gemini.Gemini(api_key="k", model="m")
    assert g.transcribe("image/png", PNG) == "القاعة 103"
    part = sent["contents"][0]["parts"][0]["inlineData"]
    assert part["mimeType"] == "image/png" and base64.b64decode(part["data"]) == PNG
    monkeypatch.setattr(gemini.requests, "post", lambda *a, **k: SimpleNamespace(
        status_code=200, json=lambda: {"candidates": [{"content": {"parts": [{"text": gemini.NO_TEXT}]}}]}))
    assert g.transcribe("image/png", PNG) == ""


def test_chair_information_can_expire_or_last_forever(store, searcher):
    import datetime as dt
    from agent.orchestrator import Orchestrator
    from tests.conftest import TODAY
    orch = Orchestrator(store, searcher, None, TODAY)
    app = create_app(store, orch); app.testing = True
    chair, _ = enter(app, "chair", "secret-3")
    page = chair.get("/desk/data").text
    assert 'name="lasts" value="until"' in page and 'value="forever"' in page
    soon = (dt.date.today() + dt.timedelta(days=10)).isoformat()
    chair.post("/desk/data", data={"csrf": chair.token, "title": "محاضرة تعويضية لتعلم الآلة", "category": "announcements",
                                   "text": "المحاضرة التعويضية لتعلم الآلة يوم السبت بقاعة 410.", "lasts": "until",
                                   "expires_on": soon})
    chair.post("/desk/data", data={"csrf": chair.token, "title": "مكتب القسم", "category": "department_info",
                                   "text": "مكتب قسم علم البيانات بالطابق الثاني غرفة 214.", "lasts": "forever", "expires_on": ""})
    by_title = {n["title"]: n for n in store.notes()}
    assert by_title["محاضرة تعويضية لتعلم الآلة"]["expires_on"] == soon
    assert by_title["مكتب القسم"]["expires_on"] == "9999-12-31"
    student, _ = enter(app, "mariam", "secret-1")
    assert "410" in ask(student, "وين المحاضرة التعويضية لتعلم الآلة؟").json["html"]

    orch.fixed_today = dt.date.today() + dt.timedelta(days=11)          # بعد ما انتهت
    assert "410" not in ask(student, "وين المحاضرة التعويضية لتعلم الآلة؟").json["html"]
    assert "214" in ask(student, "وين مكتب قسم علم البيانات؟").json["html"]    # اللي ما بتنتهي لسا شغالة
    assert chair.post("/desk/data", data={"csrf": chair.token, "title": "x", "text": "y", "category": "general",
                                          "lasts": "until", "expires_on": "2020-01-01"}).status_code == 400


# ---------------------------------------------------------------- قائمة الحساب وصورة الحساب
def test_header_shows_short_name_and_hides_the_rest_in_the_menu(web, store):
    from app.formatting import short_name
    assert short_name("مريم حسن محمود غزاوي") == "مريم غزاوي" and short_name("رئيسة القسم") == "رئيسة القسم"
    store.add_user("long", "مريم حسن محمود غزاوي", "secret-7")
    c, _ = enter(web, "long", "secret-7")
    page = c.get("/ask").text
    summary = page.split("<summary", 1)[1].split("</summary>", 1)[0]
    assert "مريم غزاوي" in summary and "حسن" not in summary
    menu = page.split('class="menu-list"', 1)[1].split("</details>", 1)[0]
    assert "الإعدادات" in menu and "خروج" in menu and "data-mode" in menu


def test_profile_photo_upload_view_and_remove(web, store):
    import io
    from tests.test_app import PNG
    c, _ = enter(web, "mariam", "secret-1")
    r = c.post("/settings/avatar", data={"csrf": c.token, "photo": (io.BytesIO(PNG), "me.png")},
               content_type="multipart/form-data", follow_redirects=True)
    assert "انحفظت الصورة" in r.text and f'/avatar/{store.mariam}' in c.get("/ask").text
    got = c.get(f"/avatar/{store.mariam}")
    assert got.status_code == 200 and got.data == PNG and got.mimetype == "image/png"
    other, _ = enter(web, "hala", "secret-2")
    assert other.get(f"/avatar/{store.mariam}").status_code == 404           # طالب ما بيشوف صورة غيره
    chair, _ = enter(web, "chair", "secret-3")
    assert chair.get(f"/avatar/{store.mariam}").status_code == 200
    fake = c.post("/settings/avatar", data={"csrf": c.token, "photo": (io.BytesIO(b"<svg onload=x>"), "x.png")},
                  content_type="multipart/form-data")
    assert fake.status_code == 400                                          # الاسم png بس المحتوى مش صورة
    big = c.post("/settings/avatar", data={"csrf": c.token, "photo": (io.BytesIO(PNG + b"0" * (1024 * 1024)), "b.png")},
                 content_type="multipart/form-data")
    assert big.status_code == 400
    c.post("/settings/avatar", data={"csrf": c.token, "do": "remove"})
    assert c.get(f"/avatar/{store.mariam}").status_code == 404 and not store.has_avatar(store.mariam)
