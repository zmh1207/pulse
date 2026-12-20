"""行情服务：真实数据（腾讯/新浪）+ 指标计算 + 短时缓存 + Mock 兜底。"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime

from ..adapters.mock_adapter import MockDataAdapter
from . import feed, indicators

CACHE: dict[str, tuple[float, dict]] = {}
_LOCK = threading.RLock()

TTL = {
    "klines": float(os.getenv("MARKET_TTL_KLINE", 60)),
    "minute": float(os.getenv("MARKET_TTL_MINUTE", 20)),
    "quote": float(os.getenv("MARKET_TTL_QUOTE", 10)),
    "flow": float(os.getenv("MARKET_TTL_FLOW", 60)),
    "compare": float(os.getenv("MARKET_TTL_COMPARE", 120)),
}

INDEXES = [
    ("sh000001", "上证指数"),
    ("sz399001", "深证成指"),
    ("sz399006", "创业板指"),
    ("sh000300", "沪深300"),
]


def _cached(key: str, ttl_key: str, fn):
    now = time.time()
    with _LOCK:
        hit = CACHE.get(key)
        if hit and now - hit[0] < TTL[ttl_key]:
            return hit[1]
    data = fn()
    with _LOCK:
        CACHE[key] = (now, data)
    return data


def _mock_quote(symbol: str) -> dict:
    return MockDataAdapter().get_quote(symbol)


# ---------------- 实时报价 ----------------
def quote(symbol: str) -> dict:
    def build():
        code, digits = feed.to_tx_symbol(symbol)
        snap = feed.fetch_quotes([code]).get(code)
        if not snap:
            raise feed.FeedError("快照为空")
        return {
            "symbol": feed.display_symbol(code),
            "name": snap["name"] or digits,
            "exchange": {"sh": "SSE", "sz": "SZSE", "bj": "BSE"}[code[:2]],
            "currency": "CNY",
            "price": snap["price"],
            "change": snap["change"],
            "change_pct": snap["change_pct"],
            "open": snap["open"],
            "prev_close": snap["prev_close"],
            "high": snap["high"],
            "low": snap["low"],
            "volume": snap["volume"],
            "turnover": snap["turnover"],
            "pe": snap["pe"],
            "market_cap": snap["market_cap"],
            "turnover_rate": snap["turnover_rate"],
            "amplitude": snap["amplitude"],
            "limit_up": snap["limit_up"],
            "limit_down": snap["limit_down"],
            "is_mock": False,
            "source": "tencent",
            "timestamp": datetime.now().astimezone().isoformat(),
        }

    try:
        return _cached(f"q:{symbol}", "quote", build)
    except Exception as exc:
        data = _mock_quote(symbol)
        data["source"] = "mock"
        data["fallback_reason"] = str(exc)[:120]
        return data


# ---------------- K 线 + 指标 ----------------
def klines(symbol: str, period: str = "day", adjust: str = "qfq", limit: int = 260) -> dict:
    def build():
        code, digits = feed.to_tx_symbol(symbol)
        raw = feed.fetch_kline(code, period=period, adjust=adjust, limit=limit)
        enriched = indicators.enrich(raw["rows"], digits, raw.get("name") or "")
        return {
            "symbol": feed.display_symbol(code),
            "code": digits,
            "name": raw.get("name") or digits,
            "period": period,
            "adjust": adjust,
            "source": "tencent",
            "is_real": True,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "points": enriched["points"],
            "signals": enriched["signals"],
            "summary": enriched["summary"],
        }

    try:
        return _cached(f"k:{symbol}:{period}:{adjust}:{limit}", "klines", build)
    except Exception as exc:
        return _mock_klines(symbol, period, adjust, limit, str(exc)[:120])


def _mock_klines(symbol: str, period: str, adjust: str, limit: int, reason: str) -> dict:
    """真实源不可达时的兜底：用 Mock 日线聚合成周/月线，指标照常计算。"""
    mock = MockDataAdapter()
    days = mock.get_history(symbol, "1Y")
    rows = []
    for p in days:
        d = p["time"] if isinstance(p["time"], str) else datetime.fromtimestamp(p["time"]).strftime("%Y-%m-%d")
        rows.append(
            {
                "date": d,
                "open": p["open"],
                "high": p["high"],
                "low": p["low"],
                "close": p["close"],
                "volume": p["volume"],
                "amount": None,
            }
        )
    if period in ("week", "month"):
        rows = _aggregate(rows, period)
    rows = rows[-limit:]
    digits = str(symbol).split(".")[0][-6:]
    enriched = indicators.enrich(rows, digits, "")
    return {
        "symbol": symbol,
        "code": digits,
        "name": (mock.get_quote(symbol) or {}).get("name", symbol),
        "period": period,
        "adjust": adjust,
        "source": "mock",
        "is_real": False,
        "fallback_reason": reason,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "points": enriched["points"],
        "signals": enriched["signals"],
        "summary": enriched["summary"],
    }


def _aggregate(rows: list[dict], period: str) -> list[dict]:
    from datetime import date as _date

    buckets: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in rows:
        try:
            y, m, d = (int(x) for x in r["date"].split("-"))
            cur = _date(y, m, d)
        except ValueError:
            continue
        key = f"{cur.isocalendar()[0]}-W{cur.isocalendar()[1]:02d}" if period == "week" else f"{y}-{m:02d}"
        if key not in buckets:
            buckets[key] = []
            if key not in order:
                order.append(key)
        buckets[key].append(r)

    out = []
    for key in order:
        group = buckets[key]
        if not group:
            continue
        out.append(
            {
                "date": group[-1]["date"],
                "open": group[0]["open"],
                "high": max(g["high"] for g in group),
                "low": min(g["low"] for g in group),
                "close": group[-1]["close"],
                "volume": sum(g["volume"] for g in group),
                "amount": None,
            }
        )
    return out


# ---------------- 分时 ----------------
def minute(symbol: str) -> dict:
    def build():
        code, digits = feed.to_tx_symbol(symbol)
        raw = feed.fetch_minute(code)
        pts = raw["points"]
        pre = raw.get("pre_close") or (pts[0]["price"] if pts else 0)
        # 主动买卖差（近似资金流）：按分钟涨跌方向给成交额打标签
        inflow = sum(p["amount"] or 0 for p in pts if p["price"] >= (pre or 0))
        outflow = sum(p["amount"] or 0 for p in pts if p["price"] < (pre or 0))
        return {
            "symbol": feed.display_symbol(code),
            "name": raw.get("name") or digits,
            "date": raw.get("date") or datetime.now().strftime("%Y%m%d"),
            "pre_close": pre,
            "source": "tencent",
            "is_real": True,
            "points": pts,
            "summary": {
                "last": pts[-1]["price"] if pts else None,
                "avg": pts[-1]["avg"] if pts else None,
                "pct": round((pts[-1]["price"] / pre - 1) * 100, 2) if pts and pre else None,
                "amount_total": sum(p["amount"] or 0 for p in pts),
                "inflow": inflow,
                "outflow": outflow,
                "net": inflow - outflow,
            },
        }

    try:
        return _cached(f"m:{symbol}", "minute", build)
    except Exception as exc:
        return {
            "symbol": symbol,
            "name": symbol,
            "points": [],
            "source": "unavailable",
            "is_real": False,
            "fallback_reason": str(exc)[:120],
            "summary": {},
        }


# ---------------- 资金流向 ----------------
def flow(symbol: str) -> dict:
    def build():
        code, digits = feed.to_tx_symbol(symbol)
        raw = feed.fetch_money_flow(code)
        return {
            "symbol": feed.display_symbol(code),
            "name": raw.get("name") or digits,
            "source": "sina",
            "is_real": True,
            "unit": "元",
            "tiers": raw["tiers"],
            "main_net": raw["main_net"],
            "retail_net": raw["retail_net"],
            "total_net": raw["total_net"],
            "updated_at": datetime.now().strftime("%H:%M"),
        }

    try:
        return _cached(f"f:{symbol}", "flow", build)
    except Exception as exc:
        return {"symbol": symbol, "tiers": [], "source": "unavailable", "is_real": False,
                "fallback_reason": str(exc)[:120]}


# ---------------- 大盘 / 板块对比 ----------------
def compare(symbol: str, period: str = "day", limit: int = 120) -> dict:
    def build():
        code, digits = feed.to_tx_symbol(symbol)
        own = None
        try:
            own = feed.fetch_kline(code, period=period, adjust="qfq", limit=limit)
            own_rows = own["rows"]
        except Exception:
            own_rows = []

        base_dates = [r["date"] for r in own_rows] or []
        benches = []
        for idx_code, idx_name in INDEXES:
            try:
                idx_raw = feed.fetch_kline(idx_code, period=period, adjust="none", limit=limit)
            except Exception:
                continue
            series = {r["date"]: r["close"] for r in idx_raw["rows"]}
            if base_dates:
                dates = [d for d in base_dates if d in series]
            else:
                dates = list(series)[-limit:]
            if len(dates) < 2:
                continue
            base = series[dates[0]] or 1
            pts = [{"date": d, "value": round((series[d] / base - 1) * 100, 2)} for d in dates]
            benches.append(
                {
                    "code": idx_code,
                    "name": idx_name or idx_raw.get("name"),
                    "change_pct": pts[-1]["value"] if pts else 0,
                    "points": pts,
                }
            )

        stock_points = []
        if own_rows:
            base = own_rows[0]["close"] or 1
            stock_points = [
                {"date": r["date"], "value": round((r["close"] / base - 1) * 100, 2)} for r in own_rows
            ]
        stock_pct = stock_points[-1]["value"] if stock_points else None
        bench_pct = benches[0]["change_pct"] if benches else None
        return {
            "symbol": feed.display_symbol(code),
            "name": (own or {}).get("name") or digits,
            "period": period,
            "source": "tencent",
            "is_real": bool(own_rows and benches),
            "stock": {"change_pct": stock_pct, "points": stock_points},
            "benchmarks": benches,
            "excess_pct": round(stock_pct - bench_pct, 2) if (stock_pct is not None and bench_pct is not None) else None,
        }

    try:
        return _cached(f"c:{symbol}:{period}:{limit}", "compare", build)
    except Exception as exc:
        return {"symbol": symbol, "stock": {"points": []}, "benchmarks": [], "is_real": False,
                "fallback_reason": str(exc)[:120]}


# ---------------- 大盘概览（页头指数条） ----------------
def overview() -> dict:
    def build():
        snaps = feed.fetch_quotes([c for c, _ in INDEXES])
        items = []
        for code, label in INDEXES:
            s = snaps.get(code)
            if not s:
                continue
            items.append(
                {
                    "code": code,
                    "symbol": feed.display_symbol(code),
                    "name": s["name"] or label,
                    "price": s["price"],
                    "change": s["change"],
                    "change_pct": s["change_pct"],
                }
            )
        if not items:
            raise feed.FeedError("指数快照为空")
        return {"items": items, "source": "tencent", "updated_at": datetime.now().strftime("%H:%M:%S")}

    try:
        return _cached("overview", "quote", build)
    except Exception as exc:
        return {"items": [], "source": "unavailable", "fallback_reason": str(exc)[:120]}


# ---------------- 搜索 ----------------
def search(q: str, limit: int = 8) -> list[dict]:
    q = (q or "").strip()
    if not q:
        return []
    try:
        text = feed._get(
            f"https://smartbox.gtimg.cn/s3/?v=2&q={q}&t=all&c=1", referer="https://gu.qq.com/"
        )
        out = []
        for chunk in text.split("^"):
            parts = chunk.split("~")
            if len(parts) < 3:
                continue
            market, code, name = parts[0], parts[1], parts[2]
            if market not in ("sh", "sz", "bj"):
                continue
            out.append(
                {
                    "symbol": f"{code}.{market.upper()}",
                    "name": name,
                    "market": "CN",
                    "exchange": {"sh": "SSE", "sz": "SZSE", "bj": "BSE"}[market],
                }
            )
            if len(out) >= limit:
                break
        if out:
            return out
    except Exception:
        pass
    return MockDataAdapter().search(q, limit)