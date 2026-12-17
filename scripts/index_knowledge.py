import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from opsdesk.config import load_local_env
from opsdesk.vector_knowledge import GeminiEmbedder, sync_policy_chunks


def main() -> None:
    load_local_env(ROOT / ".env")
    parser = argparse.ArgumentParser(
        description="Embed approved policy paragraphs and synchronize the pgvector index."
    )
    parser.add_argument(
        "--apply-schema",
        action="store_true",
        help="Apply migrations/001_policy_vectors.sql before indexing.",
    )
    args = parser.parse_args()

    database_url = os.getenv("DATABASE_URL")
    api_key = os.getenv("GEMINI_API_KEY")
    if not database_url:
        raise SystemExit("Set DATABASE_URL before indexing policy documents.")
    if not api_key:
        raise SystemExit("Set GEMINI_API_KEY before generating embeddings.")

    if args.apply_schema:
        migration_url = os.getenv("DATABASE_URL_UNPOOLED") or database_url
        import psycopg

        migration = ROOT / "migrations" / "001_policy_vectors.sql"
        with psycopg.connect(migration_url) as connection:
            connection.execute(migration.read_text(encoding="utf-8"))
        print(f"Applied {migration.name}.")

    from google import genai

    embedder = GeminiEmbedder(genai.Client(api_key=api_key))
    result = sync_policy_chunks(
        Path(os.getenv("OPSDESK_KNOWLEDGE_PATH", ROOT / "data" / "knowledge")),
        database_url,
        embedder,
    )
    print(
        "Policy index synchronized: "
        f"{result['embedded']} embedded, {result['unchanged']} unchanged, "
        f"{result['removed']} removed."
    )


if __name__ == "__main__":
    main()
