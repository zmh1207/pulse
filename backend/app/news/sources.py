"""真实场外信息源适配：东方财富个股公告 / 个股研报、新浪财经 7×24 快讯。

只用标准库（urllib），无需额外依赖与密钥。
每条记录统一返回：stock_code（6 位）、title、raw_content（原文）、clean_content（清洗后）、
url、published_at（YYYY-MM-DD HH:MM）、source、category、symbols、weight。
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timedelta, timezone

from .cleaner import clean_text, normalize_time, split_title_body, summarize

CST = timezone(timedelta(hours=8))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"

SOURCE_LABELS = {
    "eastmoney_ann": "东财公告",
    "eastmoney_report": "东财研报",
    "sina_flash": "新浪快讯",
}


class SourceError(RuntimeError):
    pass


def _get_json(url: str, timeout: float = 8.0, headers: dict | None = None, retries: int = 2):
    """带重试的 GET：东财 WAF 会偶发返回 567，换一套请求头重试通常即可恢复。"""
    import time as _time

    base_headers = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Connection": "close",
    }
    base_headers.update(headers or {})
    variants = [base_headers, {**base_headers, "Referer": "https://data.eastmoney.com/"}]
    last_exc: Exception | None = None
    raw: bytes | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers=variants[attempt % len(variants)])
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            break
        except Exception as exc:  # 网络不可达 / 超时 / 4xx5xx
            last_exc = exc
            _time.sleep(0.4 * (attempt + 1))
    if raw is None:
        raise SourceError(f"{type(last_exc).__name__}: {last_exc}") from last_exc
    text = raw.decode("utf-8", "replace").strip()
    if text.startswith("(") or text.startswith("["):  # jsonp 兜底
        text = text[1:-1] if text.startswith("(") else text
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SourceError(f"返回内容非 JSON：{text[:80]}") from exc


def _dedupe_repeat_name(title: str, stock_name: str) -> str:
    """「贵州茅台:贵州茅台2026年…公告」→「贵州茅台2026年…公告」，去掉重复的股票名前缀。"""
    t = (title or "").strip()
    if ":" in t or "：" in t:
        head, _, rest = t.replace("：", ":").partition(":")
        if head.strip() == (stock_name or head).strip() and rest.strip().startswith(head.strip()):
            t = rest.strip()
        elif head.strip() == (stock_name or "").strip():
            t = rest.strip()
    return t.strip()


def fetch_eastmoney_announcements(code: str, market: str, limit: int = 20) -> list[dict]:
    """东方财富个股公告列表（已清洗 + 原文留存）。"""
    url = (
        "https://np-anotice-stock.eastmoney.com/api/security/ann"
        f"?sr=-1&page_size={limit}&page_index=1&ann_type=A&client_source=web&stock_list={code}"
    )
    # 注意：东财 WAF（状态码 567）会拒绝带第三方 Referer 的请求，这里只带自家来源
    data = _get_json(url, headers={"Referer": "https://data.eastmoney.com/"})
    rows = ((data.get("data") or {}).get("list")) or []
    out: list[dict] = []
    for row in rows:
        raw_title = (row.get("title") or "").strip()
        if not raw_title:
            continue
        art = row.get("art_code") or ""
        codes = row.get("codes") or []
        stock_name = (codes[0].get("short_name") if codes else "") or ""
        names = [c.get("column_name") for c in (row.get("columns") or []) if c.get("column_name")]
        category = names[0] if names else "公告"
        # display_time 是实际发布时刻，比 notice_date（常为 00:00:00）更精确
        published = normalize_time(row.get("display_time") or row.get("notice_date"))
        title = _dedupe_repeat_name(raw_title, stock_name)
        clean = clean_text(f"{title}（{category}）")
        out.append(
            {
                "stock_code": code,
                "source": "eastmoney_ann",
                "title": title,
                "raw_content": raw_title,
                "clean_content": clean,
                "summary": summarize("；".join(names)) if names else "",
                "url": f"https://data.eastmoney.com/notices/detail/{code}/{art}.html" if art else "",
                "published_at": published,
                "category": category,
                "symbols": f"{market}{code}",
                "stock_name": stock_name,
                "weight": 1.0,
            }
        )
    return out


def fetch_eastmoney_reports(code: str, market: str, limit: int = 10) -> list[dict]:
    """东方财富个股研报（近 180 天）：标题 + 机构 + 评级。"""
    end = datetime.now(CST)
    begin = end - timedelta(days=180)
    url = (
        "https://reportapi.eastmoney.com/report/list"
        "?industryCode=*&industry=*&rating=&ratingChange="
        f"&beginTime={begin:%Y-%m-%d}&endTime={end:%Y-%m-%d}"
        f"&pageSize={limit}&pageNo=1&qType=0&code={code}"
    )
    data = _get_json(url, headers={"Referer": "https://data.eastmoney.com/report/"})
    rows = data.get("data") or []
    out: list[dict] = []
    for row in rows:
        raw_title = (row.get("title") or "").strip()
        if not raw_title:
            continue
        org = (row.get("orgSName") or row.get("orgName") or "").strip()
        rating = (row.get("emRatingName") or "").strip()
        info = row.get("infoCode") or ""
        out.append(
            {
                "stock_code": code,
                "source": "eastmoney_report",
                "title": clean_text(raw_title),
                "raw_content": f"《{raw_title}》 {org} {rating}",
                "clean_content": clean_text(f"{raw_title}｜{org}"),
                "summary": org,
                "url": f"https://data.eastmoney.com/report/zw_stock.jshtml?infocode={info}"
                if info
                else "https://data.eastmoney.com/report/",
                "published_at": normalize_time(row.get("publishDate")),
                "category": rating or "研报",
                "symbols": f"{market}{code}",
                "stock_name": (row.get("stockName") or "").strip(),
                "weight": 1.1,
            }
        )
    return out


def fetch_sina_flash(limit: int = 50) -> list[dict]:
    """新浪财经 7×24 快讯；ext.stocks 给出关联标的，可用于个股映射。"""
    url = (
        "https://zhibo.sina.com.cn/api/zhibo/feed"
        f"?page=1&page_size={limit}&zhibo_id=152&tag_id=0&dire=f&dpc=1"
    )
    data = _get_json(url)
    feed = (((data.get("result") or {}).get("data") or {}).get("feed") or {})
    rows = feed.get("list") or []
    out: list[dict] = []
    for row in rows:
        raw = row.get("rich_text") or ""
        title, body = split_title_body(raw)
        if not title:
            continue
        tags = row.get("tag") or []
        tag_names = [t.get("name") for t in tags if isinstance(t, dict) and t.get("name")]
        symbols: list[str] = []
        codes: list[str] = []
        ext = row.get("ext") or {}
        if isinstance(ext, str):
            try:
                ext = json.loads(ext)
            except json.JSONDecodeError:
                ext = {}
        for stk in (ext.get("stocks") or []) if isinstance(ext, dict) else []:
            if isinstance(stk, dict) and stk.get("market") == "cn" and stk.get("symbol"):
                sym = str(stk["symbol"]).lower()
                symbols.append(sym)
                digits = "".join(ch for ch in sym if ch.isdigit())
                if len(digits) == 6:
                    codes.append(digits)
        out.append(
            {
                # 个股相关快讯归到该股代码；纯市场快讯用 MARKET 占位
                "stock_code": codes[0] if codes else "MARKET",
                "source": "sina_flash",
                "title": title,
                "raw_content": raw,           # 保留原始富文本，前端「原始」视图直接对比
                "clean_content": clean_text(body or title),
                "summary": summarize(body or title),
                "url": row.get("docurl") or "https://finance.sina.com.cn/7x24/",
                "published_at": normalize_time(row.get("create_time")),
                "category": tag_names[0] if tag_names else "快讯",
                "symbols": ",".join(dict.fromkeys(symbols)),
                "stock_name": "",
                "weight": 0.9,
            }
        )
    return out