"""真实行情适配器：复用 market 模块（腾讯 K 线 / 快照 + 智能搜索）。

与旧接口 /api/v1/stocks/* 保持同一份契约，页面无需改动即可拿到真实数据；
任一步失败由上层 FallbackAdapter 回落到 Mock。
"""
from __future__ import annotations

import datetime as dt

from ..market import service as market


class TencentAdapter:
    name = "tencent"

    def get_quote(self, symbol: str) -> dict:
        q = market.quote(symbol)
        if q.get("is_mock"):
            raise RuntimeError(q.get("fallback_reason") or "real quote unavailable")
        return q

    def get_history(self, symbol: str, range_: str) -> list[dict]:
        period = "day"
        limit = {"1D": 2, "5D": 5, "1M": 30, "1Y": 250}[range_]
        if range_ == "1D":
            m = market.minute(symbol)
            if not m.get("points"):
                raise RuntimeError(m.get("fallback_reason") or "no minute data")
            base = dt.date.today()
            return [
                {
                    "time": int(dt.datetime.combine(base, dt.time(9, 30)).timestamp()) + i * 60,
                    "open": p["price"],
                    "high": p["price"],
                    "low": p["price"],
                    "close": p["price"],
                    "volume": p["volume"],
                }
                for i, p in enumerate(m["points"])
            ]
        data = market.klines(symbol, period=period, adjust="qfq", limit=max(limit, 30))
        if not data.get("is_real"):
            raise RuntimeError(data.get("fallback_reason") or "no kline data")
        return [
            {
                "time": p["date"],
                "open": p["open"],
                "high": p["high"],
                "low": p["low"],
                "close": p["close"],
                "volume": p["volume"],
            }
            for p in data["points"][-limit:]
        ]

    def search(self, q: str, limit: int = 8) -> list[dict]:
        items = market.search(q, limit)
        if not items:
            raise RuntimeError("empty search")
        return items
