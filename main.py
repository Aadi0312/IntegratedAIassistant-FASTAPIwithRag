from fastapi import FastAPI
from app.task1_ingestion import router as ingestion_router #type: ignore    
from app.task2_chat import router as chat_router #type: ignore

app = FastAPI(title="Integrated AI Assistant (Gemini)", version="1.0.0")

app.include_router(ingestion_router)
app.include_router(chat_router)
