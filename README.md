# AI_HACK_LegalAssistant (VEZILKA Hackathon)

Citation-grounded Macedonian Legal Assistant with article/paragraph ingestion, hybrid retrieval (BM25 + optional OpenAI-compatible embeddings), strict citation verification, evaluation harness, and web chat UI.

## Project Structure

```text
AI_HACK_LegalAssistant/
├── backend/
│   ├── api/routes.py          # FastAPI routes & shared AppState (/ask, /health, /laws, /reload)
│   ├── generation/rag.py      # Citation-grounded RAG pipeline + extractive fallback
│   ├── retrieval/store.py     # Macedonian-aware BM25 + optional vector embedding retriever
│   ├── config.py              # Environment / .env settings
│   ├── http_client.py         # OpenAI-compatible HTTP helper
│   └── main.py                # FastAPI app + stdlib HTTP fallback server + static frontend
├── data/
│   ├── raw/                   # Raw law files (.txt, .html, .pdf) + manifest.json
│   ├── processed/laws.jsonl   # Normalized article/paragraph chunks
│   └── schemas/               # Shared JSON schemas (document chunk & /ask contract)
├── ingestion/
│   ├── extract.py             # TXT, HTML, PDF text extraction
│   ├── normalize.py           # Unicode, noise cleanup, "Член X" header normalization
│   ├── chunk.py               # Article & paragraph "(1)" splitting + metadata tagging
│   └── pipeline.py            # CLI: raw directory -> data/processed/laws.jsonl
├── evaluation/
│   ├── questions.json         # Ground-truth benchmark questions + negative test
│   ├── evaluate.py            # Automated citation hit-rate evaluator
│   └── results/               # Saved evaluation JSON reports
├── frontend/                  # Simple Macedonian legal Q&A chat UI
├── tests/                     # Unit & end-to-end tests
├── .env.example
└── requirements.txt
```

## Two-Person Delegation

- **Person 1 (Technical Lead — RAG & Backend)**:
  - Owns `backend/`, `.env` endpoint wiring (`LLM_BASE_URL`, `LLM_API_KEY`, `EMBEDDING_MODEL`), retrieval tuning, and `/ask` API contract.
- **Person 2 (Data & Product Lead — Corpus, Ingestion & Evaluation)**:
  - Collects verified Macedonian laws (LDBIS / Official Gazette / VEZILKA corpus) into `data/raw/`, updates `data/raw/manifest.json`, runs `ingestion.pipeline`, expands `evaluation/questions.json`, and polishes `frontend/`.

## Currently Ingested LDBIS Corpus (`data/processed/laws.jsonl`)

| Law | Version in LDBIS | Source |
| :--- | :--- | :--- |
| **Закон за безбедност на сообраќајот на патиштата** | Изворен текст (original) | LDBIS / Службен весник на РМ, бр. 169 (30.09.2015) |
| **Закон за работните односи (Пречистен текст)** | Пречистена верзија (consolidated) | LDBIS / Службен весник на РМ, бр. 167 (28.09.2015) |
| **Кривичен законик** | Изворен текст (original) | LDBIS / Службен весник на РМ, бр. 37 (29.07.1996) |
| **Закон за заштита на потрошувачите** | Изворен текст (original) | LDBIS / Службен весник на РСМ, бр. 236 (07.11.2022) |

> **Important legal note:** In LDBIS, only *Закон за работните односи* has a *Пречистена верзија* (consolidated text); the other three are the active base texts (*Изворен текст*), and subsequent amendments are listed under *Надоврзани закони* on each LDBIS law page.

## Quickstart

1. **Use the project virtual environment (`.venv`, includes `pypdf`) or install dependencies**:
   ```powershell
   # With the pre-created MSYS2 venv:
   .\.venv\bin\python.exe -m backend.main
   ```
   *(Or on standard Windows Python: `.venv\Scripts\activate` then `pip install -r requirements.txt`. The core API, BM25 retrieval, evaluation, and built-in HTTP fallback server also run with zero external packages using Python 3.10+ stdlib.)*

2. **Configure LLM / VEZILKA endpoint** (optional — works in extractive RAG mode without a key):
   ```powershell
   copy .env.example .env
   ```
   Edit `.env` with your `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, and optionally `EMBEDDING_MODEL`.

3. **Ingest raw laws into `data/processed/laws.jsonl`**:
   ```powershell
   python -m ingestion.pipeline --input data/raw --output data/processed/laws.jsonl
   ```

4. **Run the server + chat UI**:
   ```powershell
   python -m backend.main
   ```
   Or with Uvicorn:
   ```powershell
   uvicorn backend.main:app --reload
   ```
   Then open `http://127.0.0.1:8000` in your browser.

5. **Run evaluation & tests**:
   ```powershell
   python -m evaluation.evaluate
   python -m unittest discover -s tests -v
   ```
