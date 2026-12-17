from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Callable, ContextManager, Protocol

from .knowledge import KbHit, load_policy_chunks

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
TABLE_NAME = "opsdesk_policy_chunks"


class Embedder(Protocol):
    def embed_many(self, texts: list[str], task_type: str) -> list[list[float]]:
        ...


class GeminiEmbedder:
    def __init__(self, client: Any, model: str = EMBEDDING_MODEL):
        self.client = client
        self.model = model

    def embed_many(self, texts: list[str], task_type: str) -> list[list[float]]:
        if not texts:
            return []

        from google.genai import types

        response = self.client.models.embed_content(
            model=self.model,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIMENSIONS,
            ),
        )
        embeddings = response.embeddings or []
        if len(embeddings) != len(texts):
            raise RuntimeError(
                f"Embedding service returned {len(embeddings)} vectors for {len(texts)} inputs."
            )

        vectors = []
        for index, embedding in enumerate(embeddings):
            values = list(embedding.values or [])
            if len(values) != EMBEDDING_DIMENSIONS:
                raise ValueError(
                    f"Embedding {index} has {len(values)} dimensions; "
                    f"expected {EMBEDDING_DIMENSIONS}."
                )
            vectors.append([float(value) for value in values])
        return vectors


def _document_input(source: str, text: str) -> str:
    title = source.removesuffix(".txt").replace("_", " ")
    return f"Policy: {title}\n{text}"


def _content_hash(source: str, text: str, model: str) -> str:
    value = f"{model}\n{_document_input(source, text)}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _vector_literal(vector: list[float]) -> str:
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Embedding has {len(vector)} dimensions; expected {EMBEDDING_DIMENSIONS}."
        )
    values = [float(value) for value in vector]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Embedding contains a non-finite value.")
    return "[" + ",".join(str(value) for value in values) + "]"


def _connect(database_url: str):
    import psycopg

    return psycopg.connect(database_url)


class PgVectorKnowledgeBase:
    """Read-only semantic search over policy chunks stored in pgvector."""

    def __init__(
        self,
        database_url: str,
        embedder: Embedder,
        connect: Callable[[str], ContextManager[Any]] = _connect,
    ):
        self.database_url = database_url
        self.embedder = embedder
        self.connect = connect

    def search(self, query: str, top_k: int = 3) -> list[KbHit]:
        if not query.strip() or top_k < 1:
            return []
        vectors = self.embedder.embed_many([query], "RETRIEVAL_QUERY")
        if len(vectors) != 1:
            raise RuntimeError(
                f"Embedding service returned {len(vectors)} vectors for one query."
            )
        query_vector = _vector_literal(vectors[0])
        with self.connect(self.database_url) as connection:
            rows = connection.execute(
                f"""
                SELECT source, content, 1 - (embedding <=> %s::vector) AS similarity
                FROM {TABLE_NAME}
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (query_vector, query_vector, top_k),
            ).fetchall()
        return [
            KbHit(source=source, text=text, score=float(similarity))
            for source, text, similarity in rows
        ]


def sync_policy_chunks(
    folder: str | Path,
    database_url: str,
    embedder: Embedder,
    connect: Callable[[str], ContextManager[Any]] = _connect,
) -> dict[str, int]:
    """Embed changed policy paragraphs and remove chunks no longer in the source files."""
    chunks = load_policy_chunks(folder)
    if not chunks:
        raise ValueError(f"No policy paragraphs found in {folder}. Refusing to empty the index.")

    desired: dict[tuple[str, int], tuple[str, str]] = {}
    model = getattr(embedder, "model", EMBEDDING_MODEL)
    next_index: dict[str, int] = {}
    for source, text in chunks:
        index = next_index.get(source, 0)
        desired[(source, index)] = (text, _content_hash(source, text, model))
        next_index[source] = index + 1

    with connect(database_url) as connection:
        rows = connection.execute(
            f"SELECT source, chunk_index, content_hash FROM {TABLE_NAME}"
        ).fetchall()
    existing = {(source, index): content_hash for source, index, content_hash in rows}

    changed = [
        (source, index, text, content_hash)
        for (source, index), (text, content_hash) in desired.items()
        if existing.get((source, index)) != content_hash
    ]
    vectors = []
    for start in range(0, len(changed), 16):
        batch = changed[start : start + 16]
        batch_vectors = embedder.embed_many(
            [_document_input(source, text) for source, _, text, _ in batch],
            "RETRIEVAL_DOCUMENT",
        )
        if len(batch_vectors) != len(batch):
            raise RuntimeError(
                f"Embedding service returned {len(batch_vectors)} vectors for {len(batch)} policy chunks."
            )
        vectors.extend(batch_vectors)

    stale = sorted(existing.keys() - desired.keys())
    with connect(database_url) as connection:
        for (source, index, text, content_hash), vector in zip(changed, vectors):
            connection.execute(
                f"""
                INSERT INTO {TABLE_NAME} (source, chunk_index, content, content_hash, embedding)
                VALUES (%s, %s, %s, %s, %s::vector)
                ON CONFLICT (source, chunk_index) DO UPDATE SET
                    content = EXCLUDED.content,
                    content_hash = EXCLUDED.content_hash,
                    embedding = EXCLUDED.embedding,
                    updated_at = now()
                """,
                (source, index, text, content_hash, _vector_literal(vector)),
            )
        for source, index in stale:
            connection.execute(
                f"DELETE FROM {TABLE_NAME} WHERE source = %s AND chunk_index = %s",
                (source, index),
            )

    return {"embedded": len(changed), "removed": len(stale), "unchanged": len(desired) - len(changed)}
