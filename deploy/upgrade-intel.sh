#!/usr/bin/env bash
# Pulse v1.2 升级脚本：场外信息对齐课程任务书（stock_intel 表 / 原文+清洗双字段 / adapter.py CLI / 对比视图）
# 用法：bash upgrade-intel.sh                 # 默认升级 ~/pulse
#       APP_DIR=/path/to/pulse PORT=5678 bash upgrade-intel.sh
set -u

APP_DIR="${APP_DIR:-$HOME/pulse}"
PORT="${PORT:-5678}"
SRC="$(cd "$(dirname "$0")" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$(dirname "$APP_DIR")/pulse-backup"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[!] %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m[x] %s\033[0m\n' "$*"; exit 1; }

[ -d "$APP_DIR/backend/app" ] || die "没找到 $APP_DIR/backend/app，请用 APP_DIR=项目路径 指定"
command -v curl >/dev/null 2>&1 || die "缺少 curl"

say "1/7 备份现有代码与数据库（可原样回滚）"
mkdir -p "$BACKUP_DIR"
tar czf "$BACKUP_DIR/app-before-intel-$STAMP.tgz" -C "$APP_DIR" backend/app frontend/dist 2>/dev/null \
  && echo "代码已备份到 $BACKUP_DIR/app-before-intel-$STAMP.tgz" || warn "代码备份失败，继续"
if [ -f "$APP_DIR/backend/data/news.db" ]; then
  cp "$APP_DIR/backend/data/news.db" "$BACKUP_DIR/news.db-$STAMP.bak" && echo "数据库已备份到 $BACKUP_DIR/news.db-$STAMP.bak"
fi

say "2/7 停掉后端（隧道保持不动）"
[ -x "$APP_DIR/stop.sh" ] && { "$APP_DIR/stop.sh" || true; }
if command -v pkill >/dev/null 2>&1; then
  pkill -f "uvicorn app.main:app.*--port $PORT" 2>/dev/null && sleep 1 || true
fi
sleep 1

say "3/7 写入后端模块（news 包 + main.py + adapter.py）"
rm -rf "$APP_DIR/backend/app/news"
cp -r "$SRC/backend/app/news" "$APP_DIR/backend/app/news" || die "复制 news 模块失败"
cp "$SRC/backend/app/main.py" "$APP_DIR/backend/app/main.py" || die "更新 main.py 失败"
cp "$SRC/backend/adapter.py" "$APP_DIR/backend/adapter.py" || die "更新 adapter.py 失败"
mkdir -p "$APP_DIR/backend/data" "$APP_DIR/logs"
echo "已更新：backend/app/news、backend/app/main.py、backend/adapter.py"

say "4/7 更新前端构建产物"
rm -rf "$APP_DIR/frontend/dist"
cp -r "$SRC/frontend/dist" "$APP_DIR/frontend/dist" || die "更新前端 dist 失败"
echo "已更新：frontend/dist"

say "5/7 重启服务"
if [ -x "$APP_DIR/start-all.sh" ]; then
  bash "$APP_DIR/start-all.sh"
elif [ -x "$APP_DIR/run.sh" ]; then
  bash "$APP_DIR/run.sh"
else
  PY="python3"; [ -x "$APP_DIR/venv/bin/python" ] && PY="$APP_DIR/venv/bin/python"
  ( cd "$APP_DIR" && FRONTEND_DIST="$APP_DIR/frontend/dist" \
      nohup "$PY" -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port "$PORT" \
      >> "$APP_DIR/logs/app.log" 2>&1 & echo $! > "$APP_DIR/logs/app.pid" )
fi

say "6/7 健康检查"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  warn "健康检查未通过，最近日志："; tail -30 "$APP_DIR/logs/app.log"
  die "回滚：tar xzf $BACKUP_DIR/app-before-intel-$STAMP.tgz -C $APP_DIR && $APP_DIR/run.sh"
fi
echo "健康检查通过"

say "7/7 验收自检：契约接口 / 幂等 / 原文双字段"
PY="python3"; [ -x "$APP_DIR/venv/bin/python" ] && PY="$APP_DIR/venv/bin/python"

echo "-- POST /api/intel/fetch 第一次"
curl -s --max-time 60 -X POST "http://127.0.0.1:$PORT/api/intel/fetch" \
  -H 'Content-Type: application/json' -d '{"query":"600519"}' | head -c 300; echo
echo "-- POST /api/intel/fetch 第二次（inserted 应为 0）"
curl -s --max-time 60 -X POST "http://127.0.0.1:$PORT/api/intel/fetch" \
  -H 'Content-Type: application/json' -d '{"query":"600519"}' | head -c 300; echo
echo "-- GET /api/intel?query=600519（含 raw_content / clean_content）"
curl -s --max-time 30 "http://127.0.0.1:$PORT/api/intel?query=600519&limit=3" \
  | "$PY" -c "import json,sys;d=json.load(sys.stdin);print('  total =',d.get('total'));[print('  -',i['published_at'],i['source'],i['title'][:28],'| raw',len(i['raw_content']),'字 / clean',len(i['clean_content']),'字') for i in d.get('items',[])]" 2>/dev/null \
  || warn "契约接口没返回预期 JSON"
echo "-- 命令行适配器：python backend/adapter.py 600519（截取前 20 行）"
( cd "$APP_DIR/backend" && NEWS_SCHEDULER=0 "$PY" adapter.py 600519 --list 20 2>/dev/null | head -20 ) || warn "adapter.py 运行异常"

printf '\n\033[1;32m升级完成\033[0m  本机访问：http://127.0.0.1:%s/\n' "$PORT"
echo "隧道地址沿用原来的；若失效执行：$APP_DIR/start-all.sh"
echo "回滚：tar xzf $BACKUP_DIR/app-before-intel-$STAMP.tgz -C $APP_DIR && $APP_DIR/run.sh"