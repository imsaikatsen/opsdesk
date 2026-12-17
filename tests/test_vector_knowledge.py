from opsdesk.vector_knowledge import (
    EMBEDDING_DIMENSIONS,
    GeminiEmbedder,
    PgVectorKnowledgeBase,
    _vector_literal,
    sync_policy_chunks,
)


class FakeEmbedder:
    def embed_many(self, texts, task_type):
        self.texts = texts
        self.task_type = task_type
        return [[0.25] * EMBEDDING_DIMENSIONS for _ in texts]


class FakeEmbeddingClient:
    def __init__(self):
        self.models = self
        self.config = None

    def embed_content(self, **kwargs):
        self.config = kwargs["config"]
        return type(
            "Response",
            (),
            {"embeddings": [type("Embedding", (), {"values": [0.1] * 768})()]},
        )()


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows
        self.query = None
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        del args
        return False

    def execute(self, query, params):
        self.query = query
        self.params = params
        return self

    def fetchall(self):
        return self.rows


class MemoryConnection:
    def __init__(self, state):
        self.state = state
        self.rows = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        del args
        return False

    def execute(self, query, params=None):
        normalized_query = query.strip()
        if normalized_query.startswith("SELECT source, chunk_index, content_hash"):
            self.rows = [
                (source, index, content_hash)
                for (source, index), (content_hash, _) in self.state.items()
            ]
        elif normalized_query.startswith("INSERT INTO"):
            source, index, content, content_hash, _ = params
            self.state[(source, index)] = (content_hash, content)
        elif normalized_query.startswith("DELETE FROM"):
            self.state.pop((params[0], params[1]), None)
        return self

    def fetchall(self):
        return self.rows


def test_pgvector_search_embeds_query_and_returns_cosine_similarity():
    embedder = FakeEmbedder()
    connection = FakeConnection([("refund_policy.txt", "Refunds within 30 days.", 0.87)])
    knowledge = PgVectorKnowledgeBase("postgresql://test", embedder, lambda _: connection)

    hits = knowledge.search("Can I get a refund?", top_k=2)

    assert embedder.texts == ["Can I get a refund?"]
    assert embedder.task_type == "RETRIEVAL_QUERY"
    assert hits[0].source == "refund_policy.txt"
    assert hits[0].score == 0.87
    assert "<=>" in connection.query
    assert connection.params[1:] == (connection.params[0], 2)


def test_vector_literal_rejects_mismatched_embedding_dimensions():
    try:
        _vector_literal([0.1])
    except ValueError as exc:
        assert "expected 768" in str(exc)
    else:
        raise AssertionError("Expected a dimension validation error.")


def test_gemini_embedder_uses_retrieval_task_and_schema_dimensions():
    client = FakeEmbeddingClient()
    embedder = GeminiEmbedder(client)

    vectors = embedder.embed_many(["policy text"], "RETRIEVAL_DOCUMENT")

    assert len(vectors[0]) == EMBEDDING_DIMENSIONS
    assert client.config.task_type == "RETRIEVAL_DOCUMENT"
    assert client.config.output_dimensionality == EMBEDDING_DIMENSIONS


def test_index_sync_only_reembeds_changed_policy_chunks(tmp_path):
    policy_path = tmp_path / "refund_policy.txt"
    policy_path.write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")
    state = {}
    embedder = FakeEmbedder()
    connect = lambda _: MemoryConnection(state)

    first = sync_policy_chunks(tmp_path, "postgresql://test", embedder, connect)
    second = sync_policy_chunks(tmp_path, "postgresql://test", embedder, connect)
    policy_path.write_text("Updated paragraph.", encoding="utf-8")
    third = sync_policy_chunks(tmp_path, "postgresql://test", embedder, connect)

    assert first == {"embedded": 2, "removed": 0, "unchanged": 0}
    assert second == {"embedded": 0, "removed": 0, "unchanged": 2}
    assert third == {"embedded": 1, "removed": 1, "unchanged": 0}
