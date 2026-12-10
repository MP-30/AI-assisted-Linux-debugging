import os
from functools import lru_cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastembed import TextEmbedding

load_dotenv()
RUNBOOKS_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"


def connect():
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=os.getenv("PGPORT", "5433"),
        dbname=os.getenv("PGDATABASE", "linux_debug"),
        user=os.getenv("PGUSER", "assistant"),
        password=os.getenv("PGPASSWORD", "assistant"),
        connect_timeout=3,
    )


@lru_cache(maxsize=1)
def embedding_model():
    return TextEmbedding(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        cache_dir=str(Path.home() / ".cache" / "fastembed"),
        threads=2,
    )


def search_runbooks(query):
    with connect() as db:
        if not db.execute("SELECT EXISTS (SELECT FROM linux_runbooks)").fetchone()[0]:
            return []
        vector = next(embedding_model().embed([query])).tolist()
        rows = db.execute(
            "SELECT document FROM linux_runbooks ORDER BY embedding <=> %s::vector, filename LIMIT 2",
            (str(vector),),
        )
        return [row[0] for row in rows]
