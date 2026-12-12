# Право на дофат — Комбиниран Македонски AI Правен Асистент (АЈ ХАК · VEZILKA 2026)

Граѓанска AI апликација на македонски јазик која им помага на луѓе без правно знаење разбирливо да ги сфатат своите права и да ги проверат точните законски членови.

Овој проект е **комбинација** од два хакатонски проекта:

| Извор | Што е преземено |
| :--- | :--- |
| `AI_HACK_LegalAssistant` | Целата **UI + backend** архитектура (React + TypeScript интерфејс, FastAPI, хибриден RAG, цитати, пребарувач на закони, прикачување документи) |
| `AI_HACK_LegalAssistant_Matej` | **Целата правна база** — обработените законски одредби и ЕУ регулативите, како и изворните PDF-а и шемите |

> **Забелешка:** лентата за избор на „Област“ е отстранета од горниот дел на интерфејсот. Асистентот автоматски пребарува низ целиот корпус.

## Архитектура

- **Backend (`backend/`)**: FastAPI + хибриден RAG пребарувач (BM25 со македонска нормализација и синоними за секојдневен говор + векторско пребарување преку VEZILKA Embedding endpoint или локален TF-IDF char n-gram индекс) + OpenAI-компатибилен клиент за **VEZILKA LiteLLM**.
- **LLM**: **Qwen4** (`qwen4-12`) преку `https://litellm.vezilka.ai/v1`, со исклучен „thinking“ режим за побрзи одговори.
- **Embeddings**: **Qwen3 Embedding 0.6B** (`qwen3-embedding-0.6b`) преку истиот VEZILKA gateway.
- **Frontend (`frontend/`)**: React + TypeScript + Tailwind CSS интерфејс на македонски со кликливи inline цитати (`[1] Член X`), страничен панел за увид во оригиналниот законски текст, пребарувач на закони и прикачување на нови документи.

## Правен корпус

### Од `AI_HACK_LegalAssistant_Matej` (целосно преземен)

Во `data/legal_corpus/` се индексираат:

| Датотека | Содржина | Број на одредби |
| :--- | :--- | ---: |
| `laws.jsonl` | 4 македонски закони (сообраќај, работни односи, кривичен, потрошувачи) | 4.424 |
| `eurlex.jsonl` | ЕУ прописи (EUR-Lex) за споредбен контекст | 973 |

Изворните PDF-а, `manifest.json` и JSON шемите се зачувани во `data/raw/` и `data/schemas/`. Тие **не** се индексираат повторно (за да нема дупликати), туку служат како извор/референца.

### Од `AI_HACK_LegalAssistant`

Почетните примероци (`*_sample.md`) остануваат во `data/legal_corpus/` и се означени како „Извадок“ во интерфејсот.

## Брз почеток

### 1. Конфигурација (.env)

`.env` е веќе подготвен со VEZILKA конфигурација. За ново поставување:

```powershell
Copy-Item .env.example .env
```

```env
OPENAI_BASE_URL=https://litellm.vezilka.ai/v1
OPENAI_API_KEY=<ваш-vezilka-api-клуч>
LLM_MODEL=qwen4-12

EMBEDDING_BASE_URL=https://litellm.vezilka.ai/v1
EMBEDDING_API_KEY=<ваш-vezilka-api-клуч>
EMBEDDING_MODEL=qwen3-embedding-0.6b
```

> Без API клуч апликацијата работи локално со директни законски извадоци.

### 2. Стартување на Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Првото стартување со вклучен embedding модел гради кеш на вектори во `data/.index_cache.json` (може да потрае неколку минути). Следните стартувања се веднаш подготвени.

### 3. Стартување на Frontend

Во втор терминал:

```powershell
cd frontend
npm install
npm run dev
```

Отворете [http://localhost:5173](http://localhost:5173).

## Тестови

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Тестовите работат офлајн (без повици кон VEZILKA) преку `backend/tests/conftest.py`.

## Структура

```text
LegalAssistantCombined/
├── backend/                 # FastAPI + RAG (од AI_HACK_LegalAssistant)
├── frontend/                # React UI (од AI_HACK_LegalAssistant, без „Област“ лента)
├── data/
│   ├── legal_corpus/        # индексиран корпус (Matej закони + примероци)
│   ├── raw/                 # изворни PDF-а и manifest (Matej, не се индексираат)
│   ├── schemas/             # JSON шеми на одредби (Matej)
│   └── uploads/             # прикачени документи преку UI
└── README.md
```

## Поставување на RepoRun

Коренскиот `docker-compose.yml` ги гради FastAPI backend-от и production
frontend-от со Vite/Nginx. Nginx ја сервира апликацијата на портата `3000` и
ги препраќа барањата кон `/api` до внатрешниот `api` сервис. Во `stack.yml`
преку тимски достапен RepoRun endpoint се изложува само frontend-от.

1. Поврзете го репозиториумот со RepoRun stack-от на вашиот тим преку SSH
   deploy key и изберете ја гранката за поставување.
2. Во **Environment** поставките на stack-от додајте `LITELLM_API_KEY` со
   тимскиот клуч. По потреба поставете `LLM_MODEL` на доделениот chat модел,
   или `LITELLM_BASE_URL` / `EMBEDDING_MODEL` за промена на стандардните
   вредности. Не зачувувајте credentials во репозиториумот.
3. Валидирајте и поставете го stack-от. Compose сервисите заедно бараат
   `1.75` CPU и `1792m` меморија, во рамките на квотата на `ajhak`.

Прикачените датотеки и embedding индексот се чуваат во `.stack-data/`, кој е
исклучен од Git и RepoRun го зачувува при повторно поставување. Правниот
корпус е вклучен во backend image од `data/legal_corpus/`.
