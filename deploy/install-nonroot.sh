#!/usr/bin/env bash
# Pulse 免 root 安装（公共/共享服务器、只有普通账号时用这个）
#   PORT=8000 bash deploy/install-nonroot.sh
#   PYTHON=~/miniconda3/envs/pulse/bin/python PORT=8000 bash deploy/install-nonroot.sh
# 全部装在家目录，不碰 /opt、不碰 systemd、不需要 sudo。
set -euo pipefail

APP_DIR="${APP_DIR:-$HOME/pulse}"
PORT="${PORT:-8000}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

log() { printf '\033[1;36m[pulse]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[pulse]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[pulse] 失败：\033[0m %s\n' "$*" >&2; exit 1; }

[ -f "$SRC_DIR/frontend/dist/index.html" ] || die "缺少 frontend/dist，请确认解压的是完整部署包"
[ "$SRC_DIR" = "$APP_DIR" ] || die "请把包解压到 $APP_DIR 后在其目录内执行本脚本"

# ---------- 1) 挑解释器：PYTHON > python3.12/3.11/3.10 > python3 ----------
if [ -n "${PYTHON:-}" ]; then
  PY="$PYTHON"
  [ -x "$PY" ] || die "指定的 PYTHON 不存在：$PY"
else
  PY=""
  for cand in python3.12 python3.11 python3.10; do
    if command -v "$cand" >/dev/null 2>&1; then PY="$(command -v "$cand")"; break; fi
  done
  [ -n "$PY" ] || PY="$(command -v python3 || true)"
fi
[ -n "$PY" ] || die "没有可用的 python3"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || die "python3 版本过低（需 ≥3.8）"
PYVER="$("$PY" -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
log "Python: $($PY -V 2>&1) ($PY)  目录: $APP_DIR  端口: $PORT"

# ---------- 2) 端口占用检查：被占就顺延，最多 10 个 ----------
port_busy() { (ss -lnt 2>/dev/null || netstat -lnt 2>/dev/null) | grep -qE "[:.]$1[[:space:]]"; }
START_PORT=$PORT
for i in $(seq 0 9); do
  p=$((START_PORT + i))
  if ! port_busy "$p"; then PORT=$p; break; fi
done
port_busy "$PORT" && die "$START_PORT 起的 10 个端口都被占用，请手动指定 PORT=xxxxx"
[ "$PORT" = "$START_PORT" ] || log "端口 $START_PORT 被占用，改用 $PORT"

# ---------- 3) 依赖：venv 优先，失败退回 --user ----------
USE_VENV=1
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  log "创建虚拟环境"
  if ! "$PY" -m venv "$APP_DIR/venv" 2>/tmp/pulse_venv.err; then
    warn "venv 不可用（缺 python3-venv），改用 pip --user 安装"
    USE_VENV=0
  fi
fi

if [ "$USE_VENV" = "1" ]; then
  PIP="$APP_DIR/venv/bin/pip"; RUNPY="$APP_DIR/venv/bin/python"; USERFLAG=""
else
  PIP="$PY -m pip"; RUNPY="$PY"; USERFLAG="--user"
fi

MIRROR="-i https://pypi.tuna.tsinghua.edu.cn/simple"
log "安装 Python 依赖"
INSTALLED=0

# 3a) 先按 requirements.txt 的固定版本装（最稳定）
if $PIP install -q --disable-pip-version-check $USERFLAG -r "$APP_DIR/backend/requirements.txt" 2>/tmp/pulse_pip.err; then
  INSTALLED=1
else
  warn "固定版本装不上（详见 /tmp/pulse_pip.err），改用清华镜像重试"
  if $PIP install -q --disable-pip-version-check $USERFLAG $MIRROR -r "$APP_DIR/backend/requirements.txt" 2>>/tmp/pulse_pip.err; then
    INSTALLED=1
  fi
fi

# 3b) 仍失败（典型：Python 3.13/3.14 没有旧版 pydantic-core 的预编译包）→ 升到最新 wheel
if [ "$INSTALLED" -ne 1 ]; then
  warn "固定版本不兼容 Python $PYVER，改装最新稳定版（有预编译包，不需要编译 Rust）"
  if ! $PIP install -q --disable-pip-version-check $USERFLAG $MIRROR --upgrade \
      "fastapi>=0.115" "uvicorn[standard]" "pydantic>=2.9"; then
    tail -20 /tmp/pulse_pip.err 2>/dev/null || true
    die "依赖安装失败。可改用 conda 建 3.12 环境后重跑：
  conda create -y -n pulse python=3.12
  PYTHON=\$(conda run -n pulse which python) PORT=$PORT bash deploy/install-nonroot.sh"
  fi
fi

log "依赖就绪：$($RUNPY -c 'import fastapi,pydantic,uvicorn;print("fastapi",fastapi.__version__,"| pydantic",pydantic.VERSION,"| uvicorn",uvicorn.__version__)' 2>/dev/null || echo ok)"

# ---------- 4) 启动/停止脚本 ----------
cat > "$APP_DIR/run.sh" <<EOF
#!/usr/bin/env bash
# 启动 Pulse（后台常驻，日志在 logs/app.log）
cd "\$(dirname "\$0")"
mkdir -p logs
if [ -f logs/app.pid ] && kill -0 "\$(cat logs/app.pid)" 2>/dev/null; then
  echo "已在运行：PID \$(cat logs/app.pid)  →  http://\$(hostname -I 2>/dev/null | awk '{print \$1}'):$PORT"
  exit 0
fi
export DATA_SOURCE=mock
export FRONTEND_DIST="\$(pwd)/frontend/dist"
nohup $RUNPY -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT \\
  >> logs/app.log 2>&1 &
echo \$! > logs/app.pid
sleep 3
echo "已启动：http://\$(hostname -I 2>/dev/null | awk '{print \$1}'):$PORT  (PID \$(cat logs/app.pid))"
EOF

cat > "$APP_DIR/stop.sh" <<'EOF'
#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ -f logs/app.pid ] && kill -0 "$(cat logs/app.pid)" 2>/dev/null; then
  kill "$(cat logs/app.pid)" && echo "已停止"
  rm -f logs/app.pid
else
  echo "没有在运行"
fi
EOF

chmod +x "$APP_DIR/run.sh" "$APP_DIR/stop.sh"

# ---------- 5) 启动 + 健康检查 ----------
"$APP_DIR/stop.sh" >/dev/null 2>&1 || true
"$APP_DIR/run.sh"

ok=0
for _ in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
[ "$ok" -eq 1 ] || { tail -30 "$APP_DIR/logs/app.log"; die "健康检查未通过"; }
log "本机健康检查通过 ✅"

# ---------- 6) 开机自启（crontab 可用时） ----------
if command -v crontab >/dev/null 2>&1 && crontab -l >/dev/null 2>&1; then
  if ! crontab -l 2>/dev/null | grep -q "$APP_DIR/run.sh"; then
    (crontab -l 2>/dev/null; echo "@reboot $APP_DIR/run.sh >/dev/null 2>&1") | crontab - 2>/dev/null \
      && log "已写入 crontab：服务器重启后自动拉起"
  fi
fi

IP="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
log "完成 ✅  若服务器对外放行了 $PORT 端口，访问：http://${IP:-<服务器IP>}:$PORT"
log "命令：$APP_DIR/run.sh 启动 | $APP_DIR/stop.sh 停止 | tail -f $APP_DIR/logs/app.log 看日志"