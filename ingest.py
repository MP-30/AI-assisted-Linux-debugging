import sys

import psycopg

from lda.runbooks import RUNBOOKS_DIR, connect, embedding_model


def ingest_runbooks():
    """Synchronize the runbook collection with the Markdown files on disk."""
    if not RUNBOOKS_DIR.is_dir():
        raise FileNotFoundError(f"Runbook directory not found: {RUNBOOKS_DIR}")

    documents = {}
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if text:
            documents[path.name] = text

    with connect() as db:
        # Serialize synchronization even when two ingesters initialize a fresh database.
        db.execute("SELECT pg_advisory_xact_lock(64783112)")
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        db.execute("""
            CREATE TABLE IF NOT EXISTS linux_runbooks (
                filename text PRIMARY KEY,
                document text NOT NULL,
                embedding vector(384) NOT NULL
            )
        """)
        if documents:
            vectors = embedding_model().embed(list(documents.values()))
            for (filename, document), vector in zip(
                documents.items(), vectors, strict=True
            ):
                db.execute(
                    """
                    INSERT INTO linux_runbooks (filename, document, embedding)
                    VALUES (%s, %s, %s::vector)
                    ON CONFLICT (filename) DO UPDATE
                    SET document = EXCLUDED.document, embedding = EXCLUDED.embedding
                """,
                    (filename, document, str(vector.tolist())),
                )
        db.execute(
            "DELETE FROM linux_runbooks WHERE NOT (filename = ANY(%s::text[]))",
            (list(documents),),
        )
    return len(documents)


def main():
    try:
        count = ingest_runbooks()
    except (psycopg.Error, OSError, RuntimeError, ValueError) as error:
        print(f"Could not index runbooks: {error}", file=sys.stderr)
        return 1
    print(f"Indexed {count} runbook(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
