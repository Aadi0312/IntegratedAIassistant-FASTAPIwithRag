from typing import Literal, Optional
from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)


class SourceRef(BaseModel):
    document: str
    excerpt: str


class ToolTrace(BaseModel):
    name: str
    input: dict
    output_summary: str


class ChatResponse(BaseModel):
    reply: str
    sources: list[SourceRef] = Field(default_factory=list)
    tool_calls: list[ToolTrace] = Field(default_factory=list)


class DraftEmailRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    tone: Literal["formal", "friendly"] = "formal"
    recipient: Optional[str] = None
    messages: Optional[list[Message]] = None


class EmailDraftPayload(BaseModel):
    recipient: str
    subject: str
    key_points: list[str]
    next_steps: list[str]
    body: str


class DraftEmailResponse(BaseModel):
    subject: str
    body: str