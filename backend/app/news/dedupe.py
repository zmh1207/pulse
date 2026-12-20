"""去重：content_hash 幂等去重（sha256）+ 快讯标题近似去重。"""
from __future__ import annotations

import hashlib
from difflib import SequenceMatcher

from .cleaner import hash_key


def content_hash(stock_code: str, title: str, published_at: str) -> str:
    """课程要求的去重口径：sha256(代码|标题|发布日期前 10 位)。

    同一天同一标题只入库一次；不含 fetched_at，所以重复抓取不会产生新行。
    """
    key = f"{(stock_code or 'MARKET').strip()}|{(title or '').strip()}|{(published_at or '')[:10]}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def found_near_duplicate(
    title: str, indexed: list[tuple[int, str]], threshold: float = 0.9
) -> int | None:
    """返回与 title 近似重复的已存条目 id；无则 None。

    indexed 为 [(id, 归一化标题)]，长度差过大直接跳过以省比较开销。
    只用于快讯（同一事件常被改写重发），公告/研报标题本身唯一。
    """
    cur = hash_key(title)[:64]
    if not cur:
        return None
    for news_id, other in indexed:
        if abs(len(other) - len(cur)) > 8:
            continue
        if SequenceMatcher(None, cur, other).ratio() >= threshold:
            return news_id
    return None