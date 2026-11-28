import sys

import chromadb
from chromadb.errors import ChromaError

from lda.runbooks import CHROMA_DB_DIR, RUNBOOKS_COLLECTION, RUNBOOKS_DIR


def ingest_runbooks():
    """Synchronize the runbook collection with the Markdown files on disk."""
    if not RUNBOOKS_DIR.is_dir():
        raise FileNotFoundError(f"Runbook directory not found: {RUNBOOKS_DIR}")

    documents = {}
    for path in sorted(RUNBOOKS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        if text:
            documents[path.name] = text

    client = chromadb.PersistentClient(path=str(CHROMA_DB_DIR))
    collection = client.get_or_create_collection(name=RUNBOOKS_COLLECTION)
    existing_ids = set(collection.get(include=[])["ids"])

    if documents:
        collection.upsert(
            ids=list(documents),
            documents=list(documents.values()),
            metadatas=[{"filename": filename} for filename in documents],
        )

    stale_ids = existing_ids.difference(documents)
    if stale_ids:
        collection.delete(ids=sorted(stale_ids))
    return len(documents)


def main():
    try:
        count = ingest_runbooks()
    except (ChromaError, OSError, RuntimeError, ValueError) as error:
        print(f"Could not index runbooks: {error}", file=sys.stderr)
        return 1
    print(f"Indexed {count} runbook(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
