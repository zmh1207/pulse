# Pulse API 契约（v1）

前端唯一感知的数据契约。任何后端实现（Mock / AKShare / yfinance）都必须返回同一结构，前端不随数据源变化。

Base URL：本地 `http://127.0.0.1:8000/api/v1`，线上 `https://<render-domain>/api/v1`

---

## 1. `GET /health`

```json
{
  "status": "ok",
  "data_source": "mock",
  "timestamp": "2026-12-02T14:40:49.913676+00:00"
}
```

## 2. `GET /stocks/search?q=<keyword>&limit=8`

`q` 支持代码、中文名、拼音（如 `腾讯`、`tencent`、`sz399001`）。

```json
{
  "items": [
    { "symbol": "00700.HK", "name": "腾讯控股", "market": "HK", "exchange": "HKEX" }
  ]
}
```

## 3. `GET /stocks/{symbol}/quote`

```json
{
  "symbol": "SZ399001",
  "name": "深证成指",
  "exchange": "SZSE",
  "currency": "CNY",
  "price": 10162.10,
  "change": 66.56,
  "change_pct": 0.66,
  "open": 10093.48,
  "prev_close": 10095.54,
  "high": 10233.37,
  "low": 10020.22,
  "volume": 627519015,
  "turnover": 6376910982332.0,
  "pe": null,
  "market_cap": null,
  "is_mock": true,
  "timestamp": "2026-12-02T14:40:49.933621+00:00"
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `price` / `change` / `change_pct` | number | 最新价、涨跌额、涨跌幅（%） |
| `open` / `prev_close` / `high` / `low` | number | 盘口四价 |
| `volume` | int | 成交量（股 / 手，由数据源决定） |
| `turnover` | number | 成交额（本币） |
| `pe` / `market_cap` | number \| null | 指数返回 `null`；`market_cap` 单位为「亿」 |
| `is_mock` | bool | 前端据此显示 `MOCK DATA` 标识 |

## 4. `GET /stocks/{symbol}/history?range=1D|5D|1M|1Y`

```json
{
  "symbol": "SZ399001",
  "range": "1D",
  "points": [
    { "time": 1796203800, "open": 10093.48, "high": 10094.12, "low": 10090.30, "close": 10091.02, "volume": 5241332 }
  ]
}
```

- `1D` / `5D`：`time` 为 Unix 秒（UTC-naive，图表刻度显示交易所本地时间），分钟级 OHLCV。
- `1M` / `1Y`：`time` 为 `YYYY-MM-DD` 字符串，日线 OHLCV。
- 该数组可直接喂给 Lightweight Charts 的 `setData()`：面积图取 `{time, value: close}`，K 线取完整 OHLC。

## 5. `GET /stocks/watchlist`（前端自选条使用）

返回 `QuoteOut[]`，默认 8 个标的：`SZ399001`、`SH000001`、`AAPL`、`NVDA`、`TSLA`、`00700.HK`、`GDAXI`、`^GSPC`。

---

## 错误约定

| 场景 | 状态码 | 响应 |
| --- | --- | --- |
| 参数非法（如 `range` 不在枚举内） | 422 | FastAPI 标准校验错误 |
| 未知路径 | 404 | `{"detail": "Not Found"}` |
| 数据源异常 | 500 | `{"detail": "quote failed: ..."}`；真实数据源异常时适配器会自动降级到 Mock |

## 未知代码策略

任意未收录的代码（如 `MYCO`）不会报错：Mock 适配器以代码哈希为随机种子，生成价格、盘口与完整 K 线，保证「输入什么都能出图」的演示体验。

---

## 6. 场外信息（v1.1 新增）

### 6.1 `GET /news?symbol=&q=&source=&limit=&offset=`

- `symbol`：A 股代码，支持 `600519.SH` / `SH600519` / `600519` 三种写法；返回该标的公告、研报，以及正文提到该股票简称的快讯。
- `q`：关键词，命中标题或摘要即返回（与 `symbol` 同传时取交集）。
- `source`：`eastmoney_ann` / `eastmoney_report` / `sina_flash`。

```json
{
  "symbol": "600519.SH",
  "symbol_key": "sh600519",
  "keyword": null,
  "total": 30,
  "items": [
    {
      "id": 42,
      "source": "eastmoney_report",
      "source_label": "东财研报",
      "title": "利润略超预期，盈利筑底企稳",
      "summary": "中邮证券",
      "url": "https://data.eastmoney.com/report/zw_stock.jshtml?infocode=AP202611191831864270",
      "category": "买入",
      "published_at": "2026-11-19T00:00:00+08:00",
      "symbols": ["sh600519"],
      "score": 2.31,
      "dup_count": 1
    }
  ]
}
```

### 6.2 `GET /news/hot?limit=12`

全市场快讯，按热度分降序：`{ "total": 89, "items": [...] }`，条目结构与 6.1 相同。

### 6.3 `GET /news/stats`

```json
{
  "total": 89,
  "duplicates_removed": 70,
  "by_source": { "eastmoney_ann": 40, "sina_flash": 49 },
  "latest_published_at": "2026-12-09T18:47:40+08:00",
  "sources": [
    { "source": "sina_flash", "label": "新浪快讯", "last_ok": "2026-12-09T18:48:04+08:00", "last_error": "", "last_count": 50, "total_ok": 3, "total_bad": 0 }
  ],
  "ttl_seconds": 180,
  "scheduler_alive": true
}
```

### 6.4 `POST /news/refresh?symbol=`

手动抓取一次。返回各源结果：

```json
{
  "flash": { "source": "sina_flash", "ok": true, "fetched": 50, "inserted": 3, "duplicated": 47 },
  "symbol": { "ok": true, "symbol": "600519.SH", "fetched": 30, "inserted": 0, "duplicated": 30, "sources": { "ann": { "...": "..." }, "report": { "...": "..." } } }
}
```

## 7. 场外信息（v1.2，课程任务书契约）

v1.2 新增一组不带 `/v1` 前缀的契约接口，字段名与任务书完全一致，便于验收脚本直接调用；`/api/v1/news/*` 继续保留给页面使用（字段更全，多 `source_label`、`score`、`dup_count` 等辅助字段）。

### 7.1 `GET /api/intel?query=&source=&sort=&limit=&offset=`

`query` 可为 6 位代码（`600519`）、带交易所的代码（`600519.SH` / `SH600519`）或关键词（`回购`）；留空为全市场。

```json
{
  "total": 30,
  "items": [
    {
      "id": 51,
      "stock_code": "600519",
      "source": "eastmoney_ann",
      "title": "贵州茅台2026年中期利润分配方案公告",
      "raw_content": "贵州茅台:贵州茅台2026年中期利润分配方案公告",
      "clean_content": "贵州茅台2026年中期利润分配方案公告（分配预案）",
      "url": "https://data.eastmoney.com/notices/detail/600519/AN202611271832113728.html",
      "published_at": "2026-11-27 17:35"
    }
  ]
}
```

`source` 取值 `all` / `eastmoney_ann` / `eastmoney_report` / `sina_flash`；`sort` 取值 `time` / `hot`。

纯市场快讯没有唯一标的，`stock_code` 记为 `MARKET`；关联到具体个股的快讯则写入该 6 位代码。

### 7.2 `POST /api/intel/fetch`

请求体：

```json
{ "query": "600519", "limit": 20 }
```

响应（`fetched` 为本次抓到的原始条数，`inserted` 为清洗去重后新入库条数，`skipped` 为被唯一索引或近似去重拦下的条数）：

```json
{ "query": "600519", "fetched": 80, "inserted": 80, "skipped": 0 }
```

连跑两次，第二次返回 `inserted: 0`，`skipped` 等于 `fetched`。

### 7.3 数据表 `stock_intel`

| 字段 | 说明 |
| --- | --- |
| `id` | 自增主键 |
| `content_hash` | `sha256(stock_code + "|" + title + "|" + published_at[:10])`，`UNIQUE` |
| `stock_code` | 6 位代码，纯市场快讯为 `MARKET` |
| `source` | `eastmoney_ann` / `eastmoney_report` / `sina_flash` |
| `title` | 清洗后标题 |
| `raw_content` | 原始未清洗文本（保留 HTML 实体、`【】` 前缀、重复股票名等噪点） |
| `clean_content` | 清洗后正文 |
| `url` | 原始链接（公告/研报详情页、快讯原文） |
| `published_at` | `YYYY-MM-DD HH:MM`（东八区，不带 T 与时区后缀） |
| `dup_count` | 该指纹被重复命中的次数 |

写入语句固定为 `INSERT OR IGNORE`，重复条目只累加 `dup_count`，不新增行。

## 8. 行情与技术指标（v1.3，真实数据）

统一前缀 `/api/v1/market`。所有响应都带 `source`（`tencent` / `mock`）与 `is_real`；`is_real=false` 时前端显示橙色「模拟数据」提示，字段结构不变。

### 8.1 `GET /api/v1/market/klines`

| 参数 | 取值 | 默认 |
| --- | --- | --- |
| `symbol` | `600519` / `600519.SH` / `SH600519` | `600519` |
| `period` | `day` / `week` / `month` | `day` |
| `adjust` | `qfq`（前复权）/ `hfq` / `none` | `qfq` |
| `limit` | 30–800 | `120` |

```json
{
  "symbol": "600519.SH", "code": "600519", "name": "贵州茅台",
  "period": "day", "adjust": "qfq", "source": "tencent", "is_real": true,
  "updated_at": "2026-12-17T17:52:31+08:00",
  "points": [{
    "date": "2026-12-17", "open": 1508.0, "high": 1524.1, "low": 1506.06, "close": 1512.0,
    "volume": 2392800, "amount": 3616600000, "pct": -0.13,
    "ma5": 1526.56, "ma10": 1510.2, "ma20": 1497.18, "ma60": 1402.7,
    "boll_up": 1554.75, "boll_mid": 1497.18, "boll_low": 1439.61,
    "dif": 28.073, "dea": 31.076, "macd": -6.006,
    "rsi6": 48.41, "rsi12": 57.29, "rsi24": 60.04,
    "kdj_k": 42.1, "kdj_d": 51.3, "kdj_j": 23.7, "atr": 29.5,
    "vol_ratio": 0.72
  }],
  "signals": [{ "date": "2026-04-17", "type": "volume_spike", "label": "放量 2.4×", "price": 1379.216 }],
  "summary": {
    "macd_state": "空头（DIF 下穿 DEA）", "boll_pos": "中轨上方",
    "atr_pct": 1.95, "limit_ratio": 0.1, "high_60": 1558.73, "low_60": 1228.1
  }
}
```

`signals[].type` 取值 `volume_spike`（量比 ≥ 2.0）/ `limit_up` / `limit_down`，每根 K 线内的一级标记同时写入该点的 `flags` 数组。

### 8.2 `GET /api/v1/market/minute?symbol=`

```json
{
  "symbol": "600519.SH", "name": "贵州茅台", "date": "20261217",
  "pre_close": 1514.02, "source": "tencent", "is_real": true,
  "points": [{ "time": "09:30", "price": 1508.0, "avg": 1509.1, "volume": 12000, "amount": 18100000, "cum_volume": 12000 }],
  "summary": {
    "last": 1512.0, "avg": 1512.61, "pct": -0.13, "amount_total": 3619373821.58,
    "inflow": 1358589931.28, "outflow": 2260783890.3, "net": -902193959.02
  }
}
```

`volume` 为分钟增量，`cum_volume` 为累计量（原接口即累计口径），前端提示框用累计量。

### 8.3 `GET /api/v1/market/flow?symbol=`

```json
{
  "symbol": "600519.SH", "name": "贵州茅台", "source": "sina", "is_real": true,
  "tiers": [
    { "key": "r0", "label": "超大单", "inflow": 1830000000, "outflow": 700000000, "net": 1130000000 },
    { "key": "r1", "label": "大单", "inflow": 900000000, "outflow": 1610000000, "net": -710000000 }
  ],
  "unit": "元",
  "main_net": 42347605.3, "retail_net": -114140000, "total_net": -71792394.7,
  "updated_at": "2026-12-17T17:52:31+08:00"
}
```

`main_net = 超大单 + 大单`，`retail_net = 中单 + 小单`，单位为元。

### 8.4 `GET /api/v1/market/compare?symbol=&period=&limit=`

```json
{
  "symbol": "600519.SH", "name": "贵州茅台", "source": "tencent", "is_real": true,
  "stock": { "change_pct": 26.89, "points": [{ "date": "2026-09-18", "value": 0.0 }] },
  "benchmarks": [{
    "code": "sh000001", "name": "上证指数", "change_pct": -9.45,
    "points": [{ "date": "2026-09-18", "value": 0.0 }]
  }],
  "excess_pct": 40.41
}
```

`points[].value` 是相对区间首日的归一化收益率（%），`excess_pct = 个股 - 上证`。

### 8.5 `GET /api/v1/market/overview`

`items[]` 固定为 `上证指数 / 深证成指 / 创业板指 / 沪深300`，字段 `{ code, symbol, name, price, change, change_pct }`，前端 60s 轮询。

### 8.6 `GET /api/v1/market/search?q=&limit=`

返回 `{ items: [{ symbol, code, name, market, exchange }], source }`，用于搜索框联想与代码纠错。
