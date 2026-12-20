"""真实行情适配器（Phase 2 可选启用）。

DATA_SOURCE=akshare 时优先使用 AKShare 拉取 A 股 / 指数数据；
任何异常都会降级回 Mock，保证前端永远拿到合法 JSON。
"""
from __future__ import annotations

import datetime as dt


class AKShareAdapter:
    name = "akshare"

    def __init__(self) -> None:
        import akshare as ak  # 延迟导入，未安装时由上层降级

        self.ak = ak

    @staticmethod
    def _code(symbol: str) -> str:
        return symbol.split(".")[0].replace("SH", "").replace("SZ", "")

    def get_quote(self, symbol: str) -> dict:
        code = self._code(symbol)
        df = self.ak.stock_zh_a_spot_em()
        row = df[df["代码"] == code].iloc[0]
        return {
            "symbol": symbol, "name": row["名称"], "exchange": "SSE" if code.startswith("6") else "SZSE",
            "currency": "CNY", "price": float(row["最新价"]), "change": float(row["涨跌额"]),
            "change_pct": float(row["涨跌幅"]), "open": float(row["今开"]),
            "prev_close": float(row["昨收"]), "high": float(row["最高"]), "low": float(row["最低"]),
            "volume": int(row["成交量"]), "turnover": float(row["成交额"]),
            "pe": None, "market_cap": None, "is_mock": False,
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        }

    def get_history(self, symbol: str, range_: str) -> list[dict]:
        period = {"1D": "daily", "5D": "daily", "1M": "daily", "1Y": "daily"}[range_]
        df = self.ak.stock_zh_a_hist(symbol=self._code(symbol), period=period, adjust="qfq")
        tail = {"1D": 2, "5D": 5, "1M": 30, "1Y": 250}[range_]
        out = []
        for _, r in df.tail(tail).iterrows():
            out.append({"time": str(r["日期"]), "open": float(r["开盘"]), "high": float(r["最高"]),
                        "low": float(r["最低"]), "close": float(r["收盘"]), "volume": int(r["成交量"])})
        return out

    def search(self, q: str, limit: int = 8) -> list[dict]:
        from .mock_adapter import MockDataAdapter
        return MockDataAdapter().search(q, limit)
