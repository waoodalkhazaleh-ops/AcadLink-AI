"""الأشكال المتفق عليها بين أجزاء النظام (مرجع الفريق، صفحتا 20 و21).

كل جزء يستلم ويسلّم هذه الأشكال فقط، فيمكن تبديل أي جزء دون لمس غيره.
الأمثلة الجاهزة في shared/examples/.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

TERM_ALL = "all"       # وثيقة لا ترتبط بفصل محدد (تعليمات، نماذج)


@dataclass
class Chunk:
    """مقطع واحد. من البيانات (وعود) إلى الجميع."""
    chunk_id: str
    text: str
    title: str
    category: str
    term: str                         # مثل 2026-2027-S2، أو TERM_ALL
    source_url: str | None
    collected_at: str | None
    reviewed: bool
    starts_on: str | None = None      # لأحداث التقويم فقط
    ends_on: str | None = None
    score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


Intent = Literal["academic", "greeting", "out_of_scope", "personal"]


@dataclass
class Understanding:
    """مخرج وكيل الفهم (مريم)."""
    intent: Intent
    search_query: str                 # صياغة البحث
    broader_query: str = ""           # صياغة أوسع للمحاولة الثانية
    category: str | None = None
    reply: str = ""                   # الرد المباشر للتحية وخارج النطاق
    owner: str = "unknown"            # الجهة المسؤولة إذا لم نجد الجواب (agent/routing.py)
    parts: list[str] = field(default_factory=list)      # السؤال المركّب مقسوماً، كل جزء يُبحث وحده


@dataclass
class Answer:
    """مخرج وكيل الجواب (هالة)."""
    status: Literal["answered", "insufficient", "error"]
    answer: str = ""
    used_chunks: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class Verdict:
    """مخرج التحقق (هالة)."""
    accepted: bool
    reasons: list[str] = field(default_factory=list)


@dataclass
class Result:
    """النتيجة النهائية. من المنسّق (مريم) إلى الواجهة (شهد)."""
    action: Literal["answer", "escalate", "offer", "reply", "error"]   # offer: نقترح التحويل والطالب يقرر
    message: str
    sources: list[dict] = field(default_factory=list)      # [{"title", "url", "excerpt"}]
    request_id: int | None = None
    steps: list[dict] = field(default_factory=list)        # خط سير السؤال، للشرح والتشخيص

    def to_dict(self) -> dict:
        return asdict(self)
