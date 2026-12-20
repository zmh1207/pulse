#!/usr/bin/env bash
# Pulse v1.3 升级脚本：接入真实 A 股行情 + 技术指标 + 交互式 K 线
# 用法：bash upgrade-market.sh                    # 默认升级 ~/pulse
#       APP_DIR=/path/to/pulse PORT=5678 bash upgrade-market.sh
set -u

APP_DIR="${APP_DIR:-$HOME/pulse}"
PORT="${PORT:-5678}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"   # 包根目录（脚本位于 deploy/ 下）
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$(dirname "$APP_DIR")/pulse-backup"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[!] %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m[x] %s\033[0m\n' "$*"; exit 1; }

[ -d "$APP_DIR/backend/app" ] || die "没找到 $APP_DIR/backend/app，请用 APP_DIR=项目路径 指定"
command -v curl >/dev/null 2>&1 || die "缺少 curl"

say "1/7 备份现有代码与数据库（可原样回滚）"
mkdir -p "$BACKUP_DIR"
tar czf "$BACKUP_DIR/app-before-market-$STAMP.tgz" -C "$APP_DIR" backend/app frontend/dist 2>/dev/null \
  && echo "代码已备份到 $BACKUP_DIR/app-before-market-$STAMP.tgz" || warn "代码备份失败，继续"
if [ -f "$APP_DIR/backend/data/news.db" ]; then
  cp "$APP_DIR/backend/data/news.db" "$BACKUP_DIR/news.db-$STAMP.bak" && echo "数据库已备份到 $BACKUP_DIR/news.db-$STAMP.bak"
fi

say "2/7 停掉后端（隧道保持不动）"
[ -x "$APP_DIR/stop.sh" ] && { "$APP_DIR/stop.sh" || true; }
if command -v pkill >/dev/null 2>&1; then
  pkill -f "uvicorn app.main:app.*--port $PORT" 2>/dev/null && sleep 1 || true
fi
sleep 1

say "3/7 写入后端行情模块（market 包 + tencent 适配器 + main.py）"
rm -rf "$APP_DIR/backend/app/market"
mkdir -p "$APP_DIR/backend/app/market"
cp -r "$SRC/backend/app/market/." "$APP_DIR/backend/app/market/" || die "复制 market 模块失败"
mkdir -p "$APP_DIR/backend/app/adapters"
cp "$SRC/backend/app/adapters/tencent_adapter.py" "$APP_DIR/backend/app/adapters/" || die "更新 tencent_adapter.py 失败"
cp "$SRC/backend/app/adapters/__init__.py" "$APP_DIR/backend/app/adapters/__init__.py" || die "更新 adapters/__init__.py 失败"
cp "$SRC/backend/app/main.py" "$APP_DIR/backend/app/main.py" || die "更新 main.py 失败"
mkdir -p "$APP_DIR/backend/data" "$APP_DIR/logs"
echo "已更新：backend/app/market、backend/app/adapters/{__init__,tencent_adapter}.py、backend/app/main.py"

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
  die "回滚：tar xzf $BACKUP_DIR/app-before-market-$STAMP.tgz -C $APP_DIR && $APP_DIR/run.sh"
fi
echo "健康检查通过"

say "7/7 验收自检：真实行情 / 指标 / 分时 / 资金流 / 大盘对比"
PY="python3"; [ -x "$APP_DIR/venv/bin/python" ] && PY="$APP_DIR/venv/bin/python"
B="http://127.0.0.1:$PORT/api/v1/market"

echo "-- 日 K + 指标（600519, 120 根）"
curl -s --max-time 40 "$B/klines?symbol=600519&period=day&limit=120" | "$PY" -c "
import json,sys
d=json.load(sys.stdin)
print('   name =',d['name'],'| is_real =',d['is_real'],'| points =',len(d['points']))
p=d['points'][-1]
print('   末点:',p['date'],'close',p['close'],'ma5',p.get('ma5'),'ma20',p.get('ma20'),'dif',p.get('dif'),'macd',p.get('macd'),'rsi12',p.get('rsi12'))
print('   signals =',len(d['signals']),'| summary:',d['summary'].get('macd_state'),'/',d['summary'].get('boll_pos'))
" 2>/dev/null || warn "klines 未返回预期 JSON"

echo "-- 分时"
curl -s --max-time 30 "$B/minute?symbol=600519" | "$PY" -c "
import json,sys;d=json.load(sys.stdin);print('   points =',len(d['points']),'| date =',d.get('date'),'| 末点',d['points'][-1]['time'],d['points'][-1]['price'])
" 2>/dev/null || warn "minute 未返回预期 JSON"

echo "-- 资金流向"
curl -s --max-time 30 "$B/flow?symbol=600519" | "$PY" -c "
import json,sys;d=json.load(sys.stdin);print('   main_net =',d.get('main_net'),'| tiers =',[(t['label'],t['net']) for t in d.get('tiers',[])])
" 2>/dev/null || warn "flow 未返回预期 JSON"

echo "-- 大盘对比"
curl -s --max-time 40 "$B/compare?symbol=600519&limit=60" | "$PY" -c "
import json,sys;d=json.load(sys.stdin);print('   个股',d['stock']['change_pct'],'% | 基准',[(b['name'],b['change_pct']) for b in d['benchmarks']],'| 超额',d['excess_pct'],'%')
" 2>/dev/null || warn "compare 未返回预期 JSON"

echo "-- 指数概览"
curl -s --max-time 30 "$B/overview" | head -c 260; echo

printf '\n\033[1;32m升级完成\033[0m  本机访问：http://127.0.0.1:%s/\n' "$PORT"
echo "隧道地址沿用原来的；若失效执行：$APP_DIR/start-all.sh"
echo "回滚：tar xzf $BACKUP_DIR/app-before-market-$STAMP.tgz -C $APP_DIR && $APP_DIR/run.sh"
