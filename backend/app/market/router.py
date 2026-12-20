"""行情 API 路由：K 线 + 指标、分时、资金流向、大盘对比、指数概览、搜索。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from . import service

router = APIRouter(prefix="/api/v1/market", tags=["market"])


@router.get("/klines")
def klines(
    symbol: str = Query(..., description="600519 / 600519.SH / sh600519；指数如 000001.SH"),
    period: str = Query("day", pattern="^(day|week|month)$"),
    adjust: str = Query("qfq", pattern="^(qfq|hfq|none)$"),
    limit: int = Query(260, ge=30, le=800),
):
    """日/周/月 K 线，附带 MA/BOLL/MACD/RSI/KDJ/ATR 与涨跌停、放量标记。"""
    try:
        return service.klines(symbol, period=period, adjust=adjust, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"行情获取失败：{exc}") from exc


@router.get("/minute")
def minute(symbol: str = Query(...)):
    """当日分时（价格 / 均价 / 分钟量额）。"""
    return service.minute(symbol)


@router.get("/flow")
def flow(symbol: str = Query(...)):
    """当日资金流向：超大单 / 大单 / 中单 / 小单净额。"""
    return service.flow(symbol)


@router.get("/compare")
def compare(
    symbol: str = Query(...),
    period: str = Query("day", pattern="^(day|week|month)$"),
    limit: int = Query(120, ge=20, le=400),
):
    """个股与上证 / 深成 / 创业板 / 沪深300 的归一化走势对比。"""
    return service.compare(symbol, period=period, limit=limit)


@router.get("/overview")
def overview():
    """四大指数快照，用于页头指数条。"""
    return service.overview()


@router.get("/search")
def search(q: str = Query(""), limit: int = Query(8, ge=1, le=20)):
    return {"items": service.search(q, limit)}