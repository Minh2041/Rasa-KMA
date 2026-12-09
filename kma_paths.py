from pathlib import Path

ROOT = Path(__file__).resolve().parent
ADMIN_DATA = ROOT / ".kma-admin"
KNOWLEDGE = ROOT / "knowledge"
ACTIVE_INDEX = ADMIN_DATA / "active-index"


def rag_database():
    if ACTIVE_INDEX.is_file():
        return ADMIN_DATA / "indexes" / ACTIVE_INDEX.read_text(encoding="utf-8").strip()
    return ROOT / "rag_db"
