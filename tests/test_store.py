import sqlite3

import pytest


def test_passwords_are_hashed_and_login_works(store):
    assert store.login("MARIAM", "secret-1")["role"] == "student"
    assert store.login("mariam", "wrong") is None and store.login("nobody", "x") is None
    raw = sqlite3.connect(store.path).execute("SELECT password_hash FROM users").fetchall()
    assert all("secret" not in h[0] for h in raw)


def test_student_sees_only_own_messages_and_requests(store):
    store.add_message(store.mariam, "student", "سري")
    store.add_request(store.mariam, "سؤال", "insufficient")
    assert store.messages(store.hala) == [] and store.student_requests(store.hala) == []


def test_private_reply_never_becomes_public(store):
    rid = store.add_request(store.mariam, "حالتي", "personal")
    store.reply(rid, "رد خاص", public=False)
    assert store.saved_replies() == [] and store.student_requests(store.mariam)[0]["reply"] == "رد خاص"


def test_private_reply_leaves_linked_students_waiting(store):
    first = store.add_request(store.mariam, "س", "insufficient")
    linked = store.add_request(store.hala, "س", "insufficient", first)
    store.reply(first, "لك فقط", public=False)
    assert [q["id"] for q in store.queue()] == [linked]


def test_reply_twice_is_refused_and_public_needs_expiry(store):
    rid = store.add_request(store.mariam, "س", "insufficient")
    with pytest.raises(sqlite3.IntegrityError):
        store.reply(rid, "عام بلا تاريخ", public=True)
    store.reply(rid, "رد", public=False)
    with pytest.raises(LookupError):
        store.reply(rid, "رد ثان", public=False)


def test_unseen_counter(store):
    rid = store.add_request(store.mariam, "س", "insufficient")
    store.reply(rid, "رد", public=False)
    assert store.unseen_replies(store.mariam) == 1
    store.mark_seen(store.mariam)
    assert store.unseen_replies(store.mariam) == 0


def test_retired_reply_still_reaches_its_owner(store):
    rid = store.add_request(store.mariam, "س", "insufficient")
    store.reply(rid, "رد عام", public=True, expires_on="2027-06-01")
    store.retire_reply(store.saved_replies()[0]["id"])
    assert store.saved_replies() == [] and store.student_requests(store.mariam)[0]["reply"] == "رد عام"
