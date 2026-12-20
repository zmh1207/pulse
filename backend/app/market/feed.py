"""真实行情数据源（腾讯 / 新浪公开接口），零第三方依赖。

腾讯：日/周/月 K 线（前复权）、分时、实时快照、指数
新浪：个股资金流向（五档净额）

所有函数只做「取数 + 解析」，失败抛 FeedError，由上层决定降级。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


class FeedError(RuntimeError):
    pass


def _get(url: str, referer: str = "https://gu.qq.com/", timeout: float = 6.0, retries: int = 1) -> str:
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            for enc in ("utf-8", "gbk"):
                try:
                    return raw.decode(enc)
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", "ignore")
        except Exception as exc:  # 网络抖动重试一次
            last = exc
            time.sleep(0.2)
    raise FeedError(f"{type(last).__name__}: {last}")


# ---------------- 代码归一 ----------------
_CODE_RE = re.compile(r"^(?:(sh|sz|bj))?(\d{6})(?:\.(sh|sz|bj))?$", re.I)


def to_tx_symbol(symbol: str | None) -> tuple[str, str]:
    """600519 / 600519.SH / SH600519 -> ("sh600519", "600519")；指数同样支持。"""
    s = str(symbol or "").strip().lower().replace(" ", "")
    m = _CODE_RE.match(s)
    if not m:
        raise FeedError(f"暂不支持该代码：{symbol}")
    prefix = (m.group(1) or m.group(3) or "").lower()
    code = m.group(2)
    if not prefix:
        if code.startswith(("6", "9")):
            prefix = "sh"
        elif code.startswith(("4", "8")):
            prefix = "bj"
        else:
            prefix = "sz"
    return f"{prefix}{code}", code


def display_symbol(code: str) -> str:
    """sh600519 -> 600519.SH"""
    return f"{code[2:]}.{code[:2].upper()}"


# ---------------- K 线 ----------------
_KLINE_FQ = {"qfq": "qfq", "hfq": "hfq", "none": ""}


def fetch_kline(code: str, period: str = "day", adjust: str = "qfq", limit: int = 260) -> dict:
    """返回 {name, pre_close, rows:[{date,open,close,high,low,volume,amount}]}。"""
    period = period if period in ("day", "week", "month") else "day"
    fq = _KLINE_FQ.get(adjust, "qfq")
    url = (
        "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
        f"?param={code},{period},,,{max(20, min(limit, 800))},{fq}"
    )
    data = json.loads(_get(url))
    node = (data.get("data") or {}).get(code) or {}
    key = f"{fq}{period}" if fq else period
    rows = node.get(key) or node.get(period) or []
    if not rows:
        # 指数没有复权序列，退回原始 key
        rows = node.get(period) or []
    if not rows:
        raise FeedError("K 线为空（代码不存在或已退市）")

    qt = node.get("qt", {}).get(code) if isinstance(node.get("qt"), dict) else None
    name = qt[1] if qt and len(qt) > 2 else ""
    pre_close = None
    if qt and len(qt) > 4:
        try:
            pre_close = float(qt[4])
        except (TypeError, ValueError):
            pre_close = None

    out = []
    for r in rows:
        try:
            out.append(
                {
                    "date": str(r[0]),
                    "open": float(r[1]),
                    "close": float(r[2]),
                    "high": float(r[3]),
                    "low": float(r[4]),
                    # 腾讯成交量单位为「手」，统一换算成「股」
                    "volume": int(float(r[5]) * 100),
                    "amount": float(r[6]) if len(r) > 6 and str(r[6]).replace(".", "", 1).isdigit() else None,
                }
            )
        except (TypeError, ValueError, IndexError):
            continue
    if not out:
        raise FeedError("K 线解析失败")
    return {"name": name, "pre_close": pre_close, "rows": out, "adjust": adjust, "period": period}


# ---------------- 分时 ----------------
def fetch_minute(code: str, days: int = 1) -> dict:
    """当日分时：{name, date, pre_close, points:[{time,price,avg,volume,amount}]}（量额均为累计）。"""
    url = f"https://web.ifzq.gtimg.cn/appstock/app/minute/query?code={code}"
    data = json.loads(_get(url))
    node = (data.get("data") or {}).get(code) or {}
    block = node.get("data") or {}
    rows = block.get("data") or []
    if not rows:
        raise FeedError("分时数据为空（可能未开盘）")
    date = str(block.get("date") or "")
    qt = node.get("qt", {}).get(code) if isinstance(node.get("qt"), dict) else None
    name = qt[1] if qt and len(qt) > 2 else ""
    pre_close = None
    if qt and len(qt) > 4:
        try:
            pre_close = float(qt[4])
        except (TypeError, ValueError):
            pre_close = None

    pts, prev_vol, prev_amt = [], 0.0, 0.0
    for row in rows:
        parts = str(row).split()
        if len(parts) < 3:
            continue
        try:
            hhmm, price, cum_vol = parts[0], float(parts[1]), float(parts[2])
            cum_amt = float(parts[3]) if len(parts) > 3 else None
        except ValueError:
            continue
        vol = max(0.0, cum_vol - prev_vol)
        amt = max(0.0, (cum_amt or 0) - prev_amt) if cum_amt is not None else None
        prev_vol, prev_amt = cum_vol, cum_amt or prev_amt
        pts.append(
            {
                "time": f"{hhmm[:2]}:{hhmm[2:]}",
                "price": price,
                "avg": round(cum_amt / (cum_vol * 100), 3) if cum_amt and cum_vol else price,
                "volume": int(vol * 100),
                "amount": amt,
                "cum_volume": int(cum_vol * 100),
                "cum_amount": cum_amt,
            }
        )
    return {"name": name, "date": date, "pre_close": pre_close, "points": pts}


# ---------------- 实时快照 ----------------
def fetch_quotes(codes: list[str]) -> dict[str, dict]:
    """批量快照，返回 {code: {...}}。"""
    if not codes:
        return {}
    url = "https://qt.gtimg.cn/q=" + ",".join(codes)
    text = _get(url)
    out: dict[str, dict] = {}
    for line in text.split(";"):
        line = line.strip()
        if "=" not in line or '"' not in line:
            continue
        head, body = line.split("=", 1)
        key = head.replace("v_", "").strip()
        parts = body.strip().strip('"').split("~")
        if len(parts) < 40:
            continue

        def f(i, default=None):
            try:
                v = parts[i]
                return float(v) if v not in ("", "-") else default
            except (IndexError, ValueError):
                return default

        volume_hand = f(6, 0) or 0
        out[key] = {
            "symbol": key,
            "code": parts[2],
            "name": parts[1],
            "price": f(3, 0.0),
            "prev_close": f(4, 0.0),
            "open": f(5, 0.0),
            "volume": int(volume_hand * 100),
            "change": f(31, 0.0),
            "change_pct": f(32, 0.0),
            "high": f(33, 0.0),
            "low": f(34, 0.0),
            "turnover": (f(37, 0.0) or 0) * 1e4,
            "turnover_rate": f(38),
            "pe": f(39),
            "amplitude": f(43),
            "market_cap": f(45),  # 腾讯字段 45 单位为亿元
            "time": parts[30] if len(parts) > 30 else "",
            "limit_up": f(47),
            "limit_down": f(48),
        }
    if not out:
        raise FeedError("快照解析失败")
    return out


# ---------------- 资金流向 ----------------
def fetch_money_flow(code: str) -> dict:
    """新浪五档资金净额（当日）。r0 超大单 / r1 大单 / r2 中单 / r3 小单。"""
    url = (
        "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
        f"MoneyFlow.ssi_ssfx_flzjtj?daima={code}"
    )
    text = _get(url, referer="https://finance.sina.com.cn/").strip()
    if not text or text == "null":
        raise FeedError("资金流向为空")
    d = json.loads(text)
    if not isinstance(d, dict) or "r0" not in d:
        raise FeedError("资金流向字段缺失")

    def pair(k: str) -> tuple[float, float, float]:
        i = float(d.get(f"{k}_in") or 0)
        o = float(d.get(f"{k}_out") or 0)
        return i, o, i - o

    tiers = []
    for key, label in (("r0", "超大单"), ("r1", "大单"), ("r2", "中单"), ("r3", "小单")):
        i, o, net = pair(key)
        tiers.append({"key": key, "label": label, "inflow": i, "outflow": o, "net": net})

    main_net = sum(t["net"] for t in tiers[:2])  # 超大单 + 大单 = 主力
    retail_net = sum(t["net"] for t in tiers[2:])
    return {
        "name": d.get("name", ""),
        "tiers": tiers,
        "main_net": main_net,
        "retail_net": retail_net,
        "total_net": main_net + retail_net,
    }
