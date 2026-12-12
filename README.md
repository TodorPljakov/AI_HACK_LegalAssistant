# Право на дофат — Македонски AI Правен Асистент (АЈ ХАК · VEZILKA)

Граѓанска AI апликација на македонски јазик (Тема 5: *Право и законодавство со ВИ* + Тема 11: *Веродостојно цитирање*) која им помага на луѓе без правно знаење разбирливо да ги сфатат своите права и да ги проверат точните законски членови.

## Архитектура

- **Backend (`backend/`)**: FastAPI + хибриден RAG пребарувач (BM25 со македонска нормализација и синоними за секојдневен говор + векторско пребарување преку VEZILKA Embedding endpoint или локален TF-IDF char n-gram индекс) + OpenAI-компатибилен клиент за **VEZILKA LiteLLM / vLLM**.
- **Frontend (`frontend/`)**: React + TypeScript + Tailwind CSS интерфејс на македонски со кликливи inline цитати (`[1] Член X`), страничен панел за увид во оригиналниот законски текст, пребарувач на закони и прикачување на нови документи.
- **Правен корпус (`data/legal_corpus/`)**: Папка со вклучени почетни примероци од македонски закони за веднаш тестирање, подготвена за додавање на целиот **VEZILKA Legal Corpus** (`.json`, `.jsonl`, `.md`, `.txt`, `.csv`, `.pdf`).

## Брз почеток

### 1. Конфигурација (.env)

Копирајте го `.env.example` во `.env` во главната папка:

```powershell
Copy-Item .env.example .env
```

Пополнете ги податоците добиени од организаторите на **VEZILKA**:

```env
OPENAI_BASE_URL=https://api.vezilka.ai/v1
OPENAI_API_KEY=<ваш-vezilka-api-клуч>
LLM_MODEL=<име-на-македонскиот-llm-модел>

# Опционално за VEZILKA embedding endpoint (ако е празно, работи локално со BM25 + char n-gram)
EMBEDDING_BASE_URL=
EMBEDDING_API_KEY=
EMBEDDING_MODEL=
```

> **Напомена:** Апликацијата работи веднаш и без API клуч во локален режим со директни законски извадоци, а штом внесете `OPENAI_API_KEY` автоматски преминува во целосен конверзациски режим со LLM.

### 2. Додавање на VEZILKA Legal Corpus

Ставете ги датотеките од правниот корпус (`.json`, `.jsonl`, `.md`, `.txt`, `.csv`, `.pdf`) во `data/legal_corpus/` или прикачете ги директно преку копчето **„Пребарај закони“ -> „Додај закон“** во интерфејсот.

### 3. Стартување на Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 4. Стартување на Frontend

Во втор терминал:

```powershell
cd frontend
npm run dev
```

Отворете [http://localhost:5173](http://localhost:5173).

## Тестови

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
