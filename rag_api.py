
import logging

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from rag_kma import generate_answer

app = FastAPI()
logger = logging.getLogger(__name__)


class Question(BaseModel):
    question: str


@app.post("/ask")
def ask_rag(data: Question):
    question = data.question.strip()

    if not question:
        return {
            "answer": "",
            "answered": False,
            "sources": []
        }

    try:
        result = generate_answer(question)
    except Exception as exc:
        logger.exception("RAG lookup failed")
        raise HTTPException(status_code=503, detail="RAG service unavailable") from exc

    sources = []

    for source in result.sources:
        metadata = source.metadata or {}

        sources.append({
            "category": metadata.get("category"),
            "source": metadata.get("source"),
            "content": source.page_content
        })

    logger.info("RAG matched sources: %d", len(sources))

    return {
        "answer": result.answer,
        "answered": bool(sources),
        "sources": sources
    }


@app.get("/health")
def health():
    return {"status": "ok"}
