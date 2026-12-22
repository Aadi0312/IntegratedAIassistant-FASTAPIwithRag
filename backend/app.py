# FASTAPI + GEMINI BACKEND 
import io
import json
import os
import re
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from google import genai
from google.genai import types
from pypdf import PdfReader  # type: ignore

from schemas import (
    ChatRequest,  # type: ignore
    ChatResponse,  # type: ignore
    DraftEmailRequest,  # type: ignore
    DraftEmailResponse,  # type: ignore
    EmailDraftPayload,  # type: ignore
    Message,  # type: ignore
    SourceRef,  # type: ignore
    ToolTrace,  # type: ignore
)

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
API_KEY = os.getenv("GEMINI_API_KEY")

gemini_client = genai.Client(api_key=API_KEY) if API_KEY else None

app = FastAPI(title="Integrated AI Assistant (Gemini)")

STORE_PATH = Path(__file__).resolve().parent / "data" / "chunks.json"

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "in", "is", "it", "my", "of", "on", "or", "the",
    "to", "what", "when", "where", "which", "who", "with", "you", "your",
}


def _load_store() -> tuple[list[dict], dict[str, int]]:
    if not STORE_PATH.exists():
        return [], {}
    try:
        payload = json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return [], {}
    chunks = payload.get("chunks", [])
    files = payload.get("files", {})
    return (
        chunks if isinstance(chunks, list) else [],
        files if isinstance(files, dict) else {},
    )


def _save_store() -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = STORE_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(
            {"chunks": document_chunks, "files": uploaded_files},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    tmp_path.replace(STORE_PATH)


# Explicit origin allowlist only (never use "*" in production)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

sessions: dict[str, list[Message]] = defaultdict(list)

# Single source of truth for indexed chunks & uploaded files (loaded from disk on startup)
document_chunks, uploaded_files = _load_store()


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) > 1 and tok not in STOPWORDS
    }


def _retrieve_docs(query: str, limit: int = 3) -> tuple[list[SourceRef], list[dict]]:
    if not document_chunks:
        return [], []

    query_tokens = _tokenize(query)
    scored: list[tuple[int, int, dict]] = []

    for idx, chunk in enumerate(document_chunks):
        text = chunk.get("text", "")
        chunk_tokens = _tokenize(text)
        overlap = len(query_tokens & chunk_tokens)
        phrase_bonus = 2 if query.strip().lower() in text.lower() else 0
        scored.append((overlap + phrase_bonus, -idx, chunk))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    matched = [item[2] for item in scored if item[0] > 0][:limit]
    if not matched:
        matched = document_chunks[:limit]

    refs: list[SourceRef] = []
    for chunk in matched:
        doc_name = chunk.get("document", "document")
        page = chunk.get("page")
        label = f"{doc_name} (Page {page})" if page is not None else doc_name
        excerpt = " ".join((chunk.get("text") or "").split())[:220]
        refs.append(SourceRef(document=label, excerpt=excerpt or "Uploaded file"))

    return refs, matched


def _offline_draft(
    history: list[Message], tone: str, recipient: str | None
) -> DraftEmailResponse:
    to_name = recipient or "Customer"
    points = [m.content.strip() for m in history if m.role == "user"][-3:] or [
        "General inquiry"
    ]
    greeting = f"Dear {to_name}," if tone == "formal" else f"Hi {to_name},"
    closing = "Sincerely,\nSupport Team" if tone == "formal" else "Best,\nSupport Team"
    bullets = "\n".join(f"- {p}" for p in points)
    body = (
        f"{greeting}\n\n"
        f"Here is a quick summary of our conversation:\n{bullets}\n\n"
        f"Next steps: We will follow up with any remaining details.\n\n"
        f"{closing}"
    )
    return DraftEmailResponse(subject="Summary of your recent conversation", body=body)


def _extract_chunks(filename: str, raw: bytes) -> list[dict]:
    name_lower = filename.lower()
    if name_lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw))
        chunks: list[dict] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = " ".join((page.extract_text() or "").split())
            if text:
                chunks.append({"document": filename, "page": idx, "text": text})
        return chunks

    text = raw.decode("utf-8", errors="ignore").strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    return [
        {"document": filename, "page": None, "text": p}
        for p in (paragraphs or [text])
    ]


@app.get("/")
def serve_ui():
    ui_path = Path(__file__).resolve().parent.parent / "frontend" / "index.html"
    if not ui_path.exists():
        raise HTTPException(status_code=404, detail=f"Missing UI at {ui_path}")
    return FileResponse(ui_path)


@app.post("/documents")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="File name is required.")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file cannot be empty.")

    chunks = _extract_chunks(file.filename, raw)
    if not chunks:
        raise HTTPException(status_code=400, detail="No extractable text found in file.")

    global document_chunks
    document_chunks = [c for c in document_chunks if c.get("document") != file.filename]
    document_chunks.extend(chunks)
    uploaded_files[file.filename] = len(raw)

    _save_store()

    return {
        "status": "indexed",
        "filename": file.filename,
        "bytes": len(raw),
        "chunks_indexed": len(chunks),
        "documents_count": len(uploaded_files),
    }


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    sessions[req.session_id].append(Message(role="user", content=req.message))

    sources, matched_chunks = _retrieve_docs(req.message, limit=3)
    uploaded_count = len(uploaded_files) or len(
        {c.get("document") for c in document_chunks if c.get("document")}
    )
    tool_calls = [
        ToolTrace(
            name="retrieve_documents",
            input={"query": req.message, "limit": 3},
            output_summary=f"Matched {len(sources)} chunk(s) from {uploaded_count} uploaded.",
        )
    ]

    if gemini_client is None:
        reply = (
            f"[Offline mode] Set GEMINI_API_KEY to generate live Gemini replies. "
            f"You asked: {req.message}"
        )
    else:
        context_block = "\n".join(
            f"[{c.get('document')} Page {c.get('page')}] {c.get('text')}"
            for c in matched_chunks
        ) or "No uploaded documents matched."

        transcript = "\n".join(
            f"{m.role.upper()}: {m.content}" for m in sessions[req.session_id][-10:]
        )

        response = gemini_client.models.generate_content(
            model=MODEL_NAME,
            contents=(
                f"Reference context:\n{context_block}\n\n"
                f"Conversation:\n{transcript}\n\n"
                "Answer the latest user message clearly and concisely."
            ),
            config=types.GenerateContentConfig(
                system_instruction="You are a helpful AI assistant. Ground answers in provided context when relevant.",
                temperature=0.3,
            ),
        )
        reply = response.text or "No response returned."

    sessions[req.session_id].append(Message(role="assistant", content=reply))
    return ChatResponse(reply=reply, sources=sources, tool_calls=tool_calls)


@app.post("/draft-email", response_model=DraftEmailResponse)
def draft_email_endpoint(req: DraftEmailRequest):
    # Draft-only safety: never sends emails or connects to SMTP/mail APIs.
    history = sessions.get(req.session_id) or req.messages or []
    if not history:
        raise HTTPException(
            status_code=404,
            detail=f"No conversation found for session '{req.session_id}'.",
        )

    if gemini_client is None:
        return _offline_draft(history, req.tone, req.recipient)

    transcript = "\n".join(f"{m.role.upper()}: {m.content}" for m in history)
    prompt = (
        f"Create a polite {req.tone} summary email draft from this conversation.\n"
        f"Recipient override: {req.recipient or 'infer from transcript or Customer'}\n\n"
        f"Conversation:\n{transcript}"
    )

    response = gemini_client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction="Summarize conversations into accurate, polite email drafts. Never invent commitments.",
            response_mime_type="application/json",
            response_schema=EmailDraftPayload,
            temperature=0.2,
        ),
    )

    raw_text = response.text or ""
    try:
        parsed = EmailDraftPayload.model_validate_json(raw_text)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Structured output validation failed: {exc}",
        ) from exc

    return DraftEmailResponse(subject=parsed.subject, body=parsed.body)