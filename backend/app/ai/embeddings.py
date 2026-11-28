"""Embeddings and hybrid retrieval for the AI tutor (RAG).

Two real implementations:

* ``OpenAIEmbeddingProvider`` - calls the configured embedding endpoint.
* ``HashingEmbeddingProvider`` - deterministic feature hashing of word and
  character n-grams. This is a genuine lexical vector space (a random projection
  of a bag of n-grams), not a semantic model. It is labelled as such everywhere
  it surfaces, and retrieval additionally uses exact lexical scoring so answers
  are grounded in real lesson text rather than in invented similarity.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

import httpx

from app.ai.base import ProviderError
from app.core.config import settings

TOKEN_RE = re.compile(r"[a-zà-ÿ0-9']+", re.IGNORECASE)
STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
    "is", "are", "was", "were", "be", "been", "being", "of", "to", "in", "on", "at", "for", "with",
    "as", "by", "from", "it", "its", "we", "you", "they", "he", "she", "i", "not", "no", "do",
    "does", "did", "can", "could", "will", "would", "should", "how", "what", "why", "when", "which",
}


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text)]


def content_terms(text: str) -> list[str]:
    return [t for t in tokenize(text) if t not in STOPWORDS and len(t) > 2]


def _bucket(term: str, dimensions: int) -> tuple[int, float]:
    digest = hashlib.blake2b(term.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    index = value % dimensions
    sign = 1.0 if (value >> 63) & 1 else -1.0
    return index, sign


class HashingEmbeddingProvider:
    name = "offline-hash"

    def __init__(self, dimensions: int | None = None) -> None:
        self.dimensions = dimensions or settings.embedding_dimensions

    def available(self) -> bool:
        return True

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = tokenize(text)
        grams: list[str] = []
        for index, token in enumerate(tokens):
            grams.append(token)
            if index + 1 < len(tokens):
                grams.append(f"{token}_{tokens[index + 1]}")
            if len(token) >= 4:
                grams.extend(token[i : i + 3] for i in range(len(token) - 2))
        if not grams:
            return vector
        weight = 1.0 / math.sqrt(len(grams))
        for gram in grams:
            index, sign = _bucket(gram, self.dimensions)
            vector[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vector))
        if norm:
            vector = [v / norm for v in vector]
        return vector


class OpenAIEmbeddingProvider:
    name = "openai"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        name: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openai_api_key
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.model = model or settings.openai_embedding_model
        if name:
            self.name = name
        self.dimensions = 1536 if "3-" in self.model else settings.embedding_dimensions

    def available(self) -> bool:
        return bool(self.api_key)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.available():
            raise ProviderError(f"{self.name} embeddings are not configured", code="unconfigured")
        with httpx.Client(timeout=settings.ai_request_timeout) as client:
            response = client.post(
                f"{self.base_url}/embeddings",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "input": texts},
            )
        if response.status_code >= 400:
            raise ProviderError(f"embedding request failed: {response.status_code}", code="upstream_error")
        body = response.json()
        return [item["embedding"] for item in body["data"]]


class OpenCodeEmbeddingProvider(OpenAIEmbeddingProvider):
    """OpenCode Go embeddings (OpenAI-shaped, different host)."""

    name = "opencode"

    def __init__(self) -> None:
        super().__init__(
            api_key=settings.opencode_api_key,
            base_url=settings.opencode_embedding_base_url,
            model=settings.opencode_embedding_model,
            name="opencode",
        )


def get_embedding_provider():
    """Prefer a real semantic model; fall back to the documented lexical hasher.

    Chunk rows record which provider produced them, and retrieval filters on that
    name, so switching providers never mixes incompatible vector spaces.
    """
    opencode = OpenCodeEmbeddingProvider()
    if opencode.available():
        return opencode
    openai = OpenAIEmbeddingProvider()
    if openai.available():
        return openai
    return HashingEmbeddingProvider()


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    size = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(size))
    na = math.sqrt(sum(v * v for v in a[:size]))
    nb = math.sqrt(sum(v * v for v in b[:size]))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def lexical_score(query: str, text: str) -> float:
    """Fraction of query content terms present in the text, plus a phrase bonus."""
    q_terms = content_terms(query)
    if not q_terms:
        return 0.0
    text_terms = set(content_terms(text))
    hits = sum(1 for term in q_terms if term in text_terms)
    base = hits / len(q_terms)
    phrase_bonus = 0.15 if query.strip().lower() in text.lower() else 0.0
    return min(1.0, base + phrase_bonus)


@dataclass
class RetrievedChunk:
    lesson_id: str
    lesson_title: str
    block_key: str | None
    text: str
    score: float
    vector_score: float
    lexical: float


def hybrid_rank(
    query: str,
    query_vector: list[float],
    chunks: list[dict],
    *,
    top_k: int = 6,
    min_score: float = 0.05,
) -> list[RetrievedChunk]:
    results: list[RetrievedChunk] = []
    for chunk in chunks:
        vec = cosine(query_vector, chunk.get("embedding") or [])
        lex = lexical_score(query, chunk["text"])
        score = 0.55 * lex + 0.45 * max(vec, 0.0)
        if score >= min_score:
            results.append(
                RetrievedChunk(
                    lesson_id=str(chunk["lesson_id"]),
                    lesson_title=chunk.get("lesson_title", ""),
                    block_key=chunk.get("block_key"),
                    text=chunk["text"],
                    score=score,
                    vector_score=vec,
                    lexical=lex,
                )
            )
    results.sort(key=lambda r: r.score, reverse=True)
    return results[:top_k]
