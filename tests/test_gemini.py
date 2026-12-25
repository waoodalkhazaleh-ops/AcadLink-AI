"""شكل الطلب والرد مع Gemini، بلا اتصال حقيقي."""
import json

import pytest
import requests

from llm import gemini
from llm.gemini import Gemini, ModelError


class Reply:
    def __init__(self, status, payload=None):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload


def payload(obj):
    return {"candidates": [{"content": {"parts": [{"text": "تفكير", "thought": True}, {"text": json.dumps(obj)}]}}]}


@pytest.fixture
def calls(monkeypatch):
    log, queue = [], []

    def post(url, **kw):
        log.append((url, kw))
        out = queue.pop(0)
        if isinstance(out, Exception):
            raise out
        return out
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    return log, queue


def test_request_shape_and_parsing(calls):
    log, queue = calls
    queue.append(Reply(200, payload({"status": "answered"})))
    assert Gemini("KEY", "m").json("sys", "user", {"type": "OBJECT"}) == {"status": "answered"}
    url, kw = log[0]
    assert url.endswith("/models/m:generateContent") and "KEY" not in url
    assert kw["headers"]["x-goog-api-key"] == "KEY"


def test_retries_busy_server_once(calls):
    log, queue = calls
    queue += [Reply(429), Reply(200, payload({"a": 1}))]
    assert Gemini("K", "m").json("s", "u", {}) == {"a": 1} and len(log) == 2


@pytest.mark.parametrize("bad", [[Reply(401)], [Reply(503), Reply(503)], [requests.Timeout(), requests.Timeout()],
                                 [Reply(200, {"candidates": []})] * 2])
def test_failures_become_model_error(calls, bad):
    calls[1].extend(bad)
    with pytest.raises(ModelError):
        Gemini("K", "m").json("s", "u", {})
