from typing import Literal
from pydantic import BaseModel, Field


class LegalChunk(BaseModel):
    chunk_id: str
    law_id: str
    law_title: str
    category: str
    source_type: str = "МК Закон"
    article: str
    article_title: str = ""
    section: str = ""
    text: str
    source_file: str
    is_sample: bool = False


class Citation(BaseModel):
    index: int
    chunk_id: str
    law_id: str
    law_title: str
    category: str
    source_type: str
    article: str
    article_title: str = ""
    section: str = ""
    excerpt: str
    full_text: str
    source_file: str
    score: float
    cited_in_answer: bool = True


class GroundingReport(BaseModel):
    total_citations_used: int
    verified_citations: int
    mode: Literal["llm_grounded", "extractive_fallback"]
    note: str


class ChatMessageInput(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    history: list[ChatMessageInput] = Field(default_factory=list)
    category_filter: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=12)


class ChatResponse(BaseModel):
    answer: str
    plain_summary: str
    citations: list[Citation]
    grounding: GroundingReport
    follow_up_questions: list[str] = Field(default_factory=list)


class LawSummary(BaseModel):
    law_id: str
    law_title: str
    category: str
    source_type: str
    article_count: int
    source_file: str
    is_sample: bool = False


class LawArticleItem(BaseModel):
    chunk_id: str
    article: str
    article_title: str
    section: str
    text: str


class LawDetail(LawSummary):
    articles: list[LawArticleItem]


class HealthResponse(BaseModel):
    status: str
    app_title: str
    llm_configured: bool
    llm_model: str
    llm_base_url: str
    embedding_mode: str
    indexed_laws: int
    indexed_chunks: int
    categories: list[str]


class IngestResponse(BaseModel):
    indexed_laws: int
    indexed_chunks: int
    files_processed: int
    message: str
