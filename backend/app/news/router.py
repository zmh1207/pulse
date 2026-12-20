"""场外信息 API 路由。

- /api/v1/news/*  结构化列表（前端详情页使用，字段更全）
- /api/intel      课程任务书契约接口：列表 + 按 query 抓取
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .service import service

router = APIRouter(prefix="/api/v1/news", tags=["news"])
intel_router = APIRouter(prefix="/api/intel", tags=["intel"])


@router.get("")
def list_news(
    symbol: str | None = Query(None, description="A 股代码，如 600519.SH / SZ000001"),
    q: str | None = Query(None, description="关键词，如 新能源、回购"),
    source: str | None = Query(None, description="eastmoney_ann / eastmoney_report / sina_flash"),
    sort: str = Query("time", pattern="^(time|hot)$", description="time 按时间 / hot 按热度"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """个股相关场外信息；无 symbol 且有关键词时走全库检索。"""
    try:
        return service.list_news(
            symbol=symbol, keyword=q, source=source, sort=sort, limit=limit, offset=offset
        )
    except Exception as exc:  # 源站异常时给出可读错误，不让前端 500
        raise HTTPException(status_code=502, detail=f"获取场外信息失败：{exc}") from exc


@router.get("/hot")
def hot_news(
    limit: int = Query(12, ge=1, le=50),
    source: str | None = Query(None),
    sort: str = Query("hot", pattern="^(time|hot)$"),
):
    """全市场热点快讯（默认按热度分排序）。"""
    return service.hot(limit=limit, source=source, sort=sort)


@router.get("/stats")
def news_stats():
    """入库量、去重量、各数据源最近一次抓取状态。"""
    return service.stats()


@router.post("/refresh")
def refresh(
    symbol: str | None = Query(None, description="传入则刷新该标的公告，否则只刷新快讯池"),
):
    """手动触发一次抓取，用于演示即时更新。"""
    result = {"flash": service.refresh_hot()}
    if symbol:
        result["symbol"] = service.refresh_symbol(symbol)
    return result


# ---------------- 课程任务书契约接口 ----------------
class FetchBody(BaseModel):
    query: str = Field(..., description="股票代码 600519 / 600519.SH，或关键词 回购")
    limit: int = Field(20, ge=1, le=50)


class FetchResult(BaseModel):
    query: str
    fetched: int
    inserted: int
    skipped: int


@intel_router.get("")
def intel_list(
    query: str = Query("", description="股票代码或关键词，留空为全市场"),
    source: str = Query("all", description="all / eastmoney_ann / eastmoney_report / sina_flash"),
    sort: str = Query("time", pattern="^(time|hot)$", description="time 按时间 / hot 按热度"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """返回 {total, items:[{id, stock_code, source, title, raw_content, clean_content, url, published_at}]}"""
    data = service.list_news(
        symbol=query if query else None,
        keyword=None,
        source=None if source in ("", "all") else source,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return {
        "total": data["total"],
        "items": [
            {
                "id": it["id"],
                "stock_code": it["stock_code"],
                "source": it["source"],
                "title": it["title"],
                "raw_content": it["raw_content"],
                "clean_content": it["clean_content"],
                "url": it["url"],
                "published_at": it["published_at"],
            }
            for it in data["items"]
        ],
    }


@intel_router.post("/fetch", response_model=FetchResult)
def intel_fetch(body: FetchBody):
    """抓取一次并入库；重复调用时 inserted 归零（幂等）。"""
    try:
        res = service.refresh_query(body.query, limit=body.limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"抓取失败：{exc}") from exc
    return FetchResult(
        query=body.query,
        fetched=int(res.get("fetched") or 0),
        inserted=int(res.get("inserted") or 0),
        skipped=int(res.get("skipped") or 0),
    )