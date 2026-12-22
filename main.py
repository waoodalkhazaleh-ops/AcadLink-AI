import sys
import secrets
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent  # main.py at the repo root

sys.path.insert(0, str(ROOT / "database"))

import db_manager as db

sys.path.insert(0, str(ROOT))
from integration.engine import ask as ask_engine


app = FastAPI(
    title="AcadLink-AI API",
    description="Academic Secretary Backend",
    version="1.0.0"
)


# Authentication sessions

security = HTTPBearer(auto_error=False)

sessions = {}

SESSION_DURATION = 3600


# Request models

class LoginData(BaseModel):
    university_id: str
    password: str


class QuestionData(BaseModel):
    question: str = Field(min_length=1, max_length=10000)


class ReplyData(BaseModel):
    reply: str = Field(min_length=1, max_length=10000)


class StatusData(BaseModel):
    status: str


class DocumentData(BaseModel):
    title: str
    category: str = ""
    source_url: str = ""
    content: str


class AnnouncementData(BaseModel):
    title: str
    content: str
    is_active: bool = True


# Authentication and authorization

def current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    token = credentials.credentials

    session = sessions.get(token)

    if not session:

        raise HTTPException(
            status_code=401,
            detail="Invalid session"
        )

    if session["expires_at"] <= time.time():

        sessions.pop(token, None)

        raise HTTPException(
            status_code=401,
            detail="Session expired"
        )

    with db.get_connection() as conn:

        user = conn.execute("""
            SELECT user_id, university_id,
                   full_name, role
            FROM users
            WHERE user_id = ?
        """, (session["user_id"],)).fetchone()

    if not user:

        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return dict(user)


def admin_user(user=Depends(current_user)):

    if user["role"] != "admin":

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    return user


def student_user(user=Depends(current_user)):

    if user["role"] != "student":

        raise HTTPException(
            status_code=403,
            detail="Student access required"
        )

    return user


def execute(function, *args):

    try:

        return function(*args)

    except PermissionError:

        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


# Health check

@app.get("/")
def home():

    return {
        "project": "AcadLink-AI",
        "status": "running"
    }


@app.get("/health")
def health():

    with db.get_connection() as conn:

        conn.execute("SELECT 1")

    return {
        "backend": "online",
        "database": "connected"
    }


# Authentication API

@app.post("/auth/login")
def login(data: LoginData):

    user = db.login(
        data.university_id.strip(),
        data.password
    )

    if not user:

        raise HTTPException(
            status_code=401,
            detail="Invalid login credentials"
        )

    now = time.time()

    for old_token, session in list(sessions.items()):

        if session["expires_at"] <= now:

            sessions.pop(old_token, None)

    token = secrets.token_urlsafe(32)

    sessions[token] = {
        "user_id": user["user_id"],
        "expires_at": now + SESSION_DURATION
    }

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": SESSION_DURATION,
        "user": user
    }


@app.get("/auth/me")
def profile(user=Depends(current_user)):

    return user


@app.post("/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user=Depends(current_user)
):

    sessions.pop(credentials.credentials, None)

    return {"message": "Logged out"}


# Conversation API

@app.post("/conversations")
def create_conversation(
    user=Depends(student_user)
):

    conversation_id = execute(
        db.create_conversation,
        user["user_id"]
    )

    return {
        "conversation_id": conversation_id
    }


@app.get("/conversations/{conversation_id}/messages")
def get_messages(
    conversation_id: int,
    user=Depends(student_user)
):

    return execute(
        db.get_messages,
        user["user_id"],
        conversation_id
    )


@app.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    data: QuestionData,
    user=Depends(student_user)
):

    question = data.question.strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty"
        )

    execute(
        db.save_message,
        user["user_id"],
        conversation_id,
        "student",
        question
    )

    # NLP + BM25 + Agent (integration/engine.py)

    result = ask_engine(user["user_id"], question)
    answer = result["answer"]

    execute(
        db.save_message,
        user["user_id"],
        conversation_id,
        "assistant",
        answer
    )

    return {
        "conversation_id": conversation_id,
        "answer": answer,
        "ai_connected": True,
        "escalated": result["escalated"],
        "request_id": result["request_id"]
    }


# Student requests API

@app.post("/requests")
def create_request(
    data: QuestionData,
    user=Depends(student_user)
):

    question = data.question.strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty"
        )

    request_id = execute(
        db.create_request,
        user["user_id"],
        question
    )

    return {
        "request_id": request_id,
        "status": "new"
    }


@app.get("/requests")
def get_my_requests(
    user=Depends(student_user)
):

    return execute(
        db.get_student_requests,
        user["user_id"]
    )


@app.get("/requests/{request_id}/replies")
def get_replies(
    request_id: int,
    user=Depends(student_user)
):

    return execute(
        db.get_request_replies,
        user["user_id"],
        request_id
    )


# Administrator requests API

@app.get("/admin/requests")
def get_all_requests(
    user=Depends(admin_user)
):

    return execute(
        db.get_all_requests,
        user["user_id"]
    )


@app.patch("/admin/requests/{request_id}/status")
def update_status(
    request_id: int,
    data: StatusData,
    user=Depends(admin_user)
):

    with db.get_connection() as conn:

        request = conn.execute("""
            SELECT status FROM requests
            WHERE request_id = ?
        """, (request_id,)).fetchone()

    if not request:

        raise HTTPException(
            status_code=404,
            detail="Request not found"
        )

    if request["status"] == "answered":

        raise HTTPException(
            status_code=409,
            detail="Request already answered"
        )

    execute(
        db.update_request_status,
        user["user_id"],
        request_id,
        data.status
    )

    return {
        "request_id": request_id,
        "status": data.status
    }


@app.post("/admin/requests/{request_id}/reply")
def reply_to_request(
    request_id: int,
    data: ReplyData,
    user=Depends(admin_user)
):

    with db.get_connection() as conn:

        request = conn.execute("""
            SELECT status FROM requests
            WHERE request_id = ?
        """, (request_id,)).fetchone()

    if not request:

        raise HTTPException(
            status_code=404,
            detail="Request not found"
        )

    if request["status"] == "answered":

        raise HTTPException(
            status_code=409,
            detail="Request already answered"
        )

    execute(
        db.reply_to_request,
        user["user_id"],
        request_id,
        data.reply
    )

    return {
        "request_id": request_id,
        "status": "answered"
    }


# Documents API

@app.get("/admin/documents")
def get_documents(
    user=Depends(admin_user)
):

    return execute(
        db.get_documents,
        user["user_id"]
    )


@app.post("/admin/documents")
def add_document(
    data: DocumentData,
    user=Depends(admin_user)
):

    doc_uid = execute(
        db.add_document,
        user["user_id"],
        data.title,
        data.category,
        data.source_url,
        data.content
    )

    return {
        "doc_uid": doc_uid,
        "version": 1,
        "reindex_status": "pending"
    }


@app.put("/admin/documents/{doc_uid}")
def update_document(
    doc_uid: str,
    data: DocumentData,
    user=Depends(admin_user)
):

    version = execute(
        db.update_document,
        user["user_id"],
        doc_uid,
        data.title,
        data.category,
        data.source_url,
        data.content
    )

    return {
        "doc_uid": doc_uid,
        "version": version,
        "reindex_status": "pending"
    }


@app.get("/admin/documents/{doc_uid}/versions")
def document_versions(
    doc_uid: str,
    user=Depends(admin_user)
):

    return execute(
        db.get_document_versions,
        user["user_id"],
        doc_uid
    )


# Announcements API

@app.get("/announcements")
def get_announcements(
    user=Depends(current_user)
):

    return execute(
        db.get_announcements,
        user["user_id"]
    )


@app.post("/admin/announcements")
def add_announcement(
    data: AnnouncementData,
    user=Depends(admin_user)
):

    announcement_id = execute(
        db.add_announcement,
        user["user_id"],
        data.title,
        data.content
    )

    if not data.is_active:

        execute(
            db.update_announcement,
            user["user_id"],
            announcement_id,
            data.title,
            data.content,
            False
        )

    return {
        "announcement_id": announcement_id
    }


@app.put("/admin/announcements/{announcement_id}")
def update_announcement(
    announcement_id: int,
    data: AnnouncementData,
    user=Depends(admin_user)
):

    execute(
        db.update_announcement,
        user["user_id"],
        announcement_id,
        data.title,
        data.content,
        data.is_active
    )

    return {
        "message": "Announcement updated"
    }


# Dashboard statistics API

@app.get("/admin/statistics")
def statistics(
    user=Depends(admin_user)
):

    return execute(
        db.get_statistics,
        user["user_id"]
    )


# Re-indexing API

@app.get("/admin/reindex")
def reindex_jobs(
    user=Depends(admin_user)
):

    return execute(
        db.get_reindex_jobs,
        user["user_id"]
    )
