"""FastAPI 入口：4 个契约接口 + 自选列表接口，CORS 全开放。"""
from __future__ import annotations

import datetime as dt
import os
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .adapters import get_adapter
from .adapters.mock_adapter import WATCHLIST
from .market.router import router as market_router
from .news.router import intel_router, router as news_router
from .news.service import service as news_service
from .schemas import HealthOut, HistoryOut, QuoteOut, SearchOut

app = FastAPI(
    title="Pulse Market API",
    version="1.3.0",
    description="暗黑扁平行情站 Pulse 的后端接口（Mock 优先，可切换真实行情）",
)

app.add_middleware(GZipMiddleware, minimum_size=1024)

# 场外信息（真实新闻 / 公告）路由，挂在 SPA 回退之前
app.include_router(market_router)
app.include_router(news_router)
app.include_router(intel_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_origin_regex=".*",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

adapter = get_adapter()

# 定时抓取：默认每 10 分钟刷新快讯池与重点标的公告；NEWS_SCHEDULER=0 可关闭
if os.getenv("NEWS_SCHEDULER", "1") != "0":
    news_service.start_scheduler()

_quote_cache: dict[str, tuple[float, dict]] = {}
_hist_cache: dict[tuple[str, str], tuple[float, list]] = {}
CACHE_TTL = 60


def _cached_quote(symbol: str) -> dict:
    now = time.time()
    key = symbol.upper()
    hit = _quote_cache.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    data = adapter.get_quote(symbol)
    _quote_cache[key] = (now, data)
    return data


# 单容器部署：若存在前端构建产物，则由 FastAPI 一并托管（前后端仍保持目录与代码分离）
DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))

if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def root():
    index = DIST / "index.html"
    if index.is_file():
        return FileResponse(index)
    return RedirectResponse("/docs")


@app.get("/api/v1/health", response_model=HealthOut)
def health():
    return HealthOut(
        status="ok",
        data_source=adapter.name if hasattr(adapter, "name") else "mock",
        timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),
    )


@app.get("/api/v1/stocks/search", response_model=SearchOut)
def search(q: str = Query("", description="代码 / 中文名 / 拼音"), limit: int = 8):
    return SearchOut(items=adapter.search(q, limit))


@app.get("/api/v1/stocks/watchlist", response_model=list[QuoteOut])
def watchlist():
    return [_cached_quote(s) for s in WATCHLIST]


@app.get("/api/v1/stocks/{symbol}/quote", response_model=QuoteOut)
def quote(symbol: str):
    try:
        return _cached_quote(symbol)
    except Exception as exc:  # 理论上 Mock 不会失败
        raise HTTPException(status_code=500, detail=f"quote failed: {exc}") from exc


@app.get("/api/v1/stocks/{symbol}/history", response_model=HistoryOut)
def history(symbol: str, range: Literal["1D", "5D", "1M", "1Y"] = "1D"):
    key = (symbol.upper(), range)
    now = time.time()
    hit = _hist_cache.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        points = hit[1]
    else:
        points = adapter.get_history(symbol, range)
        _hist_cache[key] = (now, points)
    return HistoryOut(symbol=symbol.upper(), range=range, points=points)


@app.get("/api/v1/stocks", response_model=SearchOut, include_in_schema=False)
def stocks(q: str = ""):
    return SearchOut(items=adapter.search(q))


if DIST.is_dir():

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        """SPA 回退：非 /api 路径统一返回 index.html。"""
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        target = DIST / path
        if path and target.is_file():
            return FileResponse(target)
        index = DIST / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Not Found")
