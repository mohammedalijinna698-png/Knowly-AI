# Knowly AI — Cloud & Production Deployment Guide

## Architecture Overview
- **Frontend**: React + Vite deployed to **Vercel** (`vercel.json` SPA rewrites, `VITE_API_BASE_URL` pointing to backend URL).
- **Backend**: FastAPI + SQLAlchemy + Alembic deployed to **Render** (`render.yaml` + `backend/start.sh`) or Docker (`backend/Dockerfile`, `docker-compose.yml`).
- **Database**: PostgreSQL 16 + `pgvector` extension (Supabase PostgreSQL / Render Postgres / Docker).
- **Cache**: Optional Redis (`REDIS_URL`) via `HybridCacheService` with automatic in-memory TTL fallback.

## 1. Backend Deployment (Render / Docker)
1. Provision PostgreSQL with `pgvector` (`CREATE EXTENSION IF NOT EXISTS vector;`) and optional Redis.
2. Configure environment variables:
   - `APP_ENV=production`
   - `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/knowly_ai`
   - `JWT_SECRET_KEY=<32+ char random secret>`
   - `CORS_ORIGINS=https://your-frontend.vercel.app`
   - `LLM_PROVIDER`, `LLM_API_KEY`, `GEMINI_API_KEY`, `EMBEDDING_API_KEY`
   - `ADMIN_EMAILS=admin@yourcompany.com`
3. Startup runs `alembic upgrade head` automatically via `backend/start.sh`.

## 2. Frontend Deployment (Vercel)
1. Import repository on Vercel with Vite preset (`npm run build`, output `dist`).
2. Set `VITE_API_BASE_URL=https://your-backend.onrender.com`.

## 3. Backups & Load Testing
- **Trigger Backup**: `POST /api/admin/backup` (or run `create_database_backup` writing timestamped backups in `backend/backups/`).
- **Load Test**:
  ```bash
  python backend/tests/load_test.py --url http://127.0.0.1:8000 --concurrency 10 --requests 100
  ```
