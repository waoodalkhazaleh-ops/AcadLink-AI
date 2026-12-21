"""Interfaces the agent depends on.

Each teammate's component only has to provide one method with the
signature below; the agent does not care how it is implemented.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .schemas import GeneratedAnswer, QueryAnalysis, RetrievedChunk


@runtime_checkable
class QueryAnalyzer(Protocol):
    """Part 1: Query Understanding & NLP."""

    def analyze(self, text: str) -> QueryAnalysis: ...


@runtime_checkable
class Retriever(Protocol):
    """Part 2: BM25 retrieval over preprocessing/output/chunks.jsonl.

    `filters` may contain {"category": "..."}; a retriever that does not
    support filtering may ignore it.
    """

    def search(self, query: str, top_k: int = 5,
               filters: dict | None = None) -> list[RetrievedChunk]: ...


@runtime_checkable
class AnswerGenerator(Protocol):
    """Part 3: RAG answer generation.

    Must answer only from `chunks`, return the chunk_ids it used in
    `citations`, and set `abstained=True` when the chunks do not answer
    the question.
    """

    def generate(self, question: str,
                 chunks: list[RetrievedChunk]) -> GeneratedAnswer: ...
