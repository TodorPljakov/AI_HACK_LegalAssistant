"""Shared API handlers and FastAPI router for the Macedonian Legal Assistant."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from backend.config import Settings, get_settings
from backend.generation.rag import LegalRAGService
from backend.retrieval.store import LegalRetriever


class AppState:
    """Holds the active retriever and RAG service; supports hot-reloading the corpus."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.reload()

    def reload(self) -> int:
        self.retriever = LegalRetriever.from_jsonl(
            jsonl_path=self.settings.data_processed_path,
            embedding_base_url=self.settings.embedding_base_url,
            embedding_api_key=self.settings.embedding_api_key,
            embedding_model=self.settings.embedding_model,
        )
        self.rag = LegalRAGService(self.retriever, self.settings)
        return len(self.retriever.chunks)

    def health_payload(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "chunks_loaded": len(self.retriever.chunks),
            "llm_configured": self.settings.llm_configured,
            "embeddings_configured": self.settings.embeddings_configured,
            "data_path": str(self.settings.data_processed_path),
        }

    def laws_payload(self) -> dict[str, Any]:
        laws: OrderedDict[str, dict[str, Any]] = OrderedDict()
        for ch in self.retriever.chunks:
            law_id = ch.get("law_id", "unknown")
            if law_id not in laws:
                laws[law_id] = {
                    "law_id": law_id,
                    "law_title": ch.get("law_title", ""),
                    "jurisdiction": ch.get("jurisdiction", "MK"),
                    "source": ch.get("source", ""),
                    "version": ch.get("version", "consolidated"),
                    "valid_from": ch.get("valid_from"),
                    "valid_until": ch.get("valid_until"),
                    "chunks_count": 0,
                }
            laws[law_id]["chunks_count"] += 1
        return {"laws": list(laws.values())}

    def ask_payload(self, question: str, mode: str = "qa") -> dict[str, Any]:
        return self.rag.answer_question(question, mode=mode)


def create_fastapi_router(state: AppState):
    """Build and return a FastAPI APIRouter bound to AppState."""
    from fastapi import APIRouter  # type: ignore
    from pydantic import BaseModel, Field  # type: ignore

    class AskRequest(BaseModel):
        question: str = Field(..., min_length=1, description="Прашање или опис на ситуација")
        mode: str = Field(default="qa", description="'qa' за прашање или 'assess' за проценка на ситуација")

    class CitationModel(BaseModel):
        law: str
        jurisdiction: str | None = None
        article: str
        paragraph: str | None = None
        quoted_text: str
        source: str | None = None
        valid_from: str | None = None
        score: float | None = None

    class AssessmentModel(BaseModel):
        legal_issues: list[str] = []
        analysis: str = ""
        recommended_steps: list[str] = []
        missing_facts: list[str] = []
        disclaimer: str = ""

    class AskResponse(BaseModel):
        answer: str
        citations: list[CitationModel]
        confidence: str
        mode: str | None = None
        assessment: AssessmentModel | None = None

    router = APIRouter()

    @router.get("/health")
    def health() -> dict[str, Any]:
        return state.health_payload()

    @router.get("/laws")
    def list_laws() -> dict[str, Any]:
        return state.laws_payload()

    @router.post("/reload")
    def reload_corpus() -> dict[str, Any]:
        count = state.reload()
        return {"status": "reloaded", "chunks_loaded": count}

    @router.post("/ask", response_model=AskResponse)
    def ask(req: AskRequest) -> dict[str, Any]:
        return state.ask_payload(req.question, mode=req.mode)

    @router.post("/assess", response_model=AskResponse)
    def assess(req: AskRequest) -> dict[str, Any]:
        return state.ask_payload(req.question, mode="assess")

    return router
