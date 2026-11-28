from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
RUNBOOKS_DIR = PROJECT_DIR / "knowledge_base"
CHROMA_DB_DIR = PROJECT_DIR / "chroma_db"
RUNBOOKS_COLLECTION = "linux_runbooks"
