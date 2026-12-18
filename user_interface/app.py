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


# User interface design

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
    background-color: #ffffff;
    border-radius: 16px;
    padding: 30px;
    border: 1px solid #dbe3ec;
    box-shadow: 0 5px 20px rgba(0,0,0,0.06);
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
    background-color: #ffffff;
    padding: 20px;
    border-radius: 14px;
    border: 1px solid #dbe3ec;
}

[data-testid="stMetricLabel"],
[data-testid="stMetricValue"] {
    color: #123347;
}

[data-testid="stChatMessage"] {
    background-color: #ffffff;
    border-radius: 12px;
    padding: 15px;
}

[data-testid="stExpander"] {
    background-color: #ffffff;
    border-radius: 12px;
    border: 1px solid #dbe3ec;
}

[data-testid="stWidgetLabel"] p {
    color: #123347;
}

.stTextInput input,
.stTextArea textarea {
    border-radius: 8px;
}

</style>
""", unsafe_allow_html=True)


# Session management

if "user" not in st.session_state:
    st.session_state.user = None

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None


STATUSES = {
    "new": "جديد",
    "in_review": "قيد المراجعة",
    "answered": "تمت الإجابة"
}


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
            <div style="
                font-size:32px;
                font-weight:bold;
            ">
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
                "الرقم الجامعي أو المعرّف الوظيفي",
                placeholder="أدخل معرّف الحساب"
            )

            password = st.text_input(
                "كلمة المرور",
                type="password",
                placeholder="أدخل كلمة المرور"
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
                        st.error(
                            "بيانات الدخول غير صحيحة"
                        )

        st.caption(
            "AcadLink-AI | Academic Support System | 2026"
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
            "طلباتي"
        ]
    )

    # Chat page

    if page == "المحادثة":

        st.subheader("المحادثة الأكاديمية")

        st.info(
            "يمكنك كتابة استفسارك الأكاديمي "
            "أو إرسال طلب لرئيسة القسم."
        )

        if st.session_state.conversation_id is None:

            st.session_state.conversation_id = (
                db.create_conversation(user_id)
            )

        conversation_id = (
            st.session_state.conversation_id
        )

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

    # Submit request page

    elif page == "إرسال طلب":

        st.subheader("إرسال طلب لرئيسة القسم")

        st.info(
            "اكتب تفاصيل استفسارك الأكاديمي "
            "وسوف تتم مراجعته من قبل المسؤول."
        )

        with st.form("request_form"):

            question = st.text_area(
                "تفاصيل الطلب",
                placeholder="اكتب طلبك هنا...",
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

                    st.warning(
                        "الرجاء كتابة تفاصيل الطلب"
                    )

    # Student requests page

    elif page == "طلباتي":

        st.subheader("متابعة الطلبات")

        requests = db.get_student_requests(user_id)

        new_count = sum(
            r["status"] == "new"
            for r in requests
        )

        review_count = sum(
            r["status"] == "in_review"
            for r in requests
        )

        answered_count = sum(
            r["status"] == "answered"
            for r in requests
        )

        col1, col2, col3 = st.columns(3)

        col1.metric("جديد", new_count)
        col2.metric("قيد المراجعة", review_count)
        col3.metric("تمت الإجابة", answered_count)

        st.divider()

        if not requests:
            st.info("لا توجد طلبات حاليًا")

        for request in requests:

            with st.expander(
                f"طلب رقم {request['request_id']} - "
                f"{STATUSES[request['status']]}"
            ):

                st.markdown("**الاستفسار:**")
                st.write(request["question"])

                st.write(
                    "الحالة:",
                    STATUSES[request["status"]]
                )

                st.caption(
                    "تاريخ الإرسال: "
                    + request["created_at"]
                )

                replies = db.get_request_replies(
                    user_id,
                    request["request_id"]
                )

                if replies:

                    st.markdown("**رد رئيسة القسم:**")

                    for reply in replies:

                        st.success(reply["reply"])

                        st.caption(reply["created_at"])

                else:

                    st.info(
                        "لم يتم الرد على الطلب بعد"
                    )


# Admin dashboard

def admin_page(user):

    admin_id = user["user_id"]

    st.title("لوحة تحكم رئيسة القسم")

    st.caption(
        "إدارة الطلبات ومتابعة إحصائيات النظام"
    )

    stats = db.get_statistics(admin_id)

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "الطلبات الجديدة",
        stats["new"]
    )

    col2.metric(
        "قيد المراجعة",
        stats["in_review"]
    )

    col3.metric(
        "تمت الإجابة",
        stats["answered"]
    )

    col4, col5, col6 = st.columns(3)

    col4.metric(
        "الوثائق",
        stats["documents"]
    )

    col5.metric(
        "المقاطع النصية",
        stats["chunks"]
    )

    col6.metric(
        "فجوات المعرفة",
        stats["knowledge_gaps"]
    )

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
            if STATUSES[request["status"]]
            == selected_status
        ]

    if not requests:
        st.info("لا توجد طلبات ضمن هذه الحالة")

    for request in requests:

        request_id = request["request_id"]

        with st.expander(
            f"طلب رقم {request_id} - "
            f"{request['full_name']} - "
            f"{STATUSES[request['status']]}"
        ):

            st.write(
                "اسم الطالب:",
                request["full_name"]
            )

            st.write(
                "الرقم الجامعي:",
                request["university_id"]
            )

            st.markdown("**الاستفسار:**")

            st.write(request["question"])

            st.write(
                "الحالة:",
                STATUSES[request["status"]]
            )

            st.caption(
                "تاريخ الطلب: "
                + request["created_at"]
            )

            if request["status"] != "answered":

                if st.button(
                    "تحويل إلى قيد المراجعة",
                    key=f"review_{request_id}"
                ):

                    db.update_request_status(
                        admin_id,
                        request_id,
                        "in_review"
                    )

                    st.rerun()

                with st.form(
                    f"reply_{request_id}"
                ):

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

                            st.rerun()

                        else:

                            st.warning(
                                "يرجى كتابة الرد أولًا"
                            )

            else:

                st.success(
                    "تمت الإجابة عن هذا الطلب"
                )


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

        st.session_state.user = None
        st.session_state.conversation_id = None

        st.rerun()

    if user["role"] == "student":

        student_page(user)

    elif user["role"] == "admin":

        admin_page(user)

    else:

        st.error("صلاحية المستخدم غير معروفة")