from io import BytesIO
from typing import Dict, List
import fitz  # PyMuPDF
from docx import Document
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.config import GEMINI_EMBED_MODEL, collection, gemini_client

router = APIRouter(prefix="/documents", tags=["Task 1 - Ingestion"])

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
documents_registry: List[Dict[str, str]] = []


class DocumentUploadResponse(BaseModel):
    id: str = Field(..., examples=["d1"])
    chunks: int = Field(..., examples=[64])


class DocumentItem(BaseModel):
    id: str = Field(..., examples=["d1"])
    name: str = Field(..., examples=["policy.pdf"])


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    chunks: List[str] = []
    start = 0
    while start < len(cleaned):
        end = start + chunk_size
        chunks.append(cleaned[start:end])
        start += chunk_size - overlap
    return chunks


def extract_pdf_records(file_bytes: bytes) -> List[Dict]:
    records: List[Dict] = []
    with fitz.open(stream=file_bytes, filetype="pdf") as pdf:
        for page_num, page in enumerate(pdf, start=1): #type: ignore
            for chunk in chunk_text(page.get_text("text")):
                records.append({"text": chunk, "page": page_num})
    return records


def extract_docx_records(file_bytes: bytes) -> List[Dict]:
    doc = Document(BytesIO(file_bytes))
    text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    return [{"text": chunk, "page": 1} for chunk in chunk_text(text)]


def embed_texts(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []
    response = gemini_client.models.embed_content(
        model=GEMINI_EMBED_MODEL,
        contents=texts, #type: ignore
    )
    return [emb.values for emb in response.embeddings] #type: ignore


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(file: UploadFile = File(...)):
    filename = file.filename or ""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF (.pdf) and Word (.docx) files are supported.",
        )

    raw_bytes = await file.read()
    records = (
        extract_pdf_records(raw_bytes)
        if ext == ".pdf"
        else extract_docx_records(raw_bytes)
    )

    doc_id = f"d{len(documents_registry) + 1}"
    texts = [r["text"] for r in records]
    embeddings = embed_texts(texts)

    if texts:
        collection.add(
            ids=[f"{doc_id}_c{i}" for i in range(len(texts))],
            documents=texts,
            embeddings=embeddings, #type: ignore
            metadatas=[
                {"doc_id": doc_id, "file": filename, "page": r["page"]}
                for r in records
            ],
        )

    documents_registry.append({"id": doc_id, "name": filename})
    return DocumentUploadResponse(id=doc_id, chunks=len(texts))


@router.get("", response_model=List[DocumentItem])
def list_documents():
    return documents_registry