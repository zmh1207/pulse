#!/usr/bin/env bash
# Pulse v1.1 升级脚本：接入真实场外信息（公告 / 研报 / 快讯）
# 用法：bash upgrade-news.sh            # 默认升级 ~/pulse
#       APP_DIR=/path/to/pulse PORT=5678 bash upgrade-news.sh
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

say "1/6 备份现有代码（出问题可原样回滚）"
mkdir -p "$BACKUP_DIR"
tar czf "$BACKUP_DIR/app-before-news-$STAMP.tgz" -C "$APP_DIR" backend/app frontend/dist 2>/dev/null \
  && echo "已备份到 $BACKUP_DIR/app-before-news-$STAMP.tgz" \
  || warn "备份失败，继续（一般不影响升级）"

say "2/6 停掉正在运行的后端（隧道保持不动）"
if [ -x "$APP_DIR/stop.sh" ]; then
  "$APP_DIR/stop.sh" || true
fi
# 兜底：stop.sh 没覆盖到的情况（例如是 start-all.sh 直接拉起的），按端口清理
if command -v pkill >/dev/null 2>&1; then
  pkill -f "uvicorn app.main:app.*--port $PORT" 2>/dev/null && sleep 1 || true
fi
sleep 1

say "3/6 写入场外信息模块与前端构建产物"
rm -rf "$APP_DIR/backend/app/news"
cp -r "$SRC/backend/app/news" "$APP_DIR/backend/app/news" || die "复制 news 模块失败"
cp "$SRC/backend/app/main.py" "$APP_DIR/backend/app/main.py" || die "更新 main.py 失败"
rm -rf "$APP_DIR/frontend/dist"
cp -r "$SRC/frontend/dist" "$APP_DIR/frontend/dist" || die "更新前端 dist 失败"
mkdir -p "$APP_DIR/backend/data" "$APP_DIR/logs"
echo "已更新：backend/app/news、backend/app/main.py、frontend/dist"

say "4/6 重启服务"
if [ -x "$APP_DIR/start-all.sh" ]; then
  bash "$APP_DIR/start-all.sh"
elif [ -x "$APP_DIR/run.sh" ]; then
  bash "$APP_DIR/run.sh"
else
  PY="python3"; [ -x "$APP_DIR/venv/bin/python" ] && PY="$APP_DIR/venv/bin/python"
  ( cd "$APP_DIR" && FRONTEND_DIST="$APP_DIR/frontend/dist" \
      nohup "$PY" -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port "$PORT" \
      >> "$APP_DIR/logs/app.log" 2>&1 & echo $! > "$APP_DIR/logs/app.pid" )
  echo "已用 $PY 启动（无 run.sh，走了兜底启动方式）"
fi

say "5/6 健康检查"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  warn "健康检查未通过，下面是最近的日志："
  tail -30 "$APP_DIR/logs/app.log"
  die "升级失败。回滚：tar xzf $BACKUP_DIR/app-before-news-$STAMP.tgz -C $APP_DIR && $APP_DIR/stop.sh; $APP_DIR/run.sh"
fi
echo "健康检查通过 ✅"

say "6/6 验证场外信息接口（首次会现场抓取真实数据，约 3–10 秒）"
curl -s --max-time 40 "http://127.0.0.1:$PORT/api/v1/news?symbol=600519.SH&limit=3" \
  | python3 -c "import json,sys;d=json.load(sys.stdin);print('  个股条数:',d.get('total'));[print('  -',i['source_label'],i['published_at'][:16],i['title'][:36]) for i in d.get('items',[])]" 2>/dev/null \
  || warn "个股接口没返回预期 JSON，可稍后手动重试"
curl -s --max-time 20 "http://127.0.0.1:$PORT/api/v1/news/stats" \
  | python3 -c "import json,sys;d=json.load(sys.stdin);print('  总入库:',d.get('total'),' 去重:',d.get('duplicates_removed'),' 来源:',d.get('by_source'));[print('  -',s['source'], '最近成功' if s['last_ok'] else '失败', s['last_error'][:50]) for s in d.get('sources',[])]" 2>/dev/null \
  || warn "统计接口没返回预期 JSON"

printf '\n\033[1;32m升级完成 ✅\033[0m  本机访问：http://127.0.0.1:%s/\n' "$PORT"
echo "隧道地址沿用原来的（若失效：$APP_DIR/start-all.sh 会打印新地址）"
echo "回滚命令：tar xzf $BACKUP_DIR/app-before-news-$STAMP.tgz -C $APP_DIR && $APP_DIR/stop.sh; $APP_DIR/run.sh"