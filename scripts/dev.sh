#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cleanup() { kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "▸ 启动 FastAPI (127.0.0.1:8000) …"
(cd "$ROOT/backend" && uvicorn app.main:app --reload --port 8000) &

echo "▸ 启动 Vite (127.0.0.1:5173) …"
(cd "$ROOT/frontend" && npm run dev) &

wait
