"""In-house BM25 keyword search over a knowledge base's chunks.

BM25 is computed over the current chunk corpus at query time. Implemented directly
(no extra dependency) so behaviour is transparent and testable. Standard Okapi
BM25 with the usual k1/b parameters.
"""

from __future__ import annotations

import math
import re
import uuid
from collections import Counter

from app.models.document_chunk import DocumentChunk

_WORD_RE = re.compile(r"[a-z0-9]+")
_K1 = 1.5
_B = 0.75


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def bm25_search(
    query: str, corpus: list[DocumentChunk], top_k: int
) -> list[tuple[uuid.UUID, float]]:
    """Return top_k (chunk_id, bm25_score) for the query over the corpus."""
    if not corpus:
        return []
    query_terms = _tokenize(query)
    if not query_terms:
        return []

    docs_tokens = [_tokenize(c.content) for c in corpus]
    doc_lengths = [len(t) for t in docs_tokens]
    avg_len = (sum(doc_lengths) / len(doc_lengths)) or 1.0
    n_docs = len(corpus)

    # Document frequency per term.
    df: Counter[str] = Counter()
    for tokens in docs_tokens:
        for term in set(tokens):
            df[term] += 1

    scores: list[tuple[uuid.UUID, float]] = []
    for chunk, tokens, length in zip(corpus, docs_tokens, doc_lengths, strict=True):
        tf = Counter(tokens)
        score = 0.0
        for term in query_terms:
            if term not in tf:
                continue
            idf = math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            denom = freq + _K1 * (1 - _B + _B * length / avg_len)
            score += idf * (freq * (_K1 + 1)) / denom
        if score > 0:
            scores.append((chunk.id, score))

    scores.sort(key=lambda t: t[1], reverse=True)
    return scores[:top_k]
