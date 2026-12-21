import json
from collections import defaultdict, deque
from typing import Deque, Dict, List, Tuple
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from google.genai import types
from pydantic import BaseModel, Field
import json
from collections import defaultdict, deque
from typing import Deque, Dict, List, Tuple
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from google.genai import types
from pydantic import BaseModel, Field

from app.config import (
    GEMINI_CHAT_MODEL,
    GEMINI_EMBED_MODEL,
    RELEVANCE_THRESHOLD,
    collection,
    gemini_client,
)

router = APIRouter(tags=["Task 2 - Chat & RAG"])

SESSION_MEMORY: Dict[str, Deque[Dict[str, str]]] = defaultdict(
    lambda: deque(maxlen=5)
)


class ChatRequest(BaseModel): #type: ignore
    message: str = Field(..., min_length=1, examples=["What is the leave policy?"])
    session_id: str = Field(..., min_length=1, examples=["session-1"])


class SourceReference(BaseModel): #type: ignore
    file: str
    page: int | None = None


class ChatResponse(BaseModel): #type: ignore
    answer: str
    sources: List[SourceReference]


def _retrieve_context(query: str, top_k: int = 4) -> Tuple[List[str], List[Dict]]: #type: ignore
    if collection.count() == 0:
        return [], []

    emb_resp = gemini_client.models.embed_content(
        model=GEMINI_EMBED_MODEL,
        contents=[query],
    )
    query_embedding = emb_resp.embeddings[0].values #type: ignore

    results = collection.query(
        query_embeddings=[query_embedding], #type: ignore
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
    )

    docs, metas = [], []
    for doc, meta, dist in zip(
        results["documents"][0], #type: ignore
        results["metadatas"][0], #type: ignore
        results["distances"][0], #type: ignore
    ):
        if (1.0 - dist) >= RELEVANCE_THRESHOLD:
            docs.append(doc)
            metas.append(meta)
    return docs, metas


def _dedupe_sources(metas: List[Dict]) -> List[SourceReference]:  #type: ignore
    seen = set()
    sources: List[SourceReference] = []
    for m in metas:
        key = (m["file"], m.get("page"))
        if key not in seen:
            seen.add(key)
            sources.append(SourceReference(file=m["file"], page=m.get("page")))
    return sources #type: ignore


def _build_contents( #type: ignore
    query: str,
    chunks: List[str],
    metas: List[Dict],
    history: List[Dict[str, str]],
) -> List[types.Content]:
    context_text = "\n\n".join(
        f"[{m['file']} - Page {m['page']}]\n{chunk}"
        for chunk, m in zip(chunks, metas)
    )

    contents: List[types.Content] = []
    for item in history:
        role = "model" if item["role"] == "assistant" else "user"
        contents.append(
            types.Content(
                role=role,
                parts=[types.Part.from_text(text=item["content"])],
            )
        )

    prompt = (
        f"Context:\n{context_text}\n\n"
        f"Question: {query}"
    )
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
    )
    return contents


def _system_instruction() -> str: #type: ignore
    return (
        "Answer ONLY using the provided Context and conversation history. "
        "If the answer is not in the Context, reply with exactly: I don't know"
    )


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest): #type: ignore
    history = list(SESSION_MEMORY[request.session_id])
    chunks, metas = _retrieve_context(request.message)

    if not chunks:
        SESSION_MEMORY[request.session_id].append({"role": "user", "content": request.message})
        SESSION_MEMORY[request.session_id].append({"role": "assistant", "content": "I don't know"})
        return ChatResponse(answer="I don't know", sources=[])

    response = gemini_client.models.generate_content(
        model=GEMINI_CHAT_MODEL,
        contents=_build_contents(request.message, chunks, metas, history),
        config=types.GenerateContentConfig(
            system_instruction=_system_instruction(), #type: ignore
            temperature=0.0, #type: ignore
        ),
    )
    answer = (response.text or "I don't know").strip()

    SESSION_MEMORY[request.session_id].append({"role": "user", "content": request.message})
    SESSION_MEMORY[request.session_id].append({"role": "assistant", "content": answer})

    sources = (
        []
        if answer.lower().startswith("i don't know")
        else _dedupe_sources(metas)
    )
    return ChatResponse(answer=answer, sources=sources)


@router.post("/chat/stream")
def chat_stream(request: ChatRequest): #type: ignore
    history = list(SESSION_MEMORY[request.session_id])
    chunks, metas = _retrieve_context(request.message)

    def event_stream():
        if not chunks:
            SESSION_MEMORY[request.session_id].append({"role": "user", "content": request.message})
            SESSION_MEMORY[request.session_id].append({"role": "assistant", "content": "I don't know"})
            payload = json.dumps({"token": "I don't know"})
            yield f"data: {payload}\n\n"
            yield f"data: {json.dumps({'sources': [], 'done': True})}\n\n"
            return

        stream = gemini_client.models.generate_content_stream(
            model=GEMINI_CHAT_MODEL,
            contents=_build_contents(request.message, chunks, metas, history),
            config=types.GenerateContentConfig(
                system_instruction=_system_instruction(),#type: ignore
                temperature=0.0, 
            ),
        )

        collected: List[str] = []
        for chunk in stream:
            if chunk.text:
                collected.append(chunk.text)
                yield f"data: {json.dumps({'token': chunk.text})}\n\n"

        final_answer = "".join(collected).strip() or "I don't know"
        SESSION_MEMORY[request.session_id].append({"role": "user", "content": request.message})
        SESSION_MEMORY[request.session_id].append({"role": "assistant", "content": final_answer})

        sources = (
            []
            if final_answer.lower().startswith("i don't know")
            else [s.model_dump() for s in _dedupe_sources(metas)]
        )
        yield f"data: {json.dumps({'sources': sources, 'done': True})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream") #type: ignore


from app.config import (
    GEMINI_CHAT_MODEL,
    GEMINI_EMBED_MODEL,
    RELEVANCE_THRESHOLD,
    collection,
    gemini_client,
)
from app.part2_task1_crm import get_customer_details as crm_get_customer_details
from app.part2_task2_orders import (
    get_customer_orders as db_get_customer_orders,
    get_order_status as db_get_order_status,
)

router = APIRouter(tags=["Task 2 - Chat, RAG & Tools"])

SESSION_MEMORY: Dict[str, Deque[Dict[str, str]]] = defaultdict(
    lambda: deque(maxlen=5)
)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, examples=["Where is order 1042?"])
    session_id: str = Field(..., min_length=1, examples=["session-1"])
    customer_id: int | None = Field(
        default=None,
        description="Optional logged-in customer ID for order authorization (Bonus Challenge)",
        examples=[3],
    )


class SourceReference(BaseModel):
    file: str
    page: int | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceReference]


def _retrieve_context(query: str, top_k: int = 4) -> Tuple[List[str], List[Dict]]:
    if collection.count() == 0:
        return [], []
    emb_resp = gemini_client.models.embed_content(
        model=GEMINI_EMBED_MODEL,
        contents=[query],
    )
    query_embedding = emb_resp.embeddings[0].values #type: ignore
    results = collection.query(
        query_embeddings=[query_embedding], #type: ignore
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
    )
    docs, metas = [], []
    for doc, meta, dist in zip(
        results["documents"][0], #type: ignore  
        results["metadatas"][0], #type: ignore
        results["distances"][0], #type: ignore
    ):
        if (1.0 - dist) >= RELEVANCE_THRESHOLD:
            docs.append(doc)
            metas.append(meta)
    return docs, metas


def _dedupe_sources(metas: List[Dict]) -> List[SourceReference]:
    seen = set()
    sources: List[SourceReference] = []
    for m in metas:
        key = (m["file"], m.get("page"))
        if key not in seen:
            seen.add(key)
            sources.append(SourceReference(file=m["file"], page=m.get("page")))
    return sources


def _make_tools(logged_in_customer_id: int | None):
    def get_customer_details(customer_id: int) -> dict:
        """Look up a customer's name, plan, email, and city from the CRM."""
        return crm_get_customer_details(customer_id)

    def get_order_status(order_id: int) -> dict:
        """Look up the status, shipped date, total amount, and items of an order by order_id."""
        return db_get_order_status(order_id, logged_in_customer_id=logged_in_customer_id)

    def get_customer_orders(customer_id: int) -> dict:
        """List all orders placed by a specific customer_id."""
        return db_get_customer_orders(customer_id, logged_in_customer_id=logged_in_customer_id)

    return [get_customer_details, get_order_status, get_customer_orders]


def _build_contents(
    query: str,
    chunks: List[str],
    metas: List[Dict],
    history: List[Dict[str, str]],
) -> List[types.Content]:
    context_text = "\n\n".join(
        f"[{m['file']} - Page {m['page']}]\n{chunk}"
        for chunk, m in zip(chunks, metas)
    ) if chunks else "No matching document chunks found."

    contents: List[types.Content] = []
    for item in history:
        role = "model" if item["role"] == "assistant" else "user"
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=item["content"])])
        )

    prompt = f"Document Context:\n{context_text}\n\nQuestion: {query}"
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))
    return contents


def _system_instruction() -> str:
    return (
        "You are an integrated AI assistant with access to:\n"
        "1. Document Context (RAG) for policy/document questions.\n"
        "2. get_customer_details(customer_id) for CRM lookups.\n"
        "3. get_order_status(order_id) and get_customer_orders(customer_id) for order lookups.\n"
        "Use the tools whenever the user asks about a customer or an order. "
        "Never reveal orders if a tool returns an access-denied error. "
        "If the question is about documents and the answer is not in the Document Context, reply: I don't know"
    )


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    history = list(SESSION_MEMORY[request.session_id])
    chunks, metas = _retrieve_context(request.message)

    response = gemini_client.models.generate_content(
        model=GEMINI_CHAT_MODEL,
        contents=_build_contents(request.message, chunks, metas, history),
        config=types.GenerateContentConfig(
            system_instruction=_system_instruction(),
            tools=_make_tools(request.customer_id),
            temperature=0.0,
        ),
    )
    answer = (response.text or "I don't know").strip()

    SESSION_MEMORY[request.session_id].append({"role": "user", "content": request.message})
    SESSION_MEMORY[request.session_id].append({"role": "assistant", "content": answer})

    sources = (
        []
        if answer.lower().startswith("i don't know") or not chunks
        else _dedupe_sources(metas)
    )
    return ChatResponse(answer=answer, sources=sources)


@router.post("/chat/stream")
def chat_stream(request: ChatRequest):
    history = list(SESSION_MEMORY[request.session_id])
    chunks, metas = _retrieve_context(request.message)

    def event_stream():
        stream = gemini_client.models.generate_content_stream(
            model=GEMINI_CHAT_MODEL,
            contents=_build_contents(request.message, chunks, metas, history),
            config=types.GenerateContentConfig(
                system_instruction=_system_instruction(),
                tools=_make_tools(request.customer_id),
                temperature=0.0,
            ),
        )
        collected: List[str] = []
        for chunk in stream:
            if chunk.text:
                collected.append(chunk.text)
                yield f"data: {json.dumps({'token': chunk.text})}\n\n"

        final_answer = "".join(collected).strip() or "I don't know"
        SESSION_MEMORY[request.session_id].append({"role": "user", "content": request.message})
        SESSION_MEMORY[request.session_id].append({"role": "assistant", "content": final_answer})

        sources = (
            []
            if final_answer.lower().startswith("i don't know") or not chunks
            else [s.model_dump() for s in _dedupe_sources(metas)]
        )
        yield f"data: {json.dumps({'sources': sources, 'done': True})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")