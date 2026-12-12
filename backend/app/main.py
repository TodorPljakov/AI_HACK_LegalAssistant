from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .ingest import SUPPORTED_EXTENSIONS, ingest_directories
from .models import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    IngestResponse,
    LawArticleItem,
    LawDetail,
    LawSummary,
    LegalChunk,
)
from .rag import LegalRAGService
from .retriever import HybridLegalRetriever


class AppState:
    def __init__(self) -> None:
        self.chunks: list[LegalChunk] = []
        self.files_processed: int = 0
        self.retriever = HybridLegalRetriever(settings)
        self.rag = LegalRAGService(settings, self.retriever)

    def reload_corpus(self) -> IngestResponse:
        corpus_dir = settings.resolved_corpus_dir
        uploads_dir = settings.resolved_uploads_dir
        corpus_dir.mkdir(parents=True, exist_ok=True)
        uploads_dir.mkdir(parents=True, exist_ok=True)

        chunks, files_count = ingest_directories([corpus_dir, uploads_dir])
        self.chunks = chunks
        self.files_processed = files_count
        self.retriever.build_index(chunks)
        law_ids = {c.law_id for c in chunks}
        return IngestResponse(
            indexed_laws=len(law_ids),
            indexed_chunks=len(chunks),
            files_processed=files_count,
            message=f"Успешно индексирани {len(chunks)} законски одредби од {len(law_ids)} прописи.",
        )


state = AppState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.reload_corpus()
    yield


app = FastAPI(
    title="Право на дофат — Македонски Правен Асистент",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _group_laws() -> dict[str, list[LegalChunk]]:
    grouped: dict[str, list[LegalChunk]] = defaultdict(list)
    for chunk in state.chunks:
        grouped[chunk.law_id].append(chunk)
    return grouped


@app.get("/api/health", response_model=HealthResponse)
@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    grouped = _group_laws()
    categories = sorted({c.category for c in state.chunks})
    return HealthResponse(
        status="ok",
        app_title=settings.app_title,
        llm_configured=settings.is_llm_configured(),
        llm_model=settings.llm_model,
        llm_base_url=settings.openai_base_url,
        embedding_mode=state.retriever.embedding_mode,
        indexed_laws=len(grouped),
        indexed_chunks=len(state.chunks),
        categories=categories,
    )


@app.get("/api/laws", response_model=list[LawSummary])
@app.get("/laws", response_model=list[LawSummary])
def list_laws(category: str | None = None, q: str | None = None) -> list[LawSummary]:
    grouped = _group_laws()
    summaries: list[LawSummary] = []
    query_low = (q or "").strip().lower()

    for law_id, items in grouped.items():
        first = items[0]
        if category and category != "Сите" and first.category != category:
            continue
        if query_low:
            haystack = f"{first.law_title} {first.category} {first.source_file}".lower()
            if query_low not in haystack:
                continue
        summaries.append(
            LawSummary(
                law_id=law_id,
                law_title=first.law_title,
                category=first.category,
                source_type=first.source_type,
                article_count=len(items),
                source_file=first.source_file,
                is_sample=first.is_sample,
            )
        )
    summaries.sort(key=lambda s: s.law_title)
    return summaries


@app.get("/api/laws/{law_id}", response_model=LawDetail)
@app.get("/laws/{law_id}", response_model=LawDetail)
def get_law(law_id: str) -> LawDetail:
    grouped = _group_laws()
    items = grouped.get(law_id)
    if not items:
        raise HTTPException(status_code=404, detail="Прописот не е пронајден.")
    first = items[0]
    return LawDetail(
        law_id=law_id,
        law_title=first.law_title,
        category=first.category,
        source_type=first.source_type,
        article_count=len(items),
        source_file=first.source_file,
        is_sample=first.is_sample,
        articles=[
            LawArticleItem(
                chunk_id=c.chunk_id,
                article=c.article,
                article_title=c.article_title,
                section=c.section,
                text=c.text,
            )
            for c in items
        ],
    )


@app.post("/api/chat", response_model=ChatResponse)
@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    return state.rag.answer_question(
        question=req.question.strip(),
        history=req.history,
        category_filter=req.category_filter,
        top_k=req.top_k,
    )


@app.post("/api/ingest", response_model=IngestResponse)
@app.post("/ingest", response_model=IngestResponse)
def reindex() -> IngestResponse:
    return state.reload_corpus()


@app.post("/api/upload", response_model=IngestResponse)
@app.post("/upload", response_model=IngestResponse)
async def upload_law_file(file: UploadFile = File(...)) -> IngestResponse:
    filename = Path(file.filename or "law.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Неподдржан формат ({ext}). Дозволени се: {', '.join(sorted(SUPPORTED_EXTENSIONS))}",
        )
    uploads_dir = settings.resolved_uploads_dir
    uploads_dir.mkdir(parents=True, exist_ok=True)
    target = uploads_dir / filename
    content = await file.read()
    target.write_bytes(content)
    return state.reload_corpus()


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
