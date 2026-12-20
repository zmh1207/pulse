#!/usr/bin/env bash
# 一键验收：健康检查 + 四个契约接口
set -euo pipefail
BASE="${API_BASE:-http://127.0.0.1:8000/api/v1}"
ok() { printf "  \033[32m✓\033[0m %s\n" "$1"; }
fail() { printf "  \033[31m✗\033[0m %s\n" "$1"; exit 1; }

echo "Pulse API smoke test → $BASE"
curl -sf "$BASE/health" >/dev/null && ok "GET /health"
curl -sf "$BASE/stocks/search?q=AAPL" | grep -q '"symbol"' && ok "GET /stocks/search"
curl -sf "$BASE/stocks/SZ399001/quote" | grep -q '"price"' && ok "GET /stocks/SZ399001/quote"
curl -sf "$BASE/stocks/SZ399001/history?range=1D" | grep -q '"points"' && ok "GET /stocks/SZ399001/history?range=1D"
curl -sf "$BASE/stocks/watchlist" | grep -q '"symbol"' && ok "GET /stocks/watchlist"
echo "All good."
