#!/usr/bin/env python3
"""命令行适配器：python adapter.py 600519

一条命令完成「抓取 → 清洗 → 去重 → 入库 → 打印」，用于验收与排查。
输出每条记录包含：标题、发布时间、原始链接、原始正文（截断展示）、清洗后正文。

用法：
    python adapter.py 600519              # 抓该股公告/研报 + 全市场快讯
    python adapter.py 600519 --limit 20
    python adapter.py 回购 --limit 0      # 关键词：只刷新快讯池并检索
    python adapter.py 600519 --json       # 纯 JSON 输出，便于管道处理
    python adapter.py 600519 --list 30    # 不抓取，只读库
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.news.cleaner import normalize_code  # noqa: E402
from app.news.service import service  # noqa: E402
from app.news.symbols import to_market_and_code  # noqa: E402


def _preview(text: str, limit: int = 300) -> str:
    text = (text or "").replace("\n", " ").strip()
    return text if len(text) <= limit else text[:limit] + f" …（共 {len(text)} 字，已截断）"


def main() -> int:
    parser = argparse.ArgumentParser(description="Pulse 场外信息抓取适配器")
    parser.add_argument("query", help="股票代码（600519 / 600519.SH）或关键词（回购）")
    parser.add_argument("--limit", type=int, default=20, help="单个源抓取条数上限")
    parser.add_argument("--list", type=int, default=0, help="只读库并展示 N 条，不发起抓取")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    query = args.query.strip()
    market, code = to_market_and_code(query)

    if args.list:
        fetched = {"fetched": 0, "inserted": 0, "skipped": 0}
    else:
        fetched = service.refresh_query(query, limit=args.limit)

    data = service.list_news(
        symbol=query if market else None,
        keyword=None if market else query,
        sort="time",
        limit=args.list or 20,
    )
    items = data["items"]

    if args.json:
        print(json.dumps({"fetch": fetched, "total": data["total"], "items": items},
                         ensure_ascii=False, indent=2))
        return 0

    print("=" * 78)
    print(f"查询：{query}    标的：{code or '关键词检索'}    库内命中：{data['total']} 条")
    print(f"本次抓取：fetched={fetched.get('fetched', 0)}  "
          f"inserted={fetched.get('inserted', 0)}  skipped={fetched.get('skipped', 0)}")
    for key, res in (fetched.get("sources") or {}).items():
        flag = "OK  " if res.get("ok") else "FAIL"
        print(f"  [{flag}] {key:<8} 抓取 {res.get('fetched', 0):>3} 条，新增 {res.get('inserted', 0):>3}，"
              f"跳过 {res.get('skipped', 0):>3}" + (f" 错误：{res.get('error')}" if res.get("error") else ""))
    print("=" * 78)

    if not items:
        print("没有匹配的场外信息，换个代码或关键词试试。")
        return 0

    for idx, it in enumerate(items, 1):
        print(f"\n[{idx}] {it['title']}")
        print(f"    发布时间：{it['published_at']}")
        print(f"    来源标的：{it['stock_code']}    来源：{it['source_label']}")
        print(f"    原始链接：{it['url']}")
        print(f"    原始正文：{_preview(it['raw_content'])}")
        print(f"    清洗文本：{_preview(it['clean_content'], 160)}")
    print(f"\n共 {len(items)} 条（库内 {data['total']} 条）。重复执行本命令，inserted 应为 0。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())