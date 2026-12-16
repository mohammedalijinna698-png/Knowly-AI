#!/usr/bin/env bash
set -euo pipefail

backend_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
while [[ ! -f "$backend_dir/alembic.ini" || ! -f "$backend_dir/app/main.py" ]]; do
  parent_dir="$(dirname -- "$backend_dir")"
  if [[ "$parent_dir" == "$backend_dir" ]]; then
    echo "Could not locate the backend root (alembic.ini and app/main.py)." >&2
    exit 1
  fi
  backend_dir="$parent_dir"
done

cd "$backend_dir"
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}"