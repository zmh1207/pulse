import { useCallback, useEffect, useRef, useState } from 'react'
import SearchBar from './components/SearchBar.jsx'
import PriceHero from './components/PriceHero.jsx'
import KLineChart from './components/KLineChart.jsx'
import MinuteChart from './components/MinuteChart.jsx'
import CompareChart from './components/CompareChart.jsx'
import FlowPanel from './components/FlowPanel.jsx'
import MetricsGrid from './components/MetricsGrid.jsx'
import WatchlistBar from './components/WatchlistBar.jsx'
import NewsFeed from './components/NewsFeed.jsx'
import {
  getCompare,
  getFlow,
  getKlines,
  getMinute,
  getOverview,
  getQuote,
  getWatchlist,
} from './services/api'

const MODES = [
  { key: 'minute', label: '分时' },
  { key: 'day', label: '日K' },
  { key: 'week', label: '周K' },
  { key: 'month', label: '月K' },
]

const INDICATORS = [
  { key: 'ma', label: 'MA' },
  { key: 'boll', label: 'BOLL' },
  { key: 'macd', label: 'MACD' },
  { key: 'rsi', label: 'RSI' },
  { key: 'vol', label: '放量标记' },
]

const COLOR_MODES = {
  intl: { up: '#30D158', down: '#FF453A' },
  cn: { up: '#FF453A', down: '#30D158' },
}

const pctText = (v) => (v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(2)}%`)

export default function App() {
  const [symbol, setSymbol] = useState('600519.SH')
  const [quote, setQuote] = useState(null)
  const [kline, setKline] = useState(null)
  const [minute, setMinute] = useState(null)
  const [flow, setFlow] = useState(null)
  const [compare, setCompare] = useState(null)
  const [overview, setOverview] = useState([])
  const [mode, setMode] = useState('day')
  const [colorMode, setColorMode] = useState(() => localStorage.getItem('pulse-color-mode') || 'cn')
  const [indicators, setIndicators] = useState({ ma: true, boll: false, macd: true, rsi: false, vol: true })
  const [loadingQuote, setLoadingQuote] = useState(true)
  const [loadingChart, setLoadingChart] = useState(true)
  const [loadingSide, setLoadingSide] = useState(true)
  const [error, setError] = useState(null)
  const [watch, setWatch] = useState([])
  const [loadingWatch, setLoadingWatch] = useState(true)
  const reqId = useRef(0)

  const colors = COLOR_MODES[colorMode]

  const loadSymbol = useCallback((sym) => {
    setSymbol(sym)
  }, [])

  // 报价
  useEffect(() => {
    const id = ++reqId.current
    setLoadingQuote(true)
    setError(null)
    getQuote(symbol)
      .then((q) => {
        if (id === reqId.current) setQuote(q)
      })
      .catch((err) => {
        if (id === reqId.current) setError(err.kind === 'timeout' ? 'wake' : 'fail')
      })
      .finally(() => id === reqId.current && setLoadingQuote(false))
  }, [symbol])

  // 图表数据
  useEffect(() => {
    let alive = true
    setLoadingChart(true)
    const job =
      mode === 'minute'
        ? getMinute(symbol).then((d) => alive && setMinute(d))
        : getKlines({ symbol, period: mode, limit: 260 }).then((d) => alive && setKline(d))
    job
      .catch(() => alive && (mode === 'minute' ? setMinute(null) : setKline(null)))
      .finally(() => alive && setLoadingChart(false))
    return () => {
      alive = false
    }
  }, [symbol, mode])

  // 资金流向 / 大盘对比
  useEffect(() => {
    let alive = true
    setLoadingSide(true)
    const period = mode === 'minute' ? 'day' : mode
    Promise.all([
      getFlow(symbol).catch(() => null),
      getCompare(symbol, period, 120).catch(() => null),
    ])
      .then(([f, c]) => {
        if (!alive) return
        setFlow(f)
        setCompare(c)
      })
      .finally(() => alive && setLoadingSide(false))
    return () => {
      alive = false
    }
  }, [symbol, mode])

  // 自选 + 指数条
  useEffect(() => {
    getWatchlist()
      .then((d) => setWatch(Array.isArray(d) ? d : []))
      .catch(() => setWatch([]))
      .finally(() => setLoadingWatch(false))

    const pull = () => getOverview().then((d) => setOverview(d.items || [])).catch(() => {})
    pull()
    const timer = setInterval(pull, 60000)
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    document.documentElement.setAttribute('data-market-color', colorMode)
    localStorage.setItem('pulse-color-mode', colorMode)
  }, [colorMode])

  const toggle = (key) => setIndicators((s) => ({ ...s, [key]: !s[key] }))
  const summary = kline?.summary
  const isMockData = kline && kline.is_real === false

  return (
    <div className="min-h-screen bg-black">
      <header className="sticky top-0 z-30 bg-black/85 backdrop-blur-xl border-b hairline">
        <div className="mx-auto max-w-[1120px] px-5 md:px-8">
          <div className="h-12 flex items-center gap-4">
            <a href="/" className="flex items-center gap-2 shrink-0" aria-label="Pulse 首页">
              <span className="w-1.5 h-1.5 rounded-full bg-accent" />
              <span className="text-[15px] font-semibold tracking-[0.06em]">Pulse</span>
            </a>

            <div className="hidden md:flex flex-1 justify-center px-4">
              <SearchBar onSelect={loadSymbol} busy={loadingQuote} />
            </div>

            <div className="ml-auto md:ml-0 flex items-center gap-1 shrink-0 bg-surface rounded-full p-0.5">
              <button
                onClick={() => setColorMode('cn')}
                className={`px-2.5 py-1 text-[11px] rounded-full transition-colors ${colorMode === 'cn' ? 'bg-white/[0.12] text-ink' : 'text-subink hover:text-ink'}`}
              >
                红涨
              </button>
              <button
                onClick={() => setColorMode('intl')}
                className={`px-2.5 py-1 text-[11px] rounded-full transition-colors ${colorMode === 'intl' ? 'bg-white/[0.12] text-ink' : 'text-subink hover:text-ink'}`}
              >
                绿涨
              </button>
            </div>
          </div>

          {/* 指数条：真实大盘快照 */}
          {overview.length > 0 && (
            <div className="flex items-center gap-5 overflow-x-auto pb-2 -mx-1 px-1 text-[11px] mono [scrollbar-width:none]">
              {overview.map((idx) => (
                <button
                  key={idx.code}
                  onClick={() => loadSymbol(idx.symbol)}
                  className="flex items-baseline gap-2 shrink-0 hover:opacity-80 transition-opacity"
                >
                  <span className="text-subink">{idx.name}</span>
                  <span className="text-ink tnum">{idx.price?.toFixed(2)}</span>
                  <span className="tnum" style={{ color: (idx.change_pct ?? 0) >= 0 ? colors.up : colors.down }}>
                    {pctText(idx.change_pct)}
                  </span>
                </button>
              ))}
            </div>
          )}

          <div className="md:hidden pb-3">
            <SearchBar onSelect={loadSymbol} busy={loadingQuote} />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1120px] px-5 md:px-8">
        {error && (
          <div className="mt-4 flex items-center justify-between gap-4 rounded-lg border border-white/15 bg-surface px-4 py-3">
            <p className="text-[12px] text-subink">
              {error === 'wake'
                ? '行情服务正在唤醒，请稍后重试。'
                : '暂时无法连接行情服务，请确认后端已启动（后端会自动回落到本地 Mock）。'}
            </p>
            <button onClick={() => loadSymbol(symbol)} className="shrink-0 text-[12px] text-accent hover:underline">
              重新连接
            </button>
          </div>
        )}

        {isMockData && (
          <div className="mt-4 rounded-lg border border-[#FF9F0A]/30 bg-[#FF9F0A]/[0.06] px-4 py-2.5 text-[11px] text-[#FF9F0A]">
            实时行情源不可达（{kline?.fallback_reason || '网络受限'}），当前展示模拟数据；指标计算逻辑与真实数据一致。
          </div>
        )}

        <PriceHero quote={quote} loading={loadingQuote} />

        <section>
          <div className="flex flex-wrap items-center justify-between gap-3 py-3 border-t hairline">
            <div className="flex items-center gap-1">
              {MODES.map((r) => (
                <button
                  key={r.key}
                  onClick={() => setMode(r.key)}
                  className={`relative px-3 py-2 text-[12px] transition-colors ${
                    mode === r.key ? 'text-ink' : 'text-subink hover:text-ink'
                  }`}
                >
                  {r.label}
                  {mode === r.key && <span className="absolute left-3 right-3 bottom-0 h-px bg-accent" />}
                </button>
              ))}
            </div>

            {mode !== 'minute' && (
              <div className="flex items-center gap-1 flex-wrap">
                {INDICATORS.map((ind) => (
                  <button
                    key={ind.key}
                    onClick={() => toggle(ind.key)}
                    className={`px-2.5 py-1 rounded-full text-[11px] border transition-colors ${
                      indicators[ind.key]
                        ? 'border-accent/45 text-accent bg-accent/[0.08]'
                        : 'border-white/10 text-subink hover:text-ink'
                    }`}
                  >
                    {ind.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {mode === 'minute' ? (
            <MinuteChart data={minute} up={colors.up} down={colors.down} loading={loadingChart} />
          ) : (
            <KLineChart
              data={kline}
              indicators={indicators}
              up={colors.up}
              down={colors.down}
              loading={loadingChart}
            />
          )}
        </section>

        {/* 技术指标读数 */}
        {mode !== 'minute' && summary && (
          <section className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-px bg-white/[0.12] border-y border-white/[0.12]">
            {[
              ['MA20', summary.ma20 == null ? '—' : summary.ma20.toFixed(2), summary.above_ma20 ? '站上' : '跌破'],
              ['RSI12', summary.rsi12 ?? '—', summary.rsi12 > 70 ? '超买' : summary.rsi12 < 30 ? '超卖' : '中性'],
              ['MACD', summary.macd ?? '—', summary.macd_state],
              ['量比', summary.vol_ratio ?? '—', summary.vol_ratio >= 2 ? '放量' : summary.vol_ratio < 0.8 ? '缩量' : '平稳'],
            ].map(([label, value, note]) => (
              <div key={label} className="bg-black py-4 px-4 md:px-5">
                <div className="text-[11px] text-subink tracking-wide">{label}</div>
                <div className="mt-1.5 text-[17px] mono tnum text-ink">{value}</div>
                <div className="mt-1 text-[10px] text-subink/60 truncate">{note}</div>
              </div>
            ))}
          </section>
        )}

        <MetricsGrid quote={quote} loading={loadingQuote} />

        <FlowPanel flow={flow} compare={compare} up={colors.up} down={colors.down} loading={loadingSide} />

        {compare?.stock?.points?.length > 1 && (
          <section className="mt-8 rounded-lg border hairline bg-black px-4 py-4">
            <div className="flex items-baseline justify-between">
              <h3 className="text-[12px] text-subink tracking-[0.14em] uppercase">相对大盘走势</h3>
              <span className="text-[10px] text-subink/50">近 {compare.stock.points.length} 个交易日</span>
            </div>
            <div className="mt-2">
              <CompareChart compare={compare} />
            </div>
          </section>
        )}

        <WatchlistBar items={watch} active={symbol} onSelect={loadSymbol} loading={loadingWatch} />

        <NewsFeed symbol={symbol} />

        <footer className="border-t hairline py-6 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px] text-subink/70">
          <span>Pulse · 暗黑扁平行情终端 · React + FastAPI</span>
          <span>行情与资金流向取自腾讯 / 新浪公开接口 · 场外信息取自公开接口，不构成投资建议</span>
        </footer>
      </main>
    </div>
  )
}