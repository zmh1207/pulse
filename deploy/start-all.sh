#!/usr/bin/env bash
# 服务器常驻启动：后端（nohup）+ Cloudflare 临时隧道，并把公网地址打印出来
# 用法：bash ~/pulse/start-all.sh
#      PORT=5678 APP_DIR=~/pulse bash start-all.sh
set -u

APP_DIR="${APP_DIR:-$(cd "$(dirname "$0")" && pwd)}"
cd "$APP_DIR" || exit 1
PORT="${PORT:-5678}"
mkdir -p logs

echo "[1/2] 启动后端"
PORT="$PORT" bash ./run.sh || { echo "后端启动失败，看 logs/app.log"; exit 1; }
for _ in $(seq 1 30); do
  if curl -fsS --max-time 2 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1; then
    echo "  后端就绪：http://127.0.0.1:$PORT/"
    break
  fi
  sleep 1
done

echo "[2/2] 检查隧道"
CF=""
for c in "$APP_DIR/bin/cloudflared" "$(command -v cloudflared 2>/dev/null)"; do
  [ -n "$c" ] && [ -x "$c" ] && CF="$c" && break
done
if [ -z "$CF" ]; then
  echo "  没找到 cloudflared，跳过（仅内网可用）"
  exit 0
fi
if pgrep -f "cloudflared tunnel --url http://127.0.0.1:$PORT" >/dev/null 2>&1; then
  echo "  隧道已在运行，地址：$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' logs/tunnel.log 2>/dev/null | tail -1)"
  exit 0
fi
nohup "$CF" tunnel --url "http://127.0.0.1:$PORT" > logs/tunnel.log 2>&1 &
echo $! > logs/tunnel.pid
for _ in $(seq 1 40); do
  URL="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' logs/tunnel.log 2>/dev/null | tail -1)"
  [ -n "$URL" ] && { echo "  公网地址：$URL"; exit 0; }
  sleep 1
done
echo "  隧道未就绪，稍后看 logs/tunnel.log"