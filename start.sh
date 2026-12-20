#!/usr/bin/env bash
# Pulse 一键启动：自动补齐依赖 → 起后端 → 等健康检查 → 起前端
# 用法：bash start.sh          默认 8000 / 5173
#       PORT=9000 WEB_PORT=4000 bash start.sh
#       SKIP_INSTALL=1 bash start.sh   跳过依赖安装（依赖已在）
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PORT="${PORT:-8000}"
WEB_PORT="${WEB_PORT:-5173}"
LOG_DIR="$ROOT/.dev-logs"
mkdir -p "$LOG_DIR"

BE_PID=""
FE_PID=""

# 递归结束进程树（npm → sh → node 有多层子进程，只 kill 父进程会留下 vite）
kill_tree() {
  local pid="$1" sig="${2:-TERM}"
  [ -z "$pid" ] && return 0
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    kill_tree "$child" "$sig"
  done
  kill -"$sig" "$pid" 2>/dev/null || true
}

cleanup() {
  kill_tree "$FE_PID" TERM
  kill_tree "$BE_PID" TERM
  sleep 0.3
  kill_tree "$FE_PID" KILL
  kill_tree "$BE_PID" KILL
  exit 0
}
trap cleanup EXIT INT TERM

command -v npm  >/dev/null || { echo "✗ 找不到 npm，请先安装 Node 18+"; exit 1; }

# 挑一个「版本≥3.10 且带 pip」的 Python。
# Git Bash / MSYS 下的 /usr/bin/python3 往往是没 pip 的占位程序，必须跳过。
pick_python() {
  local cands=() c
  [ -n "${PYTHON:-}" ] && cands+=("$PYTHON")
  cands+=("python" "python3" "py")
  for c in "${cands[@]}"; do
    command -v "$c" >/dev/null 2>&1 || continue
    "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1 || continue
    "$c" -m pip --version >/dev/null 2>&1 || continue
    printf '%s\n' "$c"; return 0
  done
  return 1
}

PY="$(pick_python || true)"
if [ -z "$PY" ]; then
  echo "✗ 没找到可用的 Python（需要 3.10+ 且自带 pip）"
  echo "  Git Bash 常见原因：/usr/bin/python3 是占位程序，没有 pip"
  echo "  解决：显式指定你的真实 Python，例如  PYTHON=python bash start.sh"
  echo "  （Windows 上安装了 conda 的话，python 一般就是 conda base 里的那个）"
  exit 1
fi
echo "▸ Python: $(command -v "$PY")"

if [ "${SKIP_INSTALL:-0}" != "1" ]; then
  if ! "$PY" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
    echo "▸ 安装后端依赖 …"
    "$PY" -m pip install -q --disable-pip-version-check -r "$ROOT/backend/requirements.txt"
  fi
  if [ ! -d "$ROOT/frontend/node_modules" ]; then
    echo "▸ 安装前端依赖（首次约 30–60 秒）…"
    (cd "$ROOT/frontend" && npm install --no-audit --no-fund --silent)
  fi
fi

echo "▸ 启动后端 http://127.0.0.1:$PORT"
(cd "$ROOT/backend" && exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" \
  >"$LOG_DIR/backend.log" 2>&1) &
BE_PID=$!

printf "▸ 等待健康检查"
for _ in $(seq 1 40); do
  if curl -sf -m 1 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1; then
    printf " ✓\n"
    break
  fi
  if ! kill -0 "$BE_PID" 2>/dev/null; then
    printf " ✗\n"
    echo "后端启动失败，最后 20 行日志："
    tail -n 20 "$LOG_DIR/backend.log" || true
    exit 1
  fi
  printf "."
  sleep 0.5
done

if ! curl -sf -m 1 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1; then
  echo "✗ 后端 20 秒内未就绪，见 $LOG_DIR/backend.log"
  exit 1
fi

cat <<EOF

  ┌──────────────────────────────────────────────┐
  │  Pulse 已启动                                │
  │  页面   http://127.0.0.1:$WEB_PORT                 │
  │  接口   http://127.0.0.1:$PORT/docs            │
  │  停止   Ctrl + C                             │
  └──────────────────────────────────────────────┘

EOF

cd "$ROOT/frontend"
VITE_PROXY_TARGET="http://127.0.0.1:$PORT" npm run dev -- --port "$WEB_PORT" &
FE_PID=$!
# 前台等待前端进程；Ctrl+C 时由 trap 同时回收前后端
wait "$FE_PID"
