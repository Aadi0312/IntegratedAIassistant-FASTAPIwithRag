import json
from pathlib import Path
STORE_PATH = Path(__file__).resolve().parent / "data" / "chunks.json"

def _load_store() -> tuple[list[dict], dict[str, int]]:
    if not STORE_PATH.exists():
        return [], {}
    payload = json.loads(STORE_PATH.read_text(encoding="utf-8"))
    return payload.get("chunks", []), payload.get("files", {})

def _save_store() -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STORE_PATH.write_text(
        json.dumps({"chunks": document_chunks, "files": uploaded_files}, ensure_ascii=False), #type: ignore
        encoding="utf-8",
    )