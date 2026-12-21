"""Keyword-overlap retrieval over a small FAQ knowledge base.

This is deliberately simple and deterministic so the demo needs no model or key.
Swap `KnowledgeBase.search` for an embedding retriever in a real deployment.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .text import stem, stems


@dataclass(frozen=True)
class Article:
    id: str
    question: str
    answer: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class Hit:
    article: Article
    score: float  # 0..1, share of the query's terms covered by the article


class KnowledgeBase:
    def __init__(self, articles: list[Article]):
        self.articles = articles
        self._index = {a.id: stems(a.question) | {stem(t) for t in a.tags} for a in articles}

    @classmethod
    def from_json(cls, path: str | Path) -> "KnowledgeBase":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls([Article(r["id"], r["question"], r["answer"], tuple(r["tags"])) for r in raw])

    def search(self, query: str, k: int = 3) -> list[Hit]:
        q = stems(query)
        if not q:
            return []
        hits = []
        for a in self.articles:
            overlap = len(q & self._index[a.id])
            if overlap:
                hits.append(Hit(a, overlap / len(q)))
        hits.sort(key=lambda h: (-h.score, h.article.id))
        return hits[:k]
