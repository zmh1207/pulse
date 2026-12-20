"""SQLite 结构化存储：content_hash 唯一索引幂等去重，原文与清洗文本双字段。

表名与字段对齐课程任务书（stock_intel / stock_code / raw_content / clean_content / content_hash）。
"""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from .cleaner import hash_key

CST = timezone(timedelta(hours=8))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stock_intel (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    content_hash  TEXT NOT NULL UNIQUE,
    stock_code    TEXT NOT NULL,
    source        TEXT NOT NULL,
    title         TEXT NOT NULL,
    raw_content   TEXT NOT NULL DEFAULT '',
    clean_content TEXT NOT NULL DEFAULT '',
    summary       TEXT DEFAULT '',
    url           TEXT NOT NULL DEFAULT '',
    category      TEXT DEFAULT '',
    symbols       TEXT NOT NULL DEFAULT ',',
    weight        REAL DEFAULT 1.0,
    score         REAL DEFAULT 0,
    published_at  TEXT NOT NULL,
    fetched_at    TEXT NOT NULL,
    dup_count     INTEGER DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_intel_published ON stock_intel(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_intel_source ON stock_intel(source, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_intel_code ON stock_intel(stock_code);
CREATE INDEX IF NOT EXISTS idx_intel_symbols ON stock_intel(symbols);

CREATE TABLE IF NOT EXISTS stock_names (
    code       TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS source_status (
    source     TEXT PRIMARY KEY,
    label      TEXT,
    last_ok    TEXT,
    last_error TEXT,
    last_count INTEGER DEFAULT 0,
    total_ok   INTEGER DEFAULT 0,
    total_bad  INTEGER DEFAULT 0
);
"""


def _now() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


class NewsStore:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(_SCHEMA)
            self._conn.commit()
        self._migrate_legacy()

    # ---------- 兼容 v1.0 的 news 表 ----------
    def _migrate_legacy(self) -> None:
        """把旧 news 表的数据搬进 stock_intel（老部署升级时只跑一次）。"""
        with self._lock:
            has_old = self._conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='news'"
            ).fetchone()
            if not has_old:
                return
            if self._conn.execute("SELECT COUNT(*) AS c FROM stock_intel").fetchone()["c"]:
                return
            from .dedupe import content_hash

            rows = self._conn.execute("SELECT * FROM news").fetchall()
            for r in rows:
                code = ""
                for part in (r["symbols"] or "").split(","):
                    digits = "".join(ch for ch in part if ch.isdigit())
                    if len(digits) == 6:
                        code = digits
                        break
                h = content_hash(code or "MARKET", r["title"], r["published_at"])
                self._conn.execute(
                    """INSERT OR IGNORE INTO stock_intel
                       (content_hash, stock_code, source, title, raw_content, clean_content, summary,
                        url, category, symbols, weight, score, published_at, fetched_at, dup_count)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        h, code or "MARKET", r["source"], r["title"],
                        r["summary"] or "", r["summary"] or "", r["summary"] or "",
                        r["url"] or "", r["category"] or "", r["symbols"] or ",",
                        r["weight"] or 1.0, r["score"] or 0.0,
                        (r["published_at"] or "")[:16].replace("T", " "),
                        r["fetched_at"] or _now(), r["dup_count"] or 1,
                    ),
                )
            self._conn.commit()

    # ---------- 写入 ----------
    def recent_title_index(self, days: int = 7, limit: int = 400) -> list[tuple[int, str]]:
        since = (datetime.now(CST) - timedelta(days=days)).strftime("%Y-%m-%d")
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, title FROM stock_intel WHERE published_at >= ? ORDER BY published_at DESC LIMIT ?",
                (since, limit),
            ).fetchall()
        return [(r["id"], hash_key(r["title"])[:64]) for r in rows]

    def insert_many(self, items: list[dict]) -> dict:
        """INSERT OR IGNORE 幂等入库；返回本次新增与跳过条数。"""
        inserted = skipped = 0
        now = _now()
        with self._lock:
            for it in items:
                cur = self._conn.execute(
                    """INSERT OR IGNORE INTO stock_intel
                       (content_hash, stock_code, source, title, raw_content, clean_content, summary,
                        url, category, symbols, weight, score, published_at, fetched_at, dup_count)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (
                        it["content_hash"], it["stock_code"], it["source"], it["title"],
                        it.get("raw_content") or "", it.get("clean_content") or "",
                        it.get("summary") or "", it.get("url") or "", it.get("category") or "",
                        it.get("symbols_key") or ",", float(it.get("weight") or 1.0),
                        float(it.get("score") or 0.0), it["published_at"], now,
                    ),
                )
                if cur.rowcount == 1:
                    inserted += 1
                else:  # 已存在：只累加重复次数，不新增行
                    self._conn.execute(
                        "UPDATE stock_intel SET dup_count = dup_count + 1 WHERE content_hash = ?",
                        (it["content_hash"],),
                    )
                    skipped += 1
            self._conn.commit()
        return {"inserted": inserted, "skipped": skipped}

    def bump_duplicate(self, news_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE stock_intel SET dup_count = dup_count + 1 WHERE id = ?", (news_id,)
            )
            self._conn.commit()

    def remember_name(self, code: str, name: str) -> None:
        if not code or not name:
            return
        with self._lock:
            self._conn.execute(
                """INSERT INTO stock_names (code, name, updated_at) VALUES (?,?,?)
                   ON CONFLICT(code) DO UPDATE SET name = excluded.name, updated_at = excluded.updated_at""",
                (code, name, _now()),
            )
            self._conn.commit()

    def get_name(self, code: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT name FROM stock_names WHERE code = ?", (code,)
            ).fetchone()
        return row["name"] if row else None

    def mark_source(self, source: str, label: str, ok: bool, count: int = 0, error: str | None = None) -> None:
        now = _now()
        with self._lock:
            row = self._conn.execute(
                "SELECT source FROM source_status WHERE source = ?", (source,)
            ).fetchone()
            if row:
                self._conn.execute(
                    """UPDATE source_status SET label = ?, last_ok = ?, last_error = ?, last_count = ?,
                         total_ok = total_ok + ?, total_bad = total_bad + ? WHERE source = ?""",
                    (label, now if ok else "", (error or "")[:300], count,
                     1 if ok else 0, 0 if ok else 1, source),
                )
            else:
                self._conn.execute(
                    """INSERT INTO source_status
                       (source, label, last_ok, last_error, last_count, total_ok, total_bad)
                       VALUES (?,?,?,?,?,?,?)""",
                    (source, label, now if ok else "", (error or "")[:300], count,
                     1 if ok else 0, 0 if ok else 1),
                )
            self._conn.commit()

    def purge_old(self, days: int = 30) -> int:
        cutoff = (datetime.now(CST) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
        with self._lock:
            cur = self._conn.execute("DELETE FROM stock_intel WHERE published_at < ?", (cutoff,))
            self._conn.commit()
        return cur.rowcount or 0

    # ---------- 读取 ----------
    def _where(self, stock_code=None, keyword=None, source=None, name=None, symbols_key=None):
        sql, args = [" WHERE 1=1"], []
        if stock_code:
            if name:
                # 个股：本标的公告/研报 + 正文提到股票简称的快讯
                sql.append(" AND (stock_code = ? OR symbols LIKE ? OR title LIKE ? OR clean_content LIKE ?)")
                args += [stock_code, f"%,{symbols_key or stock_code},%", f"%{name}%", f"%{name}%"]
            else:
                sql.append(" AND (stock_code = ? OR symbols LIKE ?)")
                args += [stock_code, f"%,{symbols_key or stock_code},%"]
        if keyword:
            sql.append(" AND (title LIKE ? OR clean_content LIKE ?)")
            args += [f"%{keyword}%", f"%{keyword}%"]
        if source and source != "all":
            sql.append(" AND source = ?")
            args.append(source)
        return "".join(sql), args

    def query(
        self,
        stock_code: str | None = None,
        keyword: str | None = None,
        source: str | None = None,
        sort: str = "time",
        limit: int = 20,
        offset: int = 0,
        name: str | None = None,
    ) -> list[dict]:
        where, args = self._where(stock_code, keyword, source, name)
        order = "score DESC, published_at DESC" if sort == "hot" else "published_at DESC, score DESC"
        sql = f"SELECT * FROM stock_intel{where} ORDER BY {order} LIMIT ? OFFSET ?"
        with self._lock:
            rows = self._conn.execute(sql, args + [limit, offset]).fetchall()
        return [dict(r) for r in rows]

    def count(self, stock_code=None, keyword=None, source=None, name=None) -> int:
        where, args = self._where(stock_code, keyword, source, name)
        with self._lock:
            return int(self._conn.execute(f"SELECT COUNT(*) AS c FROM stock_intel{where}", args).fetchone()["c"])

    def stats(self) -> dict:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) AS c FROM stock_intel").fetchone()["c"]
            dup = self._conn.execute("SELECT COALESCE(SUM(dup_count - 1), 0) AS c FROM stock_intel").fetchone()["c"]
            by_source = {
                r["source"]: r["c"]
                for r in self._conn.execute("SELECT source, COUNT(*) AS c FROM stock_intel GROUP BY source").fetchall()
            }
            latest = self._conn.execute("SELECT MAX(published_at) AS t FROM stock_intel").fetchone()["t"]
            status = [dict(r) for r in self._conn.execute("SELECT * FROM source_status").fetchall()]
        return {
            "total": total,
            "duplicates_removed": dup,
            "by_source": by_source,
            "latest_published_at": latest,
            "sources": status,
        }