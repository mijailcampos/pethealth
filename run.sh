#!/usr/bin/env bash
# One command to run PetHealth: sets up Python + Node deps if missing,
# builds the frontend and serves everything on http://127.0.0.1:8000
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi
if [ ! -d frontend/node_modules ]; then
  (cd frontend && npm install --silent)
fi
(cd frontend && npm run build --silent)

if [ "${1:-}" = "--seed" ]; then
  (cd backend && .venv/bin/python seed.py)
fi

cd backend
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
