"""标的代码归一：把项目内的符号写法统一到「交易所前缀 + 6 位代码」。"""
from __future__ import annotations

import re

_A_SHARE = re.compile(r"^(?:(sh|sz|bj))?(\d{6})(?:\.(sh|sz|bj))?$", re.I)


def to_exchange_symbol(symbol: str | None) -> str | None:
    """600519.SH / SH600519 / 600519 -> sh600519；非 A 股返回 None。"""
    if not symbol:
        return None
    s = str(symbol).strip().lower().replace(" ", "")
    m = _A_SHARE.match(s)
    if not m:
        return None
    prefix = (m.group(1) or m.group(3) or "").lower()
    code = m.group(2)
    if not prefix:
        if code.startswith(("6", "9")):
            prefix = "sh"
        elif code.startswith(("4", "8")):
            prefix = "bj"
        else:
            prefix = "sz"
    return f"{prefix}{code}"


def to_market_and_code(symbol: str | None) -> tuple[str, str] | tuple[None, None]:
    """拆成 (market, code)，供东财公告接口使用；指数/美股返回 (None, None)。"""
    ex = to_exchange_symbol(symbol)
    if not ex:
        return None, None
    return ex[:2], ex[2:]