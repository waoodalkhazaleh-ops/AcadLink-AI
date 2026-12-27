import os
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.store import Store  # noqa: E402
from llm.gemini import ModelError  # noqa: E402
from retrieval.search import Searcher  # noqa: E402

TODAY = dt.date(2026, 12, 25)


class FakeModel:
    """بديل Gemini في الاختبارات: يرجّع ردوداً جاهزة بالترتيب، ويسجّل ما وصله."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def json(self, system, user, schema):
        self.sent.append(user)
        out = self.replies.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def understood(query, intent="academic", broader="صياغة أوسع", category="none"):
    return {"intent": intent, "search_query": query, "broader_query": broader, "category": category}


INSUFFICIENT = {"status": "insufficient", "answer": ""}
DOWN = ModelError("HTTP 503")


@pytest.fixture(scope="session")
def searcher():
    return Searcher(today=TODAY)


@pytest.fixture
def store(tmp_path):
    # TEST_DATABASE_URL=postgresql://... بيشغّل نفس الاختبارات على Postgres (قاعدة فاضية لكل اختبار)
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        import psycopg
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute("DROP TABLE IF EXISTS kb_files, avatars, data_runs, settings, note_files, notes, replies, messages, requests, users CASCADE")
        s = Store(url=url)
    else:
        s = Store(tmp_path / "test.db")
    s.mariam = s.add_user("mariam", "مريم التجريبية", "secret-1")
    s.hala = s.add_user("hala", "هالة التجريبية", "secret-2")
    s.chair = s.add_user("chair", "رئيسة القسم", "secret-3", "chair")
    yield s
    s.backend.close()
