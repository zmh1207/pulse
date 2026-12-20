# Pulse · 暗黑扁平行情终端

用苹果官网的扁平留白语言，重构一个极简股票行情页。前后端彻底分离：前端只认 JSON 契约，后端通过适配器在 Mock 与真实行情之间切换。

![桌面预览](docs/preview-desktop.png)

## 技术栈

| 层 | 实现 |
| --- | --- |
| 前端 | React 19 + Vite 6 + Tailwind CSS 3 + TradingView Lightweight Charts 4 |
| 后端 | FastAPI + Pydantic v2 + Uvicorn（三层：Router → Service → DataAdapter） |
| 部署 | Vercel（前端） + Render（后端，`render.yaml` 蓝图）/ Docker 单容器 |
| 数据 | 行情默认 `DATA_SOURCE=auto`（腾讯行情直连 + Mock 兜底，零第三方依赖）；场外信息走真实公开接口（东财公告/研报 + 新浪 7×24 快讯） |

## 目录结构

```
stock-pulse/
├── frontend/                 # Vercel 部署根目录
│   ├── src/components/       # SearchBar / PriceHero / StockChart / MetricsGrid / WatchlistBar / NewsFeed
│   ├── src/services/api.js   # VITE_API_BASE_URL + 超时 + 重试
│   ├── src/styles/tokens.css # 设计 Token（颜色/发丝线/信号色）
│   ├── vercel.json
│   └── package.json
├── backend/                  # Render 部署根目录
│   ├── app/main.py           # FastAPI 入口 + CORS + 静态托管（单容器模式）
│   ├── app/schemas.py        # Pydantic 契约模型
│   ├── app/adapters/         # mock_adapter / akshare_adapter / 降级工厂
│   ├── app/news/             # 场外信息：sources / cleaner / dedupe / store / service / router
│   ├── requirements.txt
│   └── render.yaml
├── docs/api-contract.md      # 前后端契约真源
├── start.sh / start.ps1      # 一键启动（自动装依赖 + 双进程 + 优雅退出）
├── Makefile                  # make dev / up / smoke
├── Dockerfile / docker-compose.yml
└── scripts/                  # dev.sh（带 --reload）/ smoke.sh
```

## 一键启动

```bash
bash start.sh          # macOS / Linux / WSL / Git Bash
.\start.ps1            # Windows PowerShell
start.cmd              # Windows 双击即可（内部带 -ExecutionPolicy Bypass）
make dev               # 有 make 的环境
```

脚本会自动做四件事：缺依赖就装（`pip install -r`、`npm install`）→ 起后端并轮询 `/api/v1/health` 直到就绪 → 起前端并注入正确的代理端口 → 打印访问地址。按 `Ctrl + C` 会连子进程一起关掉，不留僵尸端口。脚本会自己挑一个「版本 ≥3.10 且带 pip」的 Python，并在第一行打印实际用的解释器。

可选参数：

```bash
PORT=9000 WEB_PORT=4000 bash start.sh   # 换端口（代理自动跟随）
SKIP_INSTALL=1 bash start.sh            # 依赖已装好，跳过检查安装
PYTHON=python bash start.sh             # 指定 Python（Git Bash 下常用）
```

Windows：`.\start.ps1 -Port 9000 -WebPort 4000 -SkipInstall`

### 常见启动问题

| 报错 | 原因 | 解决 |
| --- | --- | --- |
| `No module named pip`（Git Bash） | `/usr/bin/python3` 是 Git for Windows 的占位程序，没有 pip | `PYTHON=python bash start.sh`，新版脚本会自动跳过无 pip 的解释器 |
| `未对文件 start.ps1 进行数字签名` | Windows 执行策略为 Restricted，禁止运行任何 .ps1 | `powershell -ExecutionPolicy Bypass -File .\start.ps1`，或双击 `start.cmd` |
| 双击 `start.cmd` 后窗口空白、长时间无输出 | 旧版用 `pip -q` + `npm --silent`，首次装依赖 1–5 分钟且零提示；另中文脚本在 PowerShell 5.1 下可能按 GBK 误读 | 新版全程打印步骤并写 `.dev-logs\startup.log`，脚本存为 UTF-8 with BOM。只体检不启动：`start.cmd -CheckOnly` |
| `Address already in use` | 端口被占 | `PORT=9000 WEB_PORT=4000 bash start.sh` |
| 页面有壳但数据全是「—」 | 后端没起或代理端口不对 | 看 `.dev-logs/backend.log`；确认 `VITE_PROXY_TARGET` 指向后端 |
| `[/usr/bin/env bash: No such file` | 在 cmd/PowerShell 里直接敲 `bash start.sh` 但没装 Git Bash | 改用 `.\start.ps1` 或 `start.cmd` |


### 手动分步（排查问题时用）

```bash
# 终端 1
cd backend && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# Swagger: http://127.0.0.1:8000/docs

# 终端 2
cd frontend && npm install && npm run dev
# http://127.0.0.1:5173 ，/api 自动代理到 8000
```

`bash scripts/dev.sh` 是把上面两段合成一个窗口（后端带 `--reload`）。

**验收自检**：`bash scripts/smoke.sh`（health + search + quote + history + watchlist 全部 200）。

## 接口（详见 `docs/api-contract.md`）

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/api/v1/health` | 存活探针（Render healthCheckPath） |
| GET | `/api/v1/stocks/search?q=` | 顶部搜索联想（代码/中文/拼音） |
| GET | `/api/v1/stocks/{symbol}/quote` | Hero 大字报 + 指标网格 |
| GET | `/api/v1/stocks/{symbol}/history?range=1D\|5D\|1M\|1Y` | 面积线 / K 线 |
| GET | `/api/v1/stocks/watchlist` | 底部自选条 |
| GET | `/api/v1/news?symbol=&q=&source=&sort=` | 个股场外信息 / 关键词检索（time\|hot） |
| GET | `/api/v1/news/hot?limit=` | 全市场热点快讯（按热度分） |
| GET | `/api/v1/news/stats` | 入库量、去重量、各源健康状态 |
| POST | `/api/v1/news/refresh?symbol=` | 手动触发一次抓取 |
| GET | `/api/intel?query=&source=&sort=` | 场外信息列表（任务书契约：`total` + `items`） |
| POST | `/api/intel/fetch` | 按代码/关键词抓取一次，返回 `{query, fetched, inserted, skipped}` |
| GET | `/api/v1/market/klines?symbol=&period=day\|week\|month&adjust=qfq\|hfq\|none&limit=` | 真实 K 线 + MA/BOLL/MACD/RSI + 放量/涨跌停标记 |
| GET | `/api/v1/market/minute?symbol=` | 当日分时（价格/均价/分钟量） |
| GET | `/api/v1/market/flow?symbol=` | 资金流向（超大单/大单/中单/小单净额） |
| GET | `/api/v1/market/compare?symbol=&limit=` | 个股 vs 上证/深成/创业板/沪深300 归一化收益 |
| GET | `/api/v1/market/overview` | 四大指数概览（页头指数条） |
| GET | `/api/v1/market/search?q=` | 代码/名称/拼音搜索（腾讯 smartbox） |

## 场外信息（真实数据源，v1.2）

在行情之外，页面底部是「场外信息」信息流：输入股票代码或关键词，即可看到该标的相关的非结构化文本（公告、研报、快讯），后端完成抓取 → 清洗 → 去重 → 结构化入库 → 展示。v1.2 按课程任务书重排了数据契约与验收口径。

| 数据源 | 接口 | 覆盖范围 | 关键字段 |
| --- | --- | --- | --- |
| 东方财富·个股公告 | `np-anotice-stock.eastmoney.com/api/security/ann` | 单只 A 股全部公告 | `title` / `art_code` / `notice_date` / `columns` |
| 东方财富·个股研报 | `reportapi.eastmoney.com/report/list` | 近 180 天机构研报 | `title` / `orgSName` / `emRatingName` / `infoCode` |
| 新浪财经·7×24 快讯 | `zhibo.sina.com.cn/api/zhibo/feed` | 全市场实时快讯 | `rich_text` / `create_time` / `ext.stocks` |

处理链路（全部标准库，零新增依赖）：

1. **抓取**：`urllib` 直连，8s 超时 + 2 次换头重试（东财 WAF 偶发 567）；单源失败只标记状态，不影响其他源。
2. **清洗**：去 HTML 标签与实体、去零宽字符、空白归一；`【标题】正文` 拆成标题/正文；公告标题去掉「贵州茅台:贵州茅台…」的重复名；研报 `《标题》 机构 评级` → `标题｜机构`；发布时间统一为 `YYYY-MM-DD HH:MM`。
3. **去重**：`content_hash = sha256(股票代码 | 标题 | 发布日期前 10 位)`，`UNIQUE` + `INSERT OR IGNORE`；快讯再叠加标题相似度（difflib ≥ 0.9）近似去重，重复命中累加到 `dup_count`，不产生新行。**同一批数据重复抓取时 `inserted` 必为 0。**
4. **存储**：SQLite（WAL），表 `stock_intel`，同时保留 `raw_content`（原始未清洗文本）与 `clean_content`（清洗后文本），旧版 `news` 表在启动时自动迁移。保留 30 天自动清理。
5. **排序**：`?sort=time` 按发布时间倒序；`?sort=hot` 按热度分（来源权重 × 1.5 + 时间衰减 `exp(-小时/48)` + 关联标的数加成）。
6. **定时**：进程内后台线程，默认每 10 分钟刷新快讯池 + 5 只重点标的公告/研报（`NEWS_INTERVAL`、`NEWS_SYMBOLS` 可调，`NEWS_SCHEDULER=0` 关闭）。

前端 `NewsFeed` 提供「个股 / 全市场」范围切换、来源过滤（全部 / 新闻 / 公告 / 研报）、时间与热度排序切换、全库关键词检索，点开任意条目可在**原始文本与清洗后文本之间切换对比**，卡片底部显示「上次自动更新于 HH:MM」与本次抓取的「新增 N / 跳过 M」。

### 命令行适配器（验收用）

```bash
cd backend
python adapter.py 600519            # 抓取并打印：标题 / 发布时间 / 原始链接 / 原始正文 / 清洗文本
python adapter.py 600519 --limit 20
python adapter.py 回购              # 关键词：刷新快讯池后全库检索
python adapter.py 600519 --list 30  # 只读库，不发起抓取
python adapter.py 600519 --json     # 纯 JSON，便于管道处理
```

第二次执行同一条命令，终端汇总行显示 `inserted=0 skipped=N`，即为幂等去重生效。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `NEWS_DB` | `backend/data/news.db` | SQLite 路径 |
| `NEWS_TTL` | `180` | 同一标的两次抓取的最小间隔（秒，下限 60） |
| `NEWS_INTERVAL` | `600` | 后台定时任务周期（秒） |
| `NEWS_SYMBOLS` | `600519.SH,000001.SZ,...` | 定时预热的标的列表 |
| `NEWS_SCHEDULER` | `1` | 设为 `0` 关闭后台线程（纯只读演示） |

## 真实行情与技术指标（真实数据，v1.3）

v1.3 把行情从 Mock 换成真实数据：输入代码后 HERO 大字报、K 线、分时、资金流、大盘对比全部来自公开行情接口，后端同步完成量化特征计算。

| 数据 | 接口（与 AkShare 同源，纯 `urllib` 直连，零第三方依赖） | 用途 |
| --- | --- | --- |
| 日/周/月 K 线（前复权） | `web.ifzq.gtimg.cn/appstock/app/fqkline/get` | 蜡烛图、MA、MACD、RSI、BOLL、技术读数 |
| 当日分时 | `web.ifzq.gtimg.cn/appstock/app/minute/query` | 分时页（价格线 + 均价线 + 每分钟量） |
| 实时快照 | `qt.gtimg.cn/q=` | 现价、开高低、涨跌幅、PE、总市值、涨跌停价 |
| 资金流向（当日五档） | `vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssi_ssfx_flzjtj` | 主力 / 散户净额 |
| 代码联想 | `smartbox.gtimg.cn/s3/` | 中文名、拼音、代码搜索 |

后端计算（`backend/app/market/indicators.py`，纯 Python，无 NumPy/Pandas）：

- **均线** MA5 / MA10 / MA20 / MA60，**布林带** BOLL(20,2) 上中下轨。
- **MACD**(12,26,9) 的 DIF / DEA / 柱，**RSI** 6/12/24，**KDJ**(9,3,3)，**ATR**(14)。
- **信号标记**：量比 ≥ 2.0 记为「放量」（阈值按近 300 日实测调整，2.5 会导致永不触发）；收盘价触及涨停/跌停价（ST 5%、主板 10%、创业板/科创板 20%、北交所 30%，容差 0.35pp）自动打点。
- **摘要** `summary`：MACD 多空状态、BOLL 位置、ATR 百分比、60 日高低、该标的涨跌停幅度。

前端交互（TradingView Lightweight Charts 4）：

- 分时 / 日K / 周K / 月K 一键切换，十字光标联动回显 OHLC、成交量与指标读数。
- 指标开关：MA、BOLL、MACD、RSI、放量标记，可任意组合；MACD 与 RSI 同时开启时副图上下分区显示。
- 资金流向面板：主力净额 + 四档净额条形；大盘对比表 + 归一化收益率曲线（个股 vs 上证/沪深300/创业板）。
- 页头指数条 60s 轮询，点击任一指数即切换标的。
- 红涨绿跌 / 绿涨红跌默认按 A 股习惯（红涨）并记忆到 localStorage。

降级：任一行情接口失败时按标的回落到 Mock（美股/港股/欧股始终 Mock），前端以 `is_real=false` 显示橙色「实时行情源不可达，当前展示模拟数据」，不会白屏。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATA_SOURCE` | `auto` | `auto` 真实优先 + Mock 兜底；`mock` 全模拟；`akshare` 走 AKShare |
| `MARKET_TTL_KLINE` | `60` | K 线缓存秒数 |
| `MARKET_TTL_MINUTE` | `20` | 分时缓存秒数 |
| `MARKET_TTL_QUOTE` | `10` | 快照缓存秒数 |
| `MARKET_TTL_FLOW` | `60` | 资金流缓存秒数 |
| `MARKET_TTL_COMPARE` | `120` | 大盘对比缓存秒数 |

## 部署

### 方案 A：Vercel + Render（前后端分离，推荐）

1. 推送仓库到 GitHub，在 Render 新建 **Blueprint**，选中 `backend/render.yaml`，自动得到 `https://pulse-api-xxx.onrender.com`。
2. 在 Vercel 导入同一仓库，**Root Directory 设为 `frontend`**，环境变量：
   `VITE_API_BASE_URL=https://pulse-api-xxx.onrender.com/api/v1`
3. 重新部署前端。Render 免费实例闲置 15 分钟会休眠，前端已内置 15s 超时 + 重试 + 「行情服务正在唤醒」提示。

### 方案 B：单容器 / 任意云服务器（真正一键）

```bash
docker compose up -d --build     # http://localhost:8000 同时提供页面与 API
```

镜像内完成前端构建并由 FastAPI 托管 `dist`，对外只有一个端口，适合轻量云服务器、NAS、内网演示。CORS 已放开，前后端拆开部署同样可用。

> 可选临时公网预览（无需服务器）：
> `cloudflared tunnel --url http://127.0.0.1:8000` 会输出一个 `https://xxx.trycloudflare.com` 地址。

### 方案 C：共享服务器常驻（本项目实际部署方式）

普通账号、家目录、无 root 的共用服务器上，用 `nohup` 常驻 + `cloudflared` 临时隧道换取公网入口：

```bash
cd ~/pulse
PORT=5678 bash deploy/start-all.sh      # 起后端 + 隧道，打印 https://xxx.trycloudflare.com
bash ~/pulse/stop.sh                    # 停后端
tail -f ~/pulse/logs/app.log            # 看日志
crontab -e                              # 加一行 @reboot ~/pulse/start-all.sh，重启后自动拉起
```

首次安装（建 venv、装依赖、写 run.sh/stop.sh、写 crontab）：

```bash
cd ~/pulse && PORT=5678 bash deploy/install-nonroot.sh
```

从 v1.1 升级到 v1.2：

```bash
tar xzf pulse-intel-upgrade.tar.gz && bash pulse-intel-upgrade/upgrade-intel.sh
```

脚本会依次备份代码与数据库、停服、覆盖 `backend/app/news` + `main.py` + `adapter.py` + `frontend/dist`、重启、健康检查，并顺带跑一遍契约接口与幂等自检。

从 v1.2 升级到 v1.3（真实行情 + 技术指标）：

```bash
tar xzf pulse3.tar.gz && bash pulse3/deploy/upgrade-market.sh
```

同样先备份 `backend/app`、`frontend/dist` 与 SQLite 库，再停服、覆盖 `backend/app/market` + `tencent_adapter.py` + `main.py` + `frontend/dist`、重启、健康检查，最后自动自检 K 线/分时/资金流/大盘对比/指数概览五个接口。

### 切真实行情

```bash
pip install akshare
DATA_SOURCE=akshare uvicorn app.main:app --port 8000
```

真实接口失败时 `FallbackAdapter` 自动回退 Mock，前端无感；报价与历史带 60s 内存 TTL 缓存。

## 设计实现要点

- 纯黑 `#000000` 画布、`#161617` 表面、`rgba(255,255,255,.12)` 1px 发丝线，全站零 `box-shadow`。
- 价格使用 44/52/68px 响应式字号 + `tabular-nums`，数字不抖动；移动端自动换行，无横向滚动条。
- 面积图 / K 线一键切换，十字光标实时回显 OHLC 与成交量；红涨绿跌 / 绿涨红跌一键切换并记忆到 localStorage。
- Mock 数据以代码哈希为种子确定性生成，任意未知代码都能返回合法走势，演示不会崩。
- 骨架屏 + 「正在唤醒行情服务」冷启动提示，避免把 Render 冷启动误判为接口故障。

## 已知边界

- 场外信息依赖第三方公开接口，源站限流或改版时对应源会短暂不可用，页面回落到本地已入库内容，并在 `/news/stats` 中给出 `last_error`。

- 指数类标的的 `PE` / `总市值` 返回 `null`，前端显示「—」。
- Mock 的成交量与成交额是拟真量级，不代表真实市场数据；`MOCK DATA` 标识始终可见。
- 行情接口为第三方公开数据，交易日 09:30–15:00 之外分时为当日收盘快照；接口限流时按标的回落 Mock 并显示橙色提示。
- 资金流向为当日五档口径，历史多日资金流接口已下线，暂只提供当日值。
- 本项目仅用于演示与前端工程练习，不构成任何投资建议。
