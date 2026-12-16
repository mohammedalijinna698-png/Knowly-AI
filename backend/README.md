# Knowly AI — Production Backend

Python FastAPI backend for **Knowly AI**, providing JWT authentication, PostgreSQL + `pgvector` semantic document storage, PDF/DOCX/TXT extraction and chunking, Retrieval-Augmented Generation (RAG) Q&A, structured AI summarization, chat history, search, and real database analytics.

## Folder Structure

```text
backend/
├── app/
│   ├── routers/
│   │   ├── auth.py               # /api/auth (register, login, me, logout, forgot-password)
│   │   ├── chat.py               # /api/chat (RAG Q&A with citations & history context)
│   │   ├── dashboard.py          # /api/dashboard (database-driven analytics)
│   │   ├── documents.py          # /api/documents (upload, process, chunks, filter, delete)
│   │   ├── health.py             # /api/health
│   │   ├── history.py            # /api/history (conversations & messages CRUD)
│   │   ├── search.py             # /api/search (hybrid keyword, content & vector search)
│   │   └── summaries.py          # /api/summaries (short/medium/detailed + structured insights)
│   ├── services/
│   │   ├── activity_service.py   # ActivityLog audit helpers
│   │   ├── ai_provider.py        # Configurable OpenAI / Gemini / Ollama client
│   │   ├── document_processor.py # PDF, DOCX, TXT extraction, chunking & embeddings
│   │   ├── rag_service.py        # pgvector retrieval & grounded RAG prompting
│   │   └── summarizer_service.py # Structured summarization & persistence
│   ├── utils/
│   │   ├── file_validation.py    # Magic-byte header checks, sanitization, size limits
│   │   ├── rate_limit.py         # Sliding-window per-minute rate limiter
│   │   └── security.py           # Argon2id password hashing & JWT Bearer validation
│   ├── config.py                 # Environment configuration (pydantic-settings)
│   ├── database.py               # SQLAlchemy engine, pgvector init & idempotent upgrades
│   ├── main.py                   # FastAPI app, Swagger tags, CORS, exception handlers
│   ├── models.py                 # User, Document, DocumentChunk, Conversation, Message, Summary, ActivityLog
│   └── schemas.py                # Pydantic request/response contracts
├── tests/
│   └── test_api.py               # Automated pytest suite across all modules
├── uploads/                      # Local uploaded document storage
├── .env                          # Local secrets/config (gitignored)
├── .env.example                  # Safe configuration template
└── requirements.txt
```

## Prerequisites

- **Python 3.11+**
- **PostgreSQL 15+** with the **`pgvector`** extension installed
- An LLM & Embedding provider key/endpoint (**OpenAI**, **Google Gemini**, or local **Ollama**)

## Setup Instructions

### 1. Create the PostgreSQL Database & Enable `pgvector`

```sql
CREATE DATABASE knowly_ai;
\c knowly_ai
CREATE EXTENSION IF NOT EXISTS vector;
```

> The backend also runs `CREATE EXTENSION IF NOT EXISTS vector` and `Base.metadata.create_all` automatically on startup when connected to PostgreSQL.

### 2. Configure Environment Variables

Copy `backend/.env.example` to `backend/.env` and configure your PostgreSQL credentials, JWT secret, and AI provider settings:

```env
APP_NAME=Knowly AI API
APP_ENV=development
HOST=127.0.0.1
PORT=8000

DATABASE_URL=postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/knowly_ai

JWT_SECRET_KEY=REPLACE_WITH_A_SECURE_RANDOM_SECRET_KEY
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60
JWT_REMEMBER_EXPIRE_MINUTES=10080

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
UPLOAD_DIR=uploads
MAX_FILE_SIZE_MB=15

# Document processing
CHUNK_SIZE_CHARS=1000
CHUNK_OVERLAP_CHARS=200

# Configurable AI Providers (openai | gemini | ollama)
LLM_PROVIDER=openai
LLM_API_KEY=YOUR_LLM_API_KEY
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=https://api.openai.com/v1

EMBEDDING_PROVIDER=openai
EMBEDDING_API_KEY=YOUR_EMBEDDING_API_KEY
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_BASE_URL=https://api.openai.com/v1
EMBEDDING_DIMENSIONS=1536

# RAG & Rate Limiting
RAG_TOP_K=5
RAG_MIN_SIMILARITY=0.20
RATE_LIMIT_ENABLED=true
RATE_LIMIT_AUTH_PER_MIN=20
RATE_LIMIT_AI_PER_MIN=30
RATE_LIMIT_DEFAULT_PER_MIN=120
```

> **Security Note:** Never commit `.env` or hardcode API keys, database passwords, or JWT secrets in source code.

### 3. Install Dependencies

From `backend/`:

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Run Database Migrations (Alembic)

From `backend/` (with virtual environment activated and `DATABASE_URL` set in `.env`):

```bash
alembic upgrade head
```

To create a new migration after modifying `app/models.py`:

```bash
alembic revision --autogenerate -m "describe_change"
```

### 5. Run the FastAPI Server

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Interactive Swagger / OpenAPI docs:
- **Swagger UI**: `http://127.0.0.1:8000/docs`
- **ReDoc**: `http://127.0.0.1:8000/redoc`

## API Endpoints Overview

### Health
- `GET /api/health` — API and PostgreSQL `SELECT 1` status check.

### Authentication (`/api/auth`)
- `POST /api/auth/register` — Register a new account (Argon2id hashing + JWT).
- `POST /api/auth/login` — Authenticate and issue JWT (`remember_me` supported).
- `GET /api/auth/me` — Get authenticated user profile.
- `PUT /api/auth/me` — Update authenticated user's name and role.
- `POST /api/auth/logout` — Revoke current JWT (`revoked_tokens`).
- `POST /api/auth/forgot-password` — Non-enumerating password reset request endpoint.

### Documents (`/api/documents`) *(Authenticated, Owner-Only)*
- `POST /api/documents/upload` — Upload PDF/DOCX/TXT, extract text & page numbers, chunk, embed, and store in PostgreSQL/`pgvector`.
- `GET /api/documents` — List owned documents with `file_type`, `processing_status`, `date_from`, `date_to`, and `search` filters.
- `GET /api/documents/{id}` — Inspect document metadata and processing status.
- `GET /api/documents/{id}/chunks` — Paginated extracted chunks and page numbers.
- `POST /api/documents/{id}/reprocess` — Re-run extraction, chunking, and embeddings.
- `DELETE /api/documents/{id}` — Delete document, chunks, summaries, and file on disk.

### AI Chat (`/api/chat`) *(Authenticated, Owner-Only)*
- `POST /api/chat` — Run RAG retrieval over owned documents, include conversation history context, cite documents and page numbers, and return grounded answers (or explicitly report when unavailable).

### AI Summarizer (`/api/summaries`) *(Authenticated, Owner-Only)*
- `POST /api/summaries` — Generate or retrieve saved `short`, `medium`, or `detailed` summaries with `key_points`, `important_definitions`, and `chapter_summaries` (supports `regenerate: true`).
- `GET /api/summaries` — List saved summaries (filter by `document_id`, `summary_type`).
- `GET /api/summaries/{id}` / `DELETE /api/summaries/{id}` — View or delete a saved summary.

### Chat History (`/api/history`) *(Authenticated, Owner-Only)*
- `GET /api/history/conversations` — List saved conversations (`search`, `starred` filters).
- `POST /api/history/conversations` — Create a new conversation thread.
- `GET /api/history/conversations/{id}` — Retrieve conversation and ordered messages with sources.
- `PATCH /api/history/conversations/{id}` — Rename, star/unstar, or re-scope conversation.
- `DELETE /api/history/conversations/{id}` — Delete conversation and its messages.

### Dashboard & Search (`/api/dashboard`, `/api/search`) *(Authenticated, Owner-Only)*
- `GET /api/dashboard/overview` — Real DB counts (`total_documents`, `questions_asked`, `summaries_generated`, `storage_used_bytes`), recent documents, and activity logs.
- `GET /api/search` — Search across filenames, chunk content, and vector similarity (`mode=hybrid|keyword|semantic`, `file_type`, `date_from`, `date_to`).

## Running Automated Tests

From `backend/`:

```bash
pytest -v
```
