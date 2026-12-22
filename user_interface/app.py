import streamlit as st
import sys
import base64
import streamlit.components.v1 as components
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "database"))

import db_manager as db
import account_requests as accounts
import init_db as schema


@st.cache_resource
def prepare_database():
    """On a fresh server (e.g. Streamlit Cloud) the database file does not
    exist yet: create it, then add any accounts listed in the app's secrets
    (Settings > Secrets) so someone can log in."""
    if not db.DB_PATH.exists():
        schema.init_db()
    try:
        seed_users = st.secrets.get("seed_users", [])
    except Exception:
        seed_users = []
    for user in seed_users:
        try:
            db.create_user(user["university_id"], user["full_name"],
                           user["password"], user["role"])
        except Exception:
            pass  # already exists
    return True


prepare_database()

sys.path.insert(0, str(ROOT))
from integration.engine import ask as ask_engine


# Page configuration

st.set_page_config(
    page_title="AcadLink-AI",
    page_icon="🎓",
    layout="wide"
)


# Shared visual theme and supplied university photographs.
ASSETS = Path(__file__).resolve().parent / "assets"
st.markdown("<style>" + (ASSETS / "theme.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)

def asset_url(name):
    path = ASSETS / name
    mime = "image/png" if path.suffix == ".png" else "image/webp"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")

def brand():
    st.markdown("""
    <div class="brand">
      <div class="brand-name">AcadLink–AI</div>
      <div class="brand-sub">جامعة آل البيت<br>قسم علم البيانات والذكاء الاصطناعي</div>
    </div>""", unsafe_allow_html=True)

def team():
    st.markdown("""
    <div class="team"><h3>فريق التطوير</h3>
    <div class="team-names"><span>وعود الخزاعلة</span><span>شهد غفار</span><span>هالة ابوشندي</span><span>مريم غزاوي</span></div></div>
    """, unsafe_allow_html=True)

def guide():
    st.subheader("دليل الاستخدام")
    st.markdown("""
    <style>
    .guide-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;direction:rtl;margin:4px 0 8px;}
    .guide-step{padding:12px 14px;border:1px solid #d6c6af;border-radius:12px;background:#fffdf8;text-align:right;}
    .guide-step b{color:#073d39;display:block;margin-bottom:4px;}
    .guide-step span{color:#52665c;font-size:14px;line-height:1.55;}
    @media(max-width:700px){.guide-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
    </style>
    <div class="guide-grid">
      <div class="guide-step"><b>١. تسجيل الدخول</b><span>ادخل بحسابك أو اطلب إنشاء حساب.</span></div>
      <div class="guide-step"><b>٢. المحادثة</b><span>اكتب استفسارك أو أرسل طلبًا لرئيسة القسم.</span></div>
      <div class="guide-step"><b>٣. متابعة الطلب</b><span>تابع الحالة واقرأ الرد من صفحة طلباتي.</span></div>
      <div class="guide-step"><b>٤. الإعلانات</b><span>اطّلع على أحدث تنبيهات القسم.</span></div>
    </div>
    """, unsafe_allow_html=True)
    components.html("""
    <div dir="rtl" style="font-family:Segoe UI,Tahoma,sans-serif">
    <button id="speak" style="background:#073d39;color:white;border:none;padding:12px 19px;border-radius:10px;cursor:pointer;font-size:15px">🔊 استمع إلى الدليل</button>
    <button id="stop" style="background:#f8f3eb;color:#073d39;border:1px solid #ae884e;padding:12px;border-radius:10px;cursor:pointer">إيقاف</button>
    <p id="note" style="color:#635944;font-size:12px"></p>
    <script>
    const note=document.getElementById("note");
    document.getElementById("speak").onclick=()=>{
      if(!("speechSynthesis" in window)){note.textContent="المتصفح لا يدعم القراءة الصوتية. اقرأ الدليل أعلاه.";return;}
      const v=speechSynthesis.getVoices().find(v=>v.lang.startsWith("ar"));
      if(!v){note.textContent="لا يوجد صوت عربي متاح في المتصفح. اقرأ الدليل أعلاه.";return;}
      speechSynthesis.cancel();
      const u=new SpeechSynthesisUtterance("أهلاً بك في أكاد لينك. سجّل الدخول، ثم اكتب استفسارك الأكاديمي. إذا كنت تحتاج إلى قرار من رئيسة القسم، أرسل طلباً من القائمة. تابع حالة طلبك من صفحة طلباتي، وراجع الإعلانات الأكاديمية.");
      u.lang=v.lang;u.voice=v;u.rate=0.9;u.onerror=()=>note.textContent="تعذر تشغيل الصوت. اقرأ الدليل أعلاه.";
      speechSynthesis.speak(u);
    };
    document.getElementById("stop").onclick=()=>{if("speechSynthesis" in window)speechSynthesis.cancel();};
    </script></div>""", height=65)

def hero():
    campus=asset_url("university.webp")
    mascot=asset_url("mascot-art.png")
    st.markdown(f"""
    <section class="hero">
      <div class="campus-photo" role="img" aria-label="بوابة جامعة آل البيت" style="background-image:url('{campus}')"></div>
      <div class="hero-content">
        <div class="mascot" role="img" aria-label="المرشد الأكاديمي الآلي" style="background-image:url('{mascot}')"></div>
        <div class="hero-text"><span class="eyebrow">أهلاً بك في AcadLink-AI</span>
        <h1>رحلتك الأكاديمية، بذكاء</h1>
        <p>المساعد الأكاديمي لقسم علم البيانات والذكاء الاصطناعي. اطرح استفسارك، تواصل مع رئيسة القسم، وتابع طلباتك الأكاديمية.</p></div>
      </div>
    </section>
    <div class="services">
      <div class="service"><div class="service-icon">◌</div><strong>المحادثة الأكاديمية</strong><small>اسأل عن المعلومات الأكاديمية</small></div>
      <div class="service"><div class="service-icon">✎</div><strong>إرسال طلب</strong><small>تواصل مع رئيسة القسم</small></div>
      <div class="service"><div class="service-icon">✓</div><strong>متابعة الطلبات</strong><small>تابع الحالات والردود</small></div>
      <div class="service"><div class="service-icon">◎</div><strong>الإعلانات</strong><small>اطلع على تنبيهات القسم</small></div>
    </div>""", unsafe_allow_html=True)

# Session management

if "user" not in st.session_state:
    st.session_state.user = None

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None

if "notice" not in st.session_state:
    st.session_state.notice = None


STATUSES = {
    "new": "جديد",
    "in_review": "قيد المراجعة",
    "answered": "تمت الإجابة"
}

INDEX_STATUSES = {
    "pending": "بانتظار الفهرسة",
    "processing": "قيد التنفيذ",
    "completed": "مكتملة",
    "failed": "فشلت"
}


def notify(message):
    st.session_state.notice = message
    st.rerun()


# Login page

def login_page():
    brand()
    hero()
    left, right = st.columns([1, 1], gap="large")
    with right:
        st.subheader("بوابة الدخول")
        login_tab, signup_tab = st.tabs(["تسجيل الدخول", "طلب إنشاء حساب"])
        with login_tab:
            with st.form("login_form"):
                university_id = st.text_input("الرقم الجامعي أو معرّف رئيسة القسم")
                password = st.text_input("كلمة المرور الخاصة بالمشروع", type="password")
                if st.form_submit_button("تسجيل الدخول", use_container_width=True):
                    if not university_id.strip() or not password:
                        st.warning("يرجى إدخال جميع البيانات")
                    else:
                        user = db.login(university_id.strip(), password)
                        if user:
                            st.session_state.user = user
                            st.rerun()
                        else:
                            st.error("تعذر تسجيل الدخول. تحققي من البيانات أو اعتماد الحساب.")
        with signup_tab:
            st.info("حساب مستقل عن بوابة الجامعة. يتم تفعيله بعد أن تتحقق رئيسة القسم من هويتك وتعتمد الطلب.")
            with st.form("signup_form", clear_on_submit=True):
                name = st.text_input("الاسم الكامل")
                uid = st.text_input("الرقم الجامعي", key="signup_uid")
                pwd = st.text_input("كلمة مرور جديدة للمشروع", type="password", key="signup_pwd")
                confirm = st.text_input("تأكيد كلمة المرور", type="password", key="signup_confirm")
                if st.form_submit_button("إرسال طلب إنشاء الحساب", use_container_width=True):
                    if pwd != confirm:
                        st.warning("كلمتا المرور غير متطابقتين.")
                    else:
                        try:
                            accounts.submit(uid, name, pwd)
                            st.success("تم إرسال طلب الحساب. يمكنك تسجيل الدخول بعد اعتماده.")
                        except ValueError as error:
                            st.error(str(error))
        st.caption("لا تستخدم كلمة مرور حسابك الجامعي في هذا النظام.")
    with left:
        faculty = asset_url("faculty.webp")
        st.markdown(f'''<div class="faculty" role="img" aria-label="كلية الأمير الحسين بن عبدالله الثاني لتكنولوجيا المعلومات" style="background-image:url('{faculty}')"></div>''', unsafe_allow_html=True)
        st.subheader("كليتنا")
        st.write("كلية الأمير الحسين بن عبدالله الثاني لتكنولوجيا المعلومات")
    guide()
    team()


def account_approval_page(admin_id):
    st.subheader("طلبات إنشاء حسابات الطلاب")
    st.info("تحققي من هوية الطالب ورقمه الجامعي عبر سجلات القسم المعتمدة قبل الموافقة. لا يعرض النظام كلمات المرور.")
    rows = accounts.pending(admin_id)
    if not rows:
        st.info("لا توجد طلبات حسابات بانتظار الاعتماد.")
    for row in rows:
        rid = row["request_id"]
        with st.expander(f'{row["full_name"]} — {row["university_id"]}'):
            st.caption(row["created_at"])
            verified = st.checkbox("تحققت من هوية الطالب ورقمه الجامعي", key=f"verify_account_{rid}")
            yes, no = st.columns(2)
            if yes.button("اعتماد الحساب", key=f"approve_{rid}", disabled=not verified):
                try:
                    accounts.decide(admin_id, rid, True)
                    notify("تم اعتماد الحساب.")
                except (ValueError, PermissionError) as error:
                    st.error(str(error))
            if no.button("رفض الطلب", key=f"reject_{rid}"):
                try:
                    accounts.decide(admin_id, rid, False)
                    notify("تم رفض الطلب.")
                except (ValueError, PermissionError) as error:
                    st.error(str(error))


# Student chat

def chat_page(user_id):

    st.subheader("المحادثة الأكاديمية")

    st.info(
        "يمكنك كتابة استفسارك الأكاديمي "
        "أو إرسال طلب لرئيسة القسم."
    )

    if st.session_state.conversation_id is None:

        st.session_state.conversation_id = (
            db.create_conversation(user_id)
        )

    conversation_id = st.session_state.conversation_id

    messages = db.get_messages(
        user_id,
        conversation_id
    )

    for message in messages:

        role = (
            "user"
            if message["sender"] == "student"
            else "assistant"
        )

        with st.chat_message(role):
            st.write(message["content"])

    question = st.chat_input(
        "اكتب استفسارك الأكاديمي هنا..."
    )

    if question and question.strip():

        db.save_message(
            user_id,
            conversation_id,
            "student",
            question.strip()
        )

        with st.spinner("عم دوّر بالوثائق..."):
            try:
                answer = ask_engine(user_id, question.strip())["answer"]
            except Exception as exc:  # المحادثة ما بتوقف إذا صار خطأ بالمحرك
                answer = (
                    "صار خطأ بمحرك الإجابة، جرّب كمان مرة أو "
                    f"أرسل استفسارك لرئيسة القسم من صفحة إرسال طلب. ({exc})"
                )

        db.save_message(
            user_id,
            conversation_id,
            "assistant",
            answer
        )

        st.rerun()


# Submit student request

def submit_request_page(user_id):

    st.subheader("إرسال طلب لرئيسة القسم")

    with st.form("request_form", clear_on_submit=True):

        question = st.text_area(
            "تفاصيل الطلب",
            height=180
        )

        submitted = st.form_submit_button(
            "إرسال الطلب",
            use_container_width=True
        )

        if submitted:

            if question.strip():

                request_id = db.create_request(
                    user_id,
                    question.strip()
                )

                st.success(
                    f"تم إرسال الطلب رقم {request_id}"
                )

            else:
                st.warning("يرجى كتابة تفاصيل الطلب")


# Student requests

def student_requests_page(user_id):

    st.subheader("متابعة الطلبات")

    requests = db.get_student_requests(user_id)

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "جديد",
        sum(r["status"] == "new" for r in requests)
    )

    col2.metric(
        "قيد المراجعة",
        sum(r["status"] == "in_review" for r in requests)
    )

    col3.metric(
        "تمت الإجابة",
        sum(r["status"] == "answered" for r in requests)
    )

    st.divider()

    if not requests:
        st.info("لا توجد طلبات حاليًا")

    for request in requests:

        request_id = request["request_id"]

        status = STATUSES[request["status"]]

        with st.expander(
            f"طلب رقم {request_id} - {status}"
        ):

            st.write("الاستفسار:", request["question"])

            st.write("الحالة:", status)

            st.caption(request["created_at"])

            replies = db.get_request_replies(
                user_id,
                request_id
            )

            if replies:

                st.markdown("**رد رئيسة القسم:**")

                for reply in replies:
                    st.success(reply["reply"])
                    st.caption(reply["created_at"])

            else:
                st.info("لم يتم الرد على الطلب بعد")


# Student announcements

def student_announcements_page(user_id):

    st.subheader("الإعلانات الأكاديمية")

    announcements = db.get_announcements(user_id)

    if not announcements:
        st.info("لا توجد إعلانات حاليًا")

    for announcement in announcements:

        with st.expander(
            announcement["title"],
            expanded=True
        ):

            st.write(announcement["content"])

            st.caption(
                "آخر تحديث: "
                + announcement["updated_at"]
            )


# Student interface

def student_page(user):

    user_id = user["user_id"]

    brand()
    st.title("المساعد الأكاديمي الذكي")

    st.write("أهلًا، " + user["full_name"])

    page = st.sidebar.radio(
        "القائمة الرئيسية",
        [
            "المحادثة",
            "إرسال طلب",
            "طلباتي",
            "الإعلانات الأكاديمية",
            "دليل الاستخدام وفريق التطوير"
        ],
        key="student_navigation"
    )

    if page == "المحادثة":

        chat_page(user_id)

    elif page == "إرسال طلب":

        submit_request_page(user_id)

    elif page == "طلباتي":

        student_requests_page(user_id)

    elif page == "الإعلانات الأكاديمية":

        student_announcements_page(user_id)

    elif page == "دليل الاستخدام وفريق التطوير":
        guide()
        team()


# Admin dashboard

def admin_requests_page(admin_id):

    stats = db.get_statistics(admin_id)

    col1, col2, col3 = st.columns(3)

    col1.metric("الطلبات الجديدة", stats["new"])

    col2.metric("قيد المراجعة", stats["in_review"])

    col3.metric("تمت الإجابة", stats["answered"])

    col4, col5, col6 = st.columns(3)

    col4.metric("الوثائق", stats["documents"])

    col5.metric("المقاطع النصية", stats["chunks"])

    col6.metric("فجوات المعرفة", stats["knowledge_gaps"])

    st.divider()

    st.subheader("إدارة طلبات الطلبة")

    requests = db.get_all_requests(admin_id)

    selected_status = st.selectbox(
        "تصفية الطلبات حسب الحالة",
        [
            "جميع الطلبات",
            "جديد",
            "قيد المراجعة",
            "تمت الإجابة"
        ]
    )

    if selected_status != "جميع الطلبات":

        requests = [
            request for request in requests
            if STATUSES[request["status"]] == selected_status
        ]

    if not requests:
        st.info("لا توجد طلبات ضمن هذه الحالة")

    for request in requests:

        request_id = request["request_id"]

        status = STATUSES[request["status"]]

        with st.expander(
            f"طلب رقم {request_id} - "
            f"{request['full_name']} - {status}"
        ):

            st.write("اسم الطالب:", request["full_name"])

            st.write(
                "الرقم الجامعي:",
                request["university_id"]
            )

            st.write("الاستفسار:", request["question"])

            st.write("الحالة:", status)

            st.caption(request["created_at"])

            if request["status"] != "answered":

                if request["status"] == "new":

                    if st.button(
                        "تحويل إلى قيد المراجعة",
                        key=f"review_{request_id}"
                    ):

                        db.update_request_status(
                            admin_id,
                            request_id,
                            "in_review"
                        )

                        notify("تم تحديث حالة الطلب")

                with st.form(f"reply_{request_id}"):

                    reply = st.text_area(
                        "اكتب الرد",
                        height=140
                    )

                    submitted = st.form_submit_button(
                        "إرسال الرد",
                        use_container_width=True
                    )

                    if submitted:

                        if reply.strip():

                            db.reply_to_request(
                                admin_id,
                                request_id,
                                reply.strip()
                            )

                            notify("تم إرسال الرد")

                        else:
                            st.warning("يرجى كتابة الرد")

            else:
                st.success("تمت الإجابة عن هذا الطلب")


# Document management

def documents_page(admin_id):

    st.subheader("إدارة الوثائق")

    action = st.radio(
        "اختر العملية",
        [
            "عرض الوثائق",
            "إضافة وثيقة",
            "تعديل وثيقة"
        ],
        horizontal=True
    )

    documents = db.get_documents(admin_id)

    if action == "عرض الوثائق":

        st.metric("عدد الوثائق", len(documents))

        search = st.text_input("البحث عن وثيقة")

        filtered = [doc for doc in documents if search.casefold() in doc["document_title"].casefold()]
        page_count = max(1, (len(filtered) + 19) // 20)
        page_number = st.selectbox("صفحة النتائج", list(range(1, page_count + 1)), key=f"doc_page_{search}")
        st.caption(f"عدد النتائج: {len(filtered)}")
        for document in filtered[(page_number - 1)*20:page_number*20]:

            with st.expander(document["document_title"]):

                st.write(
                    "معرف الوثيقة:",
                    document["doc_uid"]
                )

                st.write(
                    "التصنيف:",
                    document["category"]
                )

                st.write(
                    "المصدر:",
                    document["source_url"]
                )

                st.write(
                    "حالة التحقق:",
                    document["verification_status"]
                )

    elif action == "إضافة وثيقة":

        with st.form("add_document_form"):

            title = st.text_input("عنوان الوثيقة")

            category = st.text_input("التصنيف")

            source_url = st.text_input("رابط المصدر")

            content = st.text_area(
                "محتوى الوثيقة",
                height=250
            )

            submitted = st.form_submit_button(
                "إضافة الوثيقة"
            )

            if submitted:

                try:

                    doc_uid = db.add_document(
                        admin_id,
                        title,
                        category,
                        source_url,
                        content
                    )

                    notify(
                        "تمت إضافة الوثيقة "
                        + doc_uid
                    )

                except (ValueError, PermissionError) as error:
                    st.error(str(error))

    elif action == "تعديل وثيقة":

        if not documents:
            st.info("لا توجد وثائق")
            return

        document_map = {
            doc["doc_uid"]: doc
            for doc in documents
        }

        doc_uid = st.selectbox(
            "اختر الوثيقة",
            list(document_map.keys()),
            format_func=lambda uid: (
                document_map[uid]["document_title"]
            )
        )

        document = document_map[doc_uid]

        versions = db.get_document_versions(
            admin_id,
            doc_uid
        )

        current_content = (
            versions[0]["content"]
            if versions
            else ""
        )

        with st.form(f"edit_document_{doc_uid}"):

            title = st.text_input(
                "عنوان الوثيقة",
                value=document["document_title"]
            )

            category = st.text_input(
                "التصنيف",
                value=document["category"] or ""
            )

            source_url = st.text_input(
                "رابط المصدر",
                value=document["source_url"] or ""
            )

            content = st.text_area(
                "محتوى الوثيقة",
                value=current_content,
                height=250
            )

            submitted = st.form_submit_button(
                "حفظ التعديلات"
            )

            if submitted:

                try:

                    version = db.update_document(
                        admin_id,
                        doc_uid,
                        title,
                        category,
                        source_url,
                        content
                    )

                    notify(
                        f"تم تحديث الوثيقة. الإصدار {version}"
                    )

                except (ValueError, PermissionError) as error:
                    st.error(str(error))


# Document version history

def versions_page(admin_id):

    st.subheader("إصدارات الوثائق")

    documents = db.get_documents(admin_id)

    if not documents:
        st.info("لا توجد وثائق")
        return

    document_map = {
        doc["doc_uid"]: doc
        for doc in documents
    }

    doc_uid = st.selectbox(
        "اختر الوثيقة",
        list(document_map.keys()),
        format_func=lambda uid: (
            document_map[uid]["document_title"]
        ),
        key="versions_document"
    )

    versions = db.get_document_versions(
        admin_id,
        doc_uid
    )

    st.metric("عدد الإصدارات", len(versions))

    for version in versions:

        number = version["version_number"]

        with st.expander(f"الإصدار رقم {number}"):

            st.write(
                "العنوان:",
                version["document_title"]
            )

            st.write(
                "حالة التحقق:",
                version["verification_status"]
            )

            st.caption(version["created_at"])

            st.write(version["content"])


# Announcement management

def announcements_page(admin_id):

    st.subheader("إدارة الإعلانات الأكاديمية")

    action = st.radio(
        "اختر العملية",
        [
            "عرض الإعلانات",
            "إضافة إعلان",
            "تعديل إعلان"
        ],
        horizontal=True,
        key="announcement_action"
    )

    announcements = db.get_announcements(admin_id)

    if action == "عرض الإعلانات":

        if not announcements:
            st.info("لا توجد إعلانات")

        for announcement in announcements:

            with st.expander(announcement["title"]):

                st.write(announcement["content"])

                status = (
                    "نشط"
                    if announcement["is_active"]
                    else "مخفي"
                )

                st.write("الحالة:", status)

                st.caption(announcement["updated_at"])

    elif action == "إضافة إعلان":

        with st.form("add_announcement_form"):

            title = st.text_input("عنوان الإعلان")

            content = st.text_area(
                "محتوى الإعلان",
                height=200
            )

            submitted = st.form_submit_button(
                "نشر الإعلان"
            )

            if submitted:

                try:

                    db.add_announcement(
                        admin_id,
                        title,
                        content
                    )

                    notify("تم نشر الإعلان بنجاح")

                except (ValueError, PermissionError) as error:
                    st.error(str(error))

    elif action == "تعديل إعلان":

        if not announcements:
            st.info("لا توجد إعلانات")
            return

        announcement_map = {
            item["announcement_id"]: item
            for item in announcements
        }

        announcement_id = st.selectbox(
            "اختر الإعلان",
            list(announcement_map.keys()),
            format_func=lambda aid: (
                announcement_map[aid]["title"]
            )
        )

        announcement = announcement_map[announcement_id]

        with st.form(f"edit_announcement_{announcement_id}"):

            title = st.text_input(
                "عنوان الإعلان",
                value=announcement["title"]
            )

            content = st.text_area(
                "محتوى الإعلان",
                value=announcement["content"],
                height=200
            )

            active = st.checkbox(
                "إظهار الإعلان للطلاب",
                value=bool(announcement["is_active"])
            )

            submitted = st.form_submit_button(
                "حفظ التعديلات"
            )

            if submitted:

                try:

                    db.update_announcement(
                        admin_id,
                        announcement_id,
                        title,
                        content,
                        active
                    )

                    notify("تم تحديث الإعلان بنجاح")

                except (ValueError, PermissionError) as error:
                    st.error(str(error))


# Re-indexing queue

def reindex_page(admin_id):

    st.subheader("متابعة مهام إعادة الفهرسة")

    st.info(
        "تعرض هذه الصفحة مهام إعادة الفهرسة المسجلة. "
        "تنفيذ الفهرسة يحتاج إلى ربط محرك الاسترجاع."
    )

    jobs = db.get_reindex_jobs(admin_id)

    pending = sum(
        job["status"] == "pending"
        for job in jobs
    )

    completed = sum(
        job["status"] == "completed"
        for job in jobs
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("جميع المهام", len(jobs))

    col2.metric("بانتظار الفهرسة", pending)

    col3.metric("المهام المكتملة", completed)

    if not jobs:
        st.info("لا توجد مهام إعادة فهرسة حاليًا")

    for job in jobs:

        job_id = job["job_id"]

        with st.expander(f"مهمة رقم {job_id}"):

            st.write(
                "الوثيقة:",
                job["document_title"]
            )

            st.write(
                "الإصدار:",
                job["version_number"]
            )

            st.write(
                "الحالة:",
                INDEX_STATUSES.get(
                    job["status"],
                    job["status"]
                )
            )

            st.caption(job["created_at"])


# Head of department interface

def admin_page(user):

    admin_id = user["user_id"]

    brand()
    st.title("لوحة تحكم رئيسة القسم")

    page = st.sidebar.radio(
        "القائمة الرئيسية",
        [
            "الطلبات والإحصائيات",
            "إدارة الوثائق",
            "إدارة الإعلانات",
            "إصدارات الوثائق",
            "مهام إعادة الفهرسة",
            "طلبات إنشاء الحسابات",
            "دليل الاستخدام وفريق التطوير"
        ],
        key="admin_navigation"
    )

    if page == "الطلبات والإحصائيات":

        admin_requests_page(admin_id)

    elif page == "إدارة الوثائق":

        documents_page(admin_id)

    elif page == "إدارة الإعلانات":

        announcements_page(admin_id)

    elif page == "إصدارات الوثائق":

        versions_page(admin_id)

    elif page == "مهام إعادة الفهرسة":

        reindex_page(admin_id)

    elif page == "طلبات إنشاء الحسابات":
        account_approval_page(admin_id)

    elif page == "دليل الاستخدام وفريق التطوير":
        guide()
        team()


# Main application

if st.session_state.user is None:

    login_page()

else:

    user = st.session_state.user

    st.sidebar.title("🎓 AcadLink-AI")

    st.sidebar.write(user["full_name"])

    if user["role"] == "student":

        st.sidebar.caption("حساب طالب")

    elif user["role"] == "admin":

        st.sidebar.caption("حساب رئيسة القسم")

    st.sidebar.divider()

    if st.sidebar.button(
        "تسجيل الخروج",
        use_container_width=True
    ):

        st.session_state.clear()

        st.rerun()

    if st.session_state.notice:

        st.success(st.session_state.notice)

        st.session_state.notice = None

    if user["role"] == "student":

        student_page(user)

    elif user["role"] == "admin":

        admin_page(user)

    else:

        st.error("صلاحية المستخدم غير معروفة")
