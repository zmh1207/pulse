#!/usr/bin/env bash
# Pulse 服务器端一键安装：在 Linux 云服务器上以 root 运行。
#   sudo APP_PORT=80 bash deploy/server-install.sh
# 做的事：venv 装依赖 → 注册 systemd 服务（开机自启 + 崩溃自拉起）→ 健康检查 → 放行防火墙。
# 幂等：重复执行只会更新代码与依赖，不会产生重复服务。
set -euo pipefail

APP_PORT="${APP_PORT:-80}"
APP_DIR="${APP_DIR:-/opt/pulse}"
RUN_USER="${RUN_USER:-pulse}"

# 本脚本所在项目根目录（rsync 上来的目录）
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

log() { printf '\033[1;36m[pulse]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[pulse] 失败：\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "请用 root 运行：sudo bash $0"

PY="${PYTHON:-$(command -v python3 || true)}"
[ -n "$PY" ] || die "服务器上没有 python3，无法继续（可改用 Docker：docker compose up -d --build）"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' \
  || die "python3 版本过低（需 ≥3.8），可改用 Docker 部署"

log "Python: $($PY -V 2>&1)  端口: ${APP_PORT}  目录: ${APP_DIR}"

# 1) 同步代码（保留 frontend/dist 预构建产物）
if [ "$SRC_DIR" != "$APP_DIR" ]; then
  mkdir -p "$APP_DIR"
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --delete --exclude node_modules --exclude .git --exclude __pycache__ --exclude venv \
      "$SRC_DIR"/ "$APP_DIR"/
  else
    cp -a "$SRC_DIR"/. "$APP_DIR"/
  fi
fi
[ -f "$APP_DIR/frontend/dist/index.html" ] || die "缺少 frontend/dist，请确认上传的是构建好的部署包"

# 2) 专用户 + 虚拟环境
if ! id -u "$RUN_USER" >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin "$RUN_USER" 2>/dev/null || true
fi

if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  log "创建虚拟环境"
  "$PY" -m venv "$APP_DIR/venv" || die "创建 venv 失败（Debian/Ubuntu 需先装 python3-venv）"
fi

log "安装 Python 依赖"
if ! "$APP_DIR/venv/bin/pip" install -q --disable-pip-version-check -r "$APP_DIR/backend/requirements.txt"; then
  log "默认源失败，改用清华镜像重试"
  "$APP_DIR/venv/bin/pip" install -q --disable-pip-version-check \
    -i https://pypi.tuna.tsinghua.edu.cn/simple -r "$APP_DIR/backend/requirements.txt"
fi

chown -R "$RUN_USER":"$RUN_USER" "$APP_DIR"

# 3) systemd 服务
log "注册 systemd 服务 pulse.service"
cat > /etc/systemd/system/pulse.service <<EOF
[Unit]
Description=Pulse stock dashboard (FastAPI + static frontend)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${RUN_USER}
WorkingDirectory=${APP_DIR}/backend
Environment=DATA_SOURCE=mock
Environment=FRONTEND_DIST=${APP_DIR}/frontend/dist
ExecStart=${APP_DIR}/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${APP_PORT} --proxy-headers
Restart=always
RestartSec=3
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable pulse.service >/dev/null 2>&1 || true
systemctl restart pulse.service

# 4) 健康检查
log "等待服务就绪"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${APP_PORT}/api/v1/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  journalctl -u pulse -n 30 --no-pager || true
  die "健康检查未通过，请查看上面的日志"
fi

# 5) 防火墙放行
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  ufw allow "${APP_PORT}/tcp" >/dev/null 2>&1 || true
  log "已放行 ufw ${APP_PORT}/tcp"
fi
for z in public; do
  if command -v firewall-cmd >/dev/null 2>&1; then
    firewall-cmd --permanent --add-port="${APP_PORT}/tcp" >/dev/null 2>&1 || true
    firewall-cmd --reload >/dev/null 2>&1 || true
    log "已放行 firewalld ${APP_PORT}/tcp"
  fi
done

IP="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
[ -n "$IP" ] || IP="<服务器公网IP>"

log "完成 ✅  访问地址：http://${IP}${APP_PORT:+$([ "$APP_PORT" = "80" ] || echo ":${APP_PORT}")}"
log "健康检查：http://${IP}/api/v1/health   API 文档：http://${IP}/docs"
log "常用命令：systemctl status pulse | journalctl -u pulse -f | systemctl restart pulse"