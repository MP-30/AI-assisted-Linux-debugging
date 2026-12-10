import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from psycopg import sql

import ingest
from lda import runbooks


@unittest.skipUnless(os.getenv("TEST_PGVECTOR") == "1", "requires a pgvector database")
class PgvectorTests(unittest.TestCase):
    def test_sync_and_search(self):
        # Use a separate schema so re-indexing never touches the project's runbooks.
        schema = sql.Identifier("test_" + uuid4().hex)
        connect = runbooks.connect
        with connect() as db:
            db.execute("CREATE EXTENSION IF NOT EXISTS vector")
            db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))

        def isolated_connection():
            db = connect()
            db.execute(sql.SQL("SET search_path TO {}, public").format(schema))
            return db

        class Model:
            def embed(self, texts):
                from array import array

                for text in texts:
                    axis = ["disk", "memory", "docker"].index(text.split()[0])
                    vector = array("f", [0]) * 384
                    vector[axis] = 1
                    yield vector

        try:
            with (
                tempfile.TemporaryDirectory() as directory,
                patch.object(ingest, "RUNBOOKS_DIR", Path(directory)),
                patch.object(ingest, "connect", isolated_connection),
                patch.object(runbooks, "connect", isolated_connection),
                patch.object(ingest, "embedding_model", return_value=Model()),
                patch.object(runbooks, "embedding_model", return_value=Model()),
            ):
                for topic in ["disk", "memory", "docker"]:
                    Path(directory, topic + ".md").write_text(topic)
                self.assertEqual(ingest.ingest_runbooks(), 3)
                self.assertEqual(ingest.ingest_runbooks(), 3)
                matches = runbooks.search_runbooks("memory pressure")
                self.assertEqual(len(matches), 2)
                self.assertEqual(matches[0], "memory")
                Path(directory, "memory.md").write_text("memory updated")
                Path(directory, "docker.md").unlink()
                self.assertEqual(ingest.ingest_runbooks(), 2)
                self.assertEqual(
                    runbooks.search_runbooks("memory"), ["memory updated", "disk"]
                )
                for path in Path(directory).glob("*.md"):
                    path.write_text("")
                self.assertEqual(ingest.ingest_runbooks(), 0)
                self.assertEqual(runbooks.search_runbooks("disk"), [])
        finally:
            with connect() as db:
                db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
