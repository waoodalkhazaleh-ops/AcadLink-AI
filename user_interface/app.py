import streamlit as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "database"))

import db_manager as db


# Page configuration

st.set_page_config(
    page_title="AcadLink-AI",
    page_icon="🎓",
    layout="wide"
)


# Interface design

st.markdown("""
<style>

.stApp {
    background-color: #f0f4f8;
    color: #123347;
}

h1, h2, h3 {
    color: #123347 !important;
}

[data-testid="stSidebar"] {
    background-color: #e2eaf2;
}

[data-testid="stForm"] {
    background-color: white;
    border-radius: 16px;
    padding: 25px;
    border: 1px solid #dbe3ec;
}

.stButton button,
.stFormSubmitButton button {
    background-color: #123347;
    color: white;
    border-radius: 10px;
    border: none;
    min-height: 42px;
}

.stButton button:hover,
.stFormSubmitButton button:hover {
    background-color: #24617c;
    color: white;
}

[data-testid="stMetric"] {
    background-color: white;
    padding: 20px;
    border-radius: 14px;
    border: 1px solid #dbe3ec;
}

[data-testid="stChatMessage"],
[data-testid="stExpander"] {
    background-color: white;
    border-radius: 12px;
}

[data-testid="stWidgetLabel"] p {
    color: #123347;
}

</style>
""", unsafe_allow_html=True)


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

    left, center, right = st.columns([1, 2, 1])

    with center:

        st.markdown("""
        <div style="
            text-align:center;
            background-color:#123347;
            color:white;
            padding:30px;
            border-radius:16px;
            margin-bottom:20px;
        ">
            <div style="font-size:45px;">🎓</div>
            <div style="font-size:32px;font-weight:bold;">
                AcadLink-AI
            </div>
            <p>المساعد الأكاديمي الذكي</p>
            <p>جامعة آل البيت</p>
            <p>قسم علم البيانات والذكاء الاصطناعي</p>
        </div>
        """, unsafe_allow_html=True)

        with st.form("login_form"):

            st.subheader("تسجيل الدخول")

            university_id = st.text_input(
                "الرقم الجامعي أو المعرّف الوظيفي"
            )

            password = st.text_input(
                "كلمة المرور",
                type="password"
            )

            submitted = st.form_submit_button(
                "تسجيل الدخول",
                use_container_width=True
            )

            if submitted:

                if not university_id.strip() or not password:
                    st.warning("يرجى إدخال جميع البيانات")

                else:

                    user = db.login(
                        university_id.strip(),
                        password
                    )

                    if user:
                        st.session_state.user = user
                        st.rerun()

                    else:
                        st.error("بيانات الدخول غير صحيحة")

        st.caption("AcadLink-AI | Academic Support System | 2026")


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

        answer = (
            "محرك الذكاء الاصطناعي غير متصل حاليًا. "
            "يمكنك إرسال استفسارك إلى رئيسة القسم "
            "من صفحة إرسال طلب."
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

    st.title("المساعد الأكاديمي الذكي")

    st.write("أهلًا، " + user["full_name"])

    page = st.sidebar.radio(
        "القائمة الرئيسية",
        [
            "المحادثة",
            "إرسال طلب",
            "طلباتي",
            "الإعلانات الأكاديمية"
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

        for document in documents:

            if search.lower() not in (
                document["document_title"].lower()
            ):
                continue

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

    st.title("لوحة تحكم رئيسة القسم")

    page = st.sidebar.radio(
        "القائمة الرئيسية",
        [
            "الطلبات والإحصائيات",
            "إدارة الوثائق",
            "إدارة الإعلانات",
            "إصدارات الوثائق",
            "مهام إعادة الفهرسة"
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
