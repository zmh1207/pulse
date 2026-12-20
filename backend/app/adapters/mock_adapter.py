"""Mock 行情适配器：确定性拟真数据，任何未知代码都能生成合法走势。"""
from __future__ import annotations

import calendar
import hashlib
import math
import random
from datetime import date, datetime, timezone, timedelta

# symbol -> (name, market, exchange, currency, base_price, pe, market_cap_yi, seed_salt)
UNIVERSE: dict[str, tuple] = {
    "SZ399001": ("深证成指", "CN", "SZSE", "CNY", 10450.0, None, None, 11),
    "SH000001": ("上证指数", "CN", "SSE", "CNY", 3380.0, None, None, 12),
    "SH000300": ("沪深300", "CN", "SSE", "CNY", 3920.0, None, None, 13),
    "SZ399006": ("创业板指", "CN", "SZSE", "CNY", 2150.0, None, None, 14),
    "600519.SH": ("贵州茅台", "CN", "SSE", "CNY", 1520.0, 22.4, 19100, 15),
    "300750.SZ": ("宁德时代", "CN", "SZSE", "CNY", 268.0, 21.8, 11800, 16),
    "AAPL": ("Apple Inc.", "US", "NASDAQ", "USD", 255.4, 38.6, 38600, 21),
    "NVDA": ("NVIDIA Corp.", "US", "NASDAQ", "USD", 182.3, 52.1, 44400, 22),
    "TSLA": ("Tesla Inc.", "US", "NASDAQ", "USD", 421.6, 71.3, 13500, 23),
    "MSFT": ("Microsoft Corp.", "US", "NASDAQ", "USD", 478.2, 34.9, 35500, 24),
    "AMZN": ("Amazon.com Inc.", "US", "NASDAQ", "USD", 229.8, 36.4, 24100, 25),
    "GOOGL": ("Alphabet Inc.", "US", "NASDAQ", "USD", 318.5, 26.7, 38600, 26),
    "META": ("Meta Platforms", "US", "NASDAQ", "USD", 612.4, 24.1, 15500, 27),
    "00700.HK": ("腾讯控股", "HK", "HKEX", "HKD", 618.0, 22.9, 56800, 31),
    "09988.HK": ("阿里巴巴-W", "HK", "HKEX", "HKD", 154.6, 19.4, 29400, 32),
    "01810.HK": ("小米集团-W", "HK", "HKEX", "HKD", 41.2, 28.6, 10300, 33),
    "GDAXI": ("德国 DAX30", "EU", "XETRA", "EUR", 24180.0, None, None, 41),
    "^GSPC": ("S&P 500", "US", "INDEX", "USD", 6890.0, None, None, 42),
    "^IXIC": ("纳斯达克综合", "US", "INDEX", "USD", 23560.0, None, None, 43),
}

# 中文名 / 拼音搜索别名
ALIASES = {
    "SZ399001": "深证成指 shenzhen chengzhi szzs",
    "SH000001": "上证指数 shanghai shangzheng shzs",
    "SH000300": "沪深300 hushen 300",
    "SZ399006": "创业板指 chuangye chuangyeban",
    "600519.SH": "贵州茅台 maotai guizhou",
    "300750.SZ": "宁德时代 ningde shidai catl",
    "AAPL": "苹果 apple",
    "NVDA": "英伟达 nvidia yingweida",
    "TSLA": "特斯拉 tesla",
    "MSFT": "微软 microsoft",
    "AMZN": "亚马逊 amazon",
    "GOOGL": "谷歌 google alphabet",
    "META": "脸书 facebook meta",
    "00700.HK": "腾讯 tencent tengxun",
    "09988.HK": "阿里巴巴 alibaba ali",
    "01810.HK": "小米 xiaomi",
    "GDAXI": "德国 dax 德指",
    "^GSPC": "标普500 sp500 s&p",
    "^IXIC": "纳斯达克 nasdaq 纳指",
}

WATCHLIST = ["SZ399001", "SH000001", "AAPL", "NVDA", "TSLA", "00700.HK", "GDAXI", "^GSPC"]


# ---------------------------------------------------------------- helpers
def _seed(symbol: str) -> int:
    return int(hashlib.md5(symbol.upper().encode()).hexdigest()[:8], 16)


def _normalize(symbol: str) -> str:
    s = symbol.strip().upper()
    if s.startswith("SZ") and "." not in s:
        return s
    if s.startswith("SH") and "." not in s:
        return s
    return s


def _is_known(symbol: str) -> bool:
    return symbol.upper() in UNIVERSE


def _meta(symbol: str) -> tuple:
    """未知代码：生成一个稳定的虚拟标的。"""
    key = symbol.upper()
    if key in UNIVERSE:
        return UNIVERSE[key]
    rng = random.Random(_seed(key))
    base = round(rng.uniform(12, 320), 2)
    market = "HK" if key.endswith(".HK") else "CN" if key.startswith(("SZ", "SH", "60", "00", "30")) else "US"
    exchange = "HKEX" if market == "HK" else "SZSE" if key.startswith("SZ") else "SSE" if market == "CN" else "NASDAQ"
    currency = "HKD" if market == "HK" else "CNY" if market == "CN" else "USD"
    return (f"自定义标的 {key}", market, exchange, currency, base, round(rng.uniform(9, 60), 1), round(rng.uniform(30, 5000)), rng.randint(1, 999))


def _business_days(end: date, n: int) -> list[date]:
    out: list[date] = []
    d = end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return list(reversed(out))


def _session_offset(market: str) -> int:
    """把交易时段换算成 UTC-naive 的起始小时，保证图表刻度显示 09:30 左右。"""
    return 9  # 统一以 09:30 作为刻度起点


def _intraday_points(daily_bar: dict, prev_close: float, rng: random.Random, steps: int, day: date, session_hours: float) -> list[dict]:
    """在给定日内生成 steps 个 5 分钟 K 线，终点收盘价对齐日线 close。"""
    open_ = daily_bar["open"]
    close = daily_bar["close"]
    high = daily_bar["high"]
    low = daily_bar["low"]
    total_minutes = int(session_hours * 60)
    step_min = total_minutes / steps
    out: list[dict] = []
    price = open_
    path: list[float] = []
    for i in range(steps):
        target = open_ + (close - open_) * ((i + 1) / steps)
        noise = rng.gauss(0, abs(close - open_) * 0.12 + close * 0.0009)
        price = price + (target - price) * 0.35 + noise
        path.append(price)
    path[-1] = close
    # 让路径贴合日线高低点
    path = [min(max(p, low), high) for p in path]
    for i, p in enumerate(path):
        prev = path[i - 1] if i else open_
        o = prev
        c = p
        hi = max(o, c) + abs(rng.gauss(0, c * 0.0016))
        lo = min(o, c) - abs(rng.gauss(0, c * 0.0016))
        hi = min(hi, high)
        lo = max(lo, low)
        hi = max(hi, o, c)
        lo = min(lo, o, c)
        minute = int(round(i * step_min))
        ts = calendar.timegm((day.year, day.month, day.day, 9 + minute // 60, 30 + minute % 60, 0))
        vol = int(rng.uniform(0.35, 1.6) * daily_bar["volume"] / steps)
        out.append({"time": ts, "open": round(o, 2), "high": round(hi, 2), "low": round(lo, 2), "close": round(c, 2), "volume": vol})
    return out


# ---------------------------------------------------------------- adapter
class MockDataAdapter:
    name = "mock"

    def __init__(self) -> None:
        self._cache: dict[str, list[dict]] = {}

    # -- 日线序列：300 个交易日，确定性随机游走
    def _daily(self, symbol: str) -> list[dict]:
        key = symbol.upper()
        if key in self._cache:
            return self._cache[key]
        name, market, exchange, currency, base, pe, mcap, salt = _meta(key)
        rng = random.Random(_seed(key) + salt)
        days = _business_days(date.today(), 300)
        price = base * rng.uniform(0.72, 0.95)
        bars: list[dict] = []
        vol_base = 0.0 if False else (rng.uniform(1.2e8, 5.2e8) if market == "CN" else rng.uniform(2.5e7, 1.8e8))
        for i, d in enumerate(days):
            drift = rng.gauss(0.0004, 0.012)
            price = max(price * (1 + drift), base * 0.12)
            o = price * (1 + rng.gauss(0, 0.004))
            c = price
            h = max(o, c) * (1 + abs(rng.gauss(0, 0.006)))
            l = min(o, c) * (1 - abs(rng.gauss(0, 0.006)))
            vol = int(vol_base * (1 + 0.5 * math.sin(i / 9)) * rng.uniform(0.7, 1.4))
            bars.append({"date": d, "open": round(o, 2), "high": round(h, 2), "low": round(l, 2), "close": round(c, 2), "volume": vol})
        # 让最新价落在基准附近（±12%），视觉上更拟真
        target = base * rng.uniform(0.97, 1.03)
        k = target / bars[-1]["close"]
        for b in bars[-30:]:
            for f in ("open", "high", "low", "close"):
                b[f] = round(b[f] * k, 2)
        self._cache[key] = bars
        return bars

    def _intraday_today(self, symbol: str) -> list[dict]:
        bars = self._daily(symbol)
        name, market, *_ = _meta(symbol)
        rng = random.Random(_seed(symbol) * 7 + 3)
        hours = 6.5 if market in ("US", "EU") else 4.0
        steps = 78
        return _intraday_points(bars[-1], bars[-2]["close"], rng, steps, date.today(), hours)

    # -- public
    def get_quote(self, symbol: str) -> dict:
        key = _normalize(symbol)
        name, market, exchange, currency, base, pe, mcap, salt = _meta(key)
        bars = self._daily(key)
        last, prev = bars[-1], bars[-2]
        intra = self._intraday_today(key)
        price = last["close"]
        change = round(price - prev["close"], 2)
        pct = round(change / prev["close"] * 100, 2)
        scale = 1.0
        mcap_yi = mcap
        if mcap and key in UNIVERSE:
            # 市值随价格浮动
            mcap_yi = round(mcap * price / base, 0)
        is_index = key in ("SZ399001", "SH000001", "SH000300", "SZ399006", "GDAXI", "^GSPC", "^IXIC")
        return {
            "symbol": key,
            "name": name,
            "exchange": exchange,
            "currency": currency,
            "price": round(price, 2),
            "change": change,
            "change_pct": pct,
            "open": last["open"],
            "prev_close": prev["close"],
            "high": last["high"],
            "low": last["low"],
            "volume": last["volume"],
            "turnover": round(last["volume"] * price * (1 if market != "CN" else 1), 0),
            "pe": None if is_index else pe,
            "market_cap": None if is_index else mcap_yi,
            "is_mock": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def get_history(self, symbol: str, range_: str) -> list[dict]:
        key = _normalize(symbol)
        bars = self._daily(key)
        name, market, *_ = _meta(key)
        hours = 6.5 if market in ("US", "EU") else 4.0
        if range_ == "1D":
            return self._intraday_today(key)
        if range_ == "5D":
            rng = random.Random(_seed(key) * 13 + 5)
            out: list[dict] = []
            for b in bars[-5:]:
                out.extend(_intraday_points(b, b["open"], rng, 48, b["date"], hours))
            return out
        n = 30 if range_ == "1M" else 250
        out = []
        for b in bars[-n:]:
            out.append({
                "time": b["date"].isoformat(),
                "open": b["open"], "high": b["high"], "low": b["low"],
                "close": b["close"], "volume": b["volume"],
            })
        return out

    def search(self, q: str, limit: int = 8) -> list[dict]:
        ql = q.strip().lower()
        if not ql:
            return [self._item(s) for s in WATCHLIST[:limit]]
        scored: list[tuple[int, str]] = []
        for s in sorted(set(UNIVERSE) | set(WATCHLIST)):
            name, market, exchange, *_ = _meta(s)
            hay = f"{s} {name} {ALIASES.get(s, '')}".lower()
            if ql in hay:
                score = 0 if hay.startswith(ql) else 1 if s.lower().startswith(ql) else 2
                scored.append((score, s))
        scored.sort(key=lambda x: (x[0], len(x[1])))
        items = [self._item(s) for _, s in scored[:limit]]
        if not items:  # 未知代码也给出“直接查询”入口
            items = [self._item(_normalize(q))]
        return items

    @staticmethod
    def _item(symbol: str) -> dict:
        name, market, exchange, *_ = _meta(symbol)
        return {"symbol": symbol.upper(), "name": name, "market": market, "exchange": exchange}
