"""File-fingerprint caches.

Every expensive or tool-dependent result (PDF text-layer metrics, extracted text, OCR)
is stored together with the SHA-256 of the source file. On the next run, an unchanged
file is served from the cache, so the pipeline needs NO external tools (Poppler,
Tesseract, LibreOffice) unless a document was added or modified.
"""
import hashlib
import json
from pathlib import Path

from . import config


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class JsonCache:
    """A small {key: value} store kept in one JSON file under interim/."""

    def __init__(self, name: str):
        self.path = config.INTERIM_DIR / name
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def get(self, key):
        return self.data.get(key)

    def put(self, key, value):
        self.data[key] = value

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
