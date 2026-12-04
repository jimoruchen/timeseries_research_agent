"""Lightweight BM25 keyword index over paper chunks (in-memory, MVP)."""

import re
import threading

import jieba
from rank_bm25 import BM25Okapi

_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = _TOKEN_RE.findall(lowered)
    tokens.extend(t.strip() for t in jieba.cut(lowered) if t.strip())
    return tokens


class BM25Index:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._bm25: BM25Okapi | None = None
        self._docs: list[dict] = []

    @property
    def ready(self) -> bool:
        return self._bm25 is not None

    def build(self, docs: list[dict]) -> None:
        with self._lock:
            self._docs = docs
            corpus = [tokenize(d.get("text", "")) for d in docs]
            self._bm25 = BM25Okapi(corpus) if corpus else None

    def search(self, query: str, top_k: int) -> list[dict]:
        with self._lock:
            if self._bm25 is None or not self._docs:
                return []
            scores = self._bm25.get_scores(tokenize(query))
            ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
            return [
                {**self._docs[i], "score": float(scores[i])}
                for i in ranked
                if scores[i] > 0
            ]


_index = BM25Index()


def get_bm25_index() -> BM25Index:
    return _index
