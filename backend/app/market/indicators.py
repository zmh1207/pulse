"""技术指标与形态标记（纯 Python，无 numpy/pandas 依赖）。

全部函数接受 float 列表，返回与输入等长的列表，前导不足窗口的位置为 None，
方便直接按索引并入 K 线点。
"""
from __future__ import annotations

from math import sqrt


def sma(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if n <= 0 or len(values) < n:
        return out
    window = sum(values[:n])
    out[n - 1] = window / n
    for i in range(n, len(values)):
        window += values[i] - values[i - n]
        out[i] = window / n
    return out


def ema(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if not values or n <= 0:
        return out
    k = 2.0 / (n + 1)
    acc = values[0]
    out[0] = acc
    for i in range(1, len(values)):
        acc = values[i] * k + acc * (1 - k)
        out[i] = acc
    return out


def macd(closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9):
    """返回 (dif, dea, hist)。hist 采用 A 股常用的 2×(dif-dea)。"""
    ef, es = ema(closes, fast), ema(closes, slow)
    dif = [None if (a is None or b is None) else a - b for a, b in zip(ef, es)]
    valid = [d for d in dif if d is not None]
    if not valid:
        return dif, [None] * len(closes), [None] * len(closes)
    dea_valid = ema(valid, signal)
    dea: list[float | None] = [None] * len(closes)
    j = 0
    for i, d in enumerate(dif):
        if d is not None:
            dea[i] = dea_valid[j]
            j += 1
    hist = [None if (d is None or e is None) else 2 * (d - e) for d, e in zip(dif, dea)]
    return dif, dea, hist


def rsi(closes: list[float], n: int = 14) -> list[float | None]:
    """Wilder 平滑 RSI。"""
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_g, avg_l = gains / n, losses / n
    out[n] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_g = (avg_g * (n - 1) + max(d, 0.0)) / n
        avg_l = (avg_l * (n - 1) + max(-d, 0.0)) / n
        out[i] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    return [None if v is None else round(v, 2) for v in out]


def boll(closes: list[float], n: int = 20, k: float = 2.0):
    mid = sma(closes, n)
    up: list[float | None] = [None] * len(closes)
    low: list[float | None] = [None] * len(closes)
    for i in range(len(closes)):
        if i < n - 1 or mid[i] is None:
            continue
        window = closes[i - n + 1 : i + 1]
        m = mid[i]
        std = sqrt(sum((x - m) ** 2 for x in window) / n)
        up[i] = m + k * std
        low[i] = m - k * std
    return up, mid, low


def kdj(highs, lows, closes, n: int = 9):
    k_list, d_list, j_list = [], [], []
    k = d = 50.0
    for i in range(len(closes)):
        lo = min(lows[max(0, i - n + 1) : i + 1])
        hi = max(highs[max(0, i - n + 1) : i + 1])
        rsv = 50.0 if hi == lo else (closes[i] - lo) / (hi - lo) * 100
        k = (2 * k + rsv) / 3
        d = (2 * d + k) / 3
        k_list.append(round(k, 2))
        d_list.append(round(d, 2))
        j_list.append(round(3 * k - 2 * d, 2))
    return k_list, d_list, j_list


def atr(highs, lows, closes, n: int = 14) -> list[float | None]:
    trs = []
    for i in range(len(closes)):
        if i == 0:
            trs.append(highs[i] - lows[i])
        else:
            trs.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    return sma(trs, n)


def limit_ratio(code: str, name: str = "") -> float:
    """涨跌停幅度：主板 10%，创业板/科创板 20%，北交所 30%，ST 5%；非 A 股返回 0（不做判定）。"""
    c = (code or "").strip().upper()
    if not (len(c) == 6 and c.isdigit()):
        return 0.0
    upper = (name or "").upper().replace(" ", "")
    if "ST" in upper:
        return 0.05
    if code.startswith(("300", "301", "688", "689")):
        return 0.20
    if code.startswith(("4", "8", "920")):
        return 0.30
    return 0.10


def enrich(rows: list[dict], code: str, name: str = "") -> dict:
    """把指标并入 K 线点，并给出信号标记与摘要。

    rows: [{date, open, close, high, low, volume, amount}]
    返回值：{points, signals, summary}
    """
    if not rows:
        return {"points": [], "signals": [], "summary": {}}

    closes = [r["close"] for r in rows]
    highs = [r["high"] for r in rows]
    lows = [r["low"] for r in rows]
    vols = [float(r["volume"]) for r in rows]

    ma5, ma10, ma20, ma60 = (sma(closes, n) for n in (5, 10, 20, 60))
    vol_ma5 = sma(vols, 5)
    dif, dea, hist = macd(closes)
    rsi6, rsi12, rsi24 = (rsi(closes, n) for n in (6, 12, 24))
    b_up, b_mid, b_low = boll(closes)
    k_list, d_list, _ = kdj(highs, lows, closes)
    atr14 = atr(highs, lows, closes, 14)

    limit = limit_ratio(code, name)
    points, signals = [], []
    for i, r in enumerate(rows):
        prev_close = rows[i - 1]["close"] if i else r["open"]
        pct = (r["close"] / prev_close - 1) * 100 if prev_close else 0.0
        vr = (vols[i] / vol_ma5[i]) if vol_ma5[i] else None
        flags = []
        if limit and pct >= limit * 100 - 0.35:
            flags.append("limit_up")
            signals.append({"date": r["date"], "type": "limit_up", "label": "涨停", "price": r["close"]})
        elif limit and pct <= -(limit * 100 - 0.35):
            flags.append("limit_down")
            signals.append({"date": r["date"], "type": "limit_down", "label": "跌停", "price": r["close"]})
        if vr and vr >= 2.0:
            flags.append("volume_spike")
            signals.append(
                {"date": r["date"], "type": "volume_spike", "label": f"放量 {vr:.1f}×", "price": r["close"]}
            )
        if i >= 20 and r["close"] >= max(highs[i - 20 : i]):
            flags.append("breakout")

        points.append(
            {
                **r,
                "pct": round(pct, 2),
                "ma5": _r(ma5[i]),
                "ma10": _r(ma10[i]),
                "ma20": _r(ma20[i]),
                "ma60": _r(ma60[i]),
                "boll_up": _r(b_up[i]),
                "boll_mid": _r(b_mid[i]),
                "boll_low": _r(b_low[i]),
                "dif": _r(dif[i], 3),
                "dea": _r(dea[i], 3),
                "macd": _r(hist[i], 3),
                "rsi6": rsi6[i],
                "rsi12": rsi12[i],
                "rsi24": rsi24[i],
                "kdj_k": k_list[i],
                "kdj_d": d_list[i],
                "atr": _r(atr14[i], 3),
                "vol_ma5": int(vol_ma5[i]) if vol_ma5[i] else None,
                "vol_ratio": round(vr, 2) if vr else None,
                "flags": flags,
            }
        )

    last = points[-1]
    prev = points[-2] if len(points) > 1 else last
    ma20_now, ma20_prev = last.get("ma20"), prev.get("ma20")
    summary = {
        "date": last["date"],
        "close": last["close"],
        "pct": last["pct"],
        "ma20": ma20_now,
        "ma20_slope": round(ma20_now - ma20_prev, 3) if (ma20_now and ma20_prev) else None,
        "above_ma20": bool(ma20_now and last["close"] >= ma20_now),
        "rsi12": last.get("rsi12"),
        "macd": last.get("macd"),
        "dif": last.get("dif"),
        "dea": last.get("dea"),
        "macd_state": _macd_state(last),
        "vol_ratio": last.get("vol_ratio"),
        "boll_pos": _boll_pos(last),
        "atr_pct": round(last["atr"] / last["close"] * 100, 2) if last.get("atr") and last["close"] else None,
        "limit_ratio": limit,
        "high_60": max(highs[-60:]) if len(highs) >= 5 else max(highs),
        "low_60": min(lows[-60:]) if len(lows) >= 5 else min(lows),
        "signals": len(signals),
    }
    return {"points": points, "signals": signals[-40:], "summary": summary}


def _r(v, nd: int = 2):
    return None if v is None else round(float(v), nd)


def _macd_state(last: dict) -> str:
    dif, dea, hist = last.get("dif"), last.get("dea"), last.get("macd")
    if dif is None or dea is None or hist is None:
        return "—"
    if dif > dea and hist > 0:
        return "多头（DIF 上穿 DEA）"
    if dif < dea and hist < 0:
        return "空头（DIF 下穿 DEA）"
    return "收敛中"


def _boll_pos(last: dict) -> str:
    c, up, low = last["close"], last.get("boll_up"), last.get("boll_low")
    if not up or not low:
        return "—"
    if c >= up:
        return "触及上轨"
    if c <= low:
        return "触及下轨"
    mid = (up + low) / 2
    return "中轨上方" if c >= mid else "中轨下方"