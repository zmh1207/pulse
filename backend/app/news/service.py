"""场外信息服务：抓取编排、清洗去重入库、打分排序、缓存与定时任务。"""
from __future__ import annotations

import math
import os
import sys
import threading
import time
from datetime import datetime

from .cleaner import hash_key, is_noise, normalize_code
from .dedupe import content_hash, found_near_duplicate
from .sources import (
    SOURCE_LABELS,
    SourceError,
    fetch_eastmoney_announcements,
    fetch_eastmoney_reports,
    fetch_sina_flash,
)
from .store import CST, NewsStore
from .symbols import to_exchange_symbol, to_market_and_code

DEFAULT_SYMBOLS = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH", "000858.SZ"]


def _age_hours(published_at: str) -> float:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(published_at, fmt).replace(tzinfo=CST)
            return max(0.0, (datetime.now(CST) - dt).total_seconds() / 3600.0)
        except (ValueError, TypeError):
            continue
    return 999.0


def _score(item: dict) -> float:
    """热度分：来源权重 + 时效衰减 + 关联标的数量。"""
    recency = math.exp(-_age_hours(item["published_at"]) / 48.0)
    symbols_bonus = min(0.3, 0.05 * len([s for s in (item.get("symbols") or "").split(",") if s]))
    return round(float(item.get("weight") or 1.0) * 1.5 + recency + symbols_bonus, 4)


class NewsService:
    def __init__(self, db_path: str | None = None, ttl: int = 180):
        default_db = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "data",
            "news.db",
        )
        self.store = NewsStore(db_path or os.getenv("NEWS_DB") or default_db)
        self.ttl = max(60, int(os.getenv("NEWS_TTL", ttl)))
        self._lock = threading.RLock()  # 抓取编排会嵌套调用，必须可重入
        self._last: dict[str, float] = {}
        self._scheduler: threading.Thread | None = None
        self._stop = threading.Event()

    # ---------- 抓取 ----------
    def _persist(self, raw_items: list[dict]) -> dict:
        """清洗后幂等入库：content_hash 精确去重 + 快讯近似去重。"""
        seen = self.store.recent_title_index()
        prepared: list[dict] = []
        near_skipped = 0
        for item in raw_items:
            title = (item.get("title") or "").strip()
            if is_noise(title):
                continue
            # 近似去重只用于快讯（同一事件常被改写重发）；公告/研报标题本身唯一
            if item["source"] == "sina_flash":
                hit = found_near_duplicate(title, seen)
                if hit is not None and hit > 0:
                    self.store.bump_duplicate(hit)
                    near_skipped += 1
                    continue
            symbols = [s for s in (item.get("symbols") or "").split(",") if s]
            code = item.get("stock_code") or "MARKET"
            prepared.append(
                {
                    **item,
                    "title": title,
                    "stock_code": code,
                    "content_hash": content_hash(code, title, item.get("published_at") or ""),
                    "symbols_key": "," + ",".join(symbols) + "," if symbols else ",",
                    "score": _score(item),
                }
            )
            if item.get("stock_name") and code != "MARKET":
                self.store.remember_name(code, item["stock_name"])
            seen.append((-1, hash_key(title)[:64]))
        result = self.store.insert_many(prepared)
        result["cleaned"] = len(prepared)
        result["near_skipped"] = near_skipped
        result["skipped"] = result.get("skipped", 0) + near_skipped
        return result

    def _refresh_one(self, source: str, fn, *args, **kwargs) -> dict:
        """单源抓取：成功落库，失败只记录状态，不影响其他源。"""
        try:
            raw = fn(*args, **kwargs)
        except SourceError as exc:
            self.store.mark_source(source, SOURCE_LABELS[source], False, 0, str(exc))
            return {"source": source, "ok": False, "error": str(exc), "fetched": 0, "inserted": 0, "skipped": 0}
        except Exception as exc:  # 解析异常同样降级处理
            self.store.mark_source(source, SOURCE_LABELS[source], False, 0, f"{type(exc).__name__}: {exc}")
            return {"source": source, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                    "fetched": 0, "inserted": 0, "skipped": 0}
        res = self._persist(raw)
        self.store.mark_source(source, SOURCE_LABELS[source], True, len(raw))
        return {"source": source, "ok": True, "fetched": len(raw), **res}

    def refresh_hot(self, limit: int = 50) -> dict:
        result = self._refresh_one("sina_flash", fetch_sina_flash, limit=limit)
        if result.get("ok"):
            self._last["hot"] = time.time()
        return result

    def refresh_symbol(self, symbol: str, limit: int = 20) -> dict:
        market, code = to_market_and_code(symbol)
        if not market:
            return {"ok": False, "error": "暂只支持 A 股代码", "sources": {},
                    "fetched": 0, "inserted": 0, "skipped": 0}
        sources = {
            "ann": self._refresh_one("eastmoney_ann", fetch_eastmoney_announcements, code, market, limit=limit),
            "report": self._refresh_one("eastmoney_report", fetch_eastmoney_reports, code, market, limit=10),
        }
        self._last[f"sym:{code}"] = time.time()
        return {
            "ok": any(v.get("ok") for v in sources.values()),
            "symbol": symbol,
            "stock_code": code,
            "fetched": sum(v.get("fetched", 0) for v in sources.values()),
            "inserted": sum(v.get("inserted", 0) for v in sources.values()),
            "skipped": sum(v.get("skipped", 0) for v in sources.values()),
            "sources": sources,
        }

    def refresh_query(self, query: str, limit: int = 20) -> dict:
        """按「股票代码或关键词」抓一次，供 /api/intel/fetch 与命令行工具使用。"""
        q = (query or "").strip()
        if not q:
            return {"query": q, "fetched": 0, "inserted": 0, "skipped": 0, "sources": {}}
        market, code = to_market_and_code(q)
        if market:
            hot = self.refresh_hot()
            res = self.refresh_symbol(q, limit=limit)
            return {
                "query": q,
                "stock_code": code,
                "fetched": res["fetched"] + hot.get("fetched", 0),
                "inserted": res["inserted"] + hot.get("inserted", 0),
                "skipped": res["skipped"] + hot.get("skipped", 0),
                "sources": {**res.get("sources", {}), "flash": hot},
            }
        # 关键词：只刷新快讯池，然后在库里按关键词检索
        hot = self.refresh_hot()
        return {
            "query": q,
            "stock_code": "",
            "fetched": hot.get("fetched", 0),
            "inserted": hot.get("inserted", 0),
            "skipped": hot.get("skipped", 0),
            "sources": {"flash": hot},
        }

    def _stale(self, key: str) -> bool:
        return time.time() - self._last.get(key, 0) > self.ttl

    def ensure_symbol(self, symbol: str) -> None:
        market, code = to_market_and_code(symbol)
        if not market:
            return
        if self._stale(f"sym:{code}"):
            with self._lock:
                if self._stale(f"sym:{code}"):
                    self.refresh_symbol(symbol)
                    self.ensure_hot()

    def ensure_hot(self) -> None:
        if self._stale("hot"):
            with self._lock:
                if self._stale("hot"):
                    self.refresh_hot()

    # ---------- 查询 ----------
    def list_news(
        self,
        symbol: str | None = None,
        keyword: str | None = None,
        source: str | None = None,
        sort: str = "time",
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        code = normalize_code(symbol) if symbol else ""
        stock_code = code if code and to_market_and_code(symbol)[0] else None
        if symbol and not stock_code and not keyword:
            keyword = symbol  # 美股/指数：退化为文本检索
        if stock_code:
            self.ensure_symbol(symbol)
        if keyword:
            self.ensure_hot()
        name = self.store.get_name(code) if code else None
        items = self.store.query(
            stock_code=stock_code, keyword=keyword, source=source,
            sort=sort, limit=limit, offset=offset, name=name,
        )
        total = self.store.count(stock_code=stock_code, keyword=keyword, source=source, name=name)
        return {
            "symbol": symbol,
            "stock_code": stock_code or "",
            "keyword": keyword,
            "sort": sort,
            "total": total,
            "items": [self._shape(i) for i in items],
        }

    def hot(self, limit: int = 12, source: str | None = None, sort: str = "hot") -> dict:
        self.ensure_hot()
        items = self.store.query(source=source, sort=sort, limit=limit)
        return {"total": self.store.count(source=source), "items": [self._shape(i) for i in items]}

    def stats(self) -> dict:
        data = self.store.stats()
        data["ttl_seconds"] = self.ttl
        data["scheduler_alive"] = bool(self._scheduler and self._scheduler.is_alive())
        return data

    @staticmethod
    def _shape(row: dict) -> dict:
        """统一输出：课程契约字段 + 网页需要的辅助字段。"""
        return {
            "id": row["id"],
            "stock_code": row["stock_code"],
            "source": row["source"],
            "source_label": SOURCE_LABELS.get(row["source"], row["source"]),
            "title": row["title"],
            "raw_content": row["raw_content"],
            "clean_content": row["clean_content"],
            "summary": row["summary"],
            "url": row["url"],
            "category": row["category"],
            "published_at": row["published_at"],
            "symbols": [s for s in (row["symbols"] or "").split(",") if s],
            "score": round(float(row["score"] or 0), 3),
            "dup_count": row["dup_count"],
        }

    # ---------- 定时任务 ----------
    def start_scheduler(self, interval: int | None = None, symbols: list[str] | None = None) -> None:
        if self._scheduler and self._scheduler.is_alive():
            return
        gap = int(os.getenv("NEWS_INTERVAL", interval or 600))
        watch = symbols or [s for s in os.getenv("NEWS_SYMBOLS", ",".join(DEFAULT_SYMBOLS)).split(",") if s]

        def loop() -> None:
            time.sleep(2)  # 让服务先起来，避免阻塞启动
            while not self._stop.is_set():
                try:
                    self.refresh_hot()
                    for sym in watch[:8]:
                        self.refresh_symbol(sym)
                    self.store.purge_old(30)
                except Exception as exc:  # 后台任务不允许把进程带崩
                    print(f"[news] scheduler error: {exc}", file=sys.stderr)
                self._stop.wait(gap)

        self._scheduler = threading.Thread(target=loop, name="news-scheduler", daemon=True)
        self._scheduler.start()

    def stop_scheduler(self) -> None:
        self._stop.set()


service = NewsService()