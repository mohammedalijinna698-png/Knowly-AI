# Knowly AI

Knowly AI is a document-aware assistant with chat, summaries, research, productivity tools, personal memory, multimodal features, and workflow agents.

## Project structure

- `src/` — React single-page application built with Vite, React Router, Tailwind CSS, and project-specific CSS.
- `backend/` — FastAPI API with SQLAlchemy, Alembic migrations, authentication, AI services, and document processing.
- `backend/tests/` — API integration tests.

## Run locally

### Frontend

From the project root:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000` by default; set `API_PROXY_TARGET` to use another backend URL.

### Backend

Use Python 3.11 or newer. From the project root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Configure `backend/.env` with a database URL and a secure `JWT_SECRET_KEY`, then start the API:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

See [backend/README.md](./backend/README.md) for database, provider, and API configuration details. The API docs are available at `http://127.0.0.1:8000/docs`.

## Checks

From the project root:

```powershell
npm run build
npm run lint
```

Run the backend integration tests from the project root after installing the backend dependencies:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -q backend\tests\test_api.py
```

See [DEPLOYMENT.md](./DEPLOYMENT.md) for production deployment instructions.
