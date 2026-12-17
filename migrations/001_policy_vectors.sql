CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS opsdesk_policy_chunks (
    source text NOT NULL,
    chunk_index integer NOT NULL,
    content text NOT NULL,
    content_hash text NOT NULL,
    embedding vector(768) NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source, chunk_index)
);

CREATE INDEX IF NOT EXISTS opsdesk_policy_chunks_embedding_hnsw
    ON opsdesk_policy_chunks USING hnsw (embedding vector_cosine_ops);
