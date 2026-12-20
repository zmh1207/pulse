"""适配器工厂 + 失败降级（任何真实数据源异常都回退 Mock）。"""
from __future__ import annotations

import os

from .mock_adapter import MockDataAdapter


class FallbackAdapter:
    def __init__(self, primary, fallback: MockDataAdapter) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name

    def get_quote(self, symbol: str):
        try:
            return self.primary.get_quote(symbol)
        except Exception:
            return self.fallback.get_quote(symbol)

    def get_history(self, symbol: str, range_: str):
        try:
            return self.primary.get_history(symbol, range_)
        except Exception:
            return self.fallback.get_history(symbol, range_)

    def search(self, q: str, limit: int = 8):
        try:
            return self.primary.search(q, limit)
        except Exception:
            return self.fallback.search(q, limit)


def get_adapter():
    """DATA_SOURCE=auto（默认）走真实行情并自动降级；mock 强制演示数据；akshare 走 AKShare。"""
    source = os.getenv("DATA_SOURCE", "auto").strip().lower()
    mock = MockDataAdapter()
    if source in ("auto", "tencent", "real"):
        try:
            from .tencent_adapter import TencentAdapter

            return FallbackAdapter(TencentAdapter(), mock)
        except Exception:
            return mock
    if source == "akshare":
        try:
            from .akshare_adapter import AKShareAdapter

            return FallbackAdapter(AKShareAdapter(), mock)
        except Exception:
            return mock
    return mock
