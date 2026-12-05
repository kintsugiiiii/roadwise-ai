#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -d "$ROOT_DIR/frontend/node_modules" ]; then
  if command -v bun >/dev/null 2>&1; then
    bun install --cwd frontend
  else
    npm --prefix frontend ci
  fi
fi

POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-change-me}"
export ROADWISE_AUTH_REQUIRED="${ROADWISE_AUTH_REQUIRED:-true}"

if [ "$ROADWISE_AUTH_REQUIRED" = "true" ] && [ -z "${ROADWISE_JWT_SECRET:-}" ]; then
  export ROADWISE_JWT_SECRET="$(python3 - <<'PYTHON'
import os
import secrets
from pathlib import Path

path = Path(".env.local-jwt")
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    pass
else:
    with os.fdopen(fd, "w") as secret_file:
        secret_file.write(secrets.token_urlsafe(48))
print(path.read_text().strip())
PYTHON
)"
fi

if [ -n "${DATABASE_URL:-}" ]; then
  echo "Using the configured PostgreSQL database."
elif command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  echo "Preparing PostgreSQL with Docker..."
  POSTGRES_PASSWORD="$POSTGRES_PASSWORD" docker compose up -d --wait postgres
  export DATABASE_URL="postgresql+psycopg://roadwise:${POSTGRES_PASSWORD}@127.0.0.1:5432/roadwise"
else
  echo "Start Docker with the Compose plugin or set DATABASE_URL to an existing PostgreSQL database." >&2
  exit 1
fi

if [ ! -x "$ROOT_DIR/backend/.venv/bin/alembic" ]; then
  python3 -m venv "$ROOT_DIR/backend/.venv"
  env -u HOMEBREW_PIP_INDEX_URL "$ROOT_DIR/backend/.venv/bin/pip" install \
    --index-url https://pypi.org/simple \
    -r "$ROOT_DIR/backend/requirements.txt"
fi

(cd backend && "$ROOT_DIR/backend/.venv/bin/alembic" upgrade head)

cleanup() {
  [ -z "${BACKEND_PID:-}" ] || kill "$BACKEND_PID" 2>/dev/null || true
  [ -z "${FRONTEND_PID:-}" ] || kill "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd backend && "$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 4000 --reload) &
BACKEND_PID=$!
(cd frontend && if command -v bun >/dev/null 2>&1; then bun run dev; else npm run dev; fi) &
FRONTEND_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:3000/ >/dev/null 2>&1; then
    command -v open >/dev/null 2>&1 && open http://localhost:3000
    break
  fi
  sleep 1
done

wait "$BACKEND_PID" "$FRONTEND_PID"
