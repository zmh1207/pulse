import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchIntel, getNews, getNewsStats } from '../services/api'

// 来源过滤：全部 / 新闻（快讯）/ 公告 / 研报
const SOURCE_FILTERS = [
  { key: 'all', label: '全部' },
  { key: 'sina_flash', label: '新闻' },
  { key: 'eastmoney_ann', label: '公告' },
  { key: 'eastmoney_report', label: '研报' },
]

const SORTS = [
  { key: 'time', label: '按时间' },
  { key: 'hot', label: '按热度' },
]

// 后端统一输出「YYYY-MM-DD HH:MM」，这里转成「刚刚 / 12 分钟前 / 今天 18:47 / 12-03 09:20」
function parseTime(s) {
  if (!s) return null
  const m = String(s).match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/)
  if (m) return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0))
  const t = new Date(s)
  return Number.isNaN(t.getTime()) ? null : t
}

function whenLabel(s) {
  const t = parseTime(s)
  if (!t) return ''
  const diff = (Date.now() - t.getTime()) / 1000
  if (diff >= 0 && diff < 60) return '刚刚'
  if (diff >= 0 && diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  const md = `${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')}`
  const hm = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`
  if (t.toDateString() === new Date().toDateString()) return `今天 ${hm}`
  return `${md} ${hm}`
}

function hhmm(s) {
  const t = parseTime(s)
  if (!t) return ''
  return `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}`
}

const badge = (source) => {
  if (source === 'eastmoney_ann') return 'border-white/25 text-ink/85'
  if (source === 'eastmoney_report') return 'border-[#FF9F0A]/40 text-[#FF9F0A]'
  return 'border-accent/40 text-accent'
}

function Skeleton() {
  return (
    <ul className="animate-pulse">
      {Array.from({ length: 3 }, (_, i) => (
        <li key={i} className="py-4 border-b border-white/[0.06] space-y-2">
          <div className="h-2.5 w-24 bg-white/[0.06] rounded" />
          <div className="h-3.5 w-4/5 bg-white/[0.06] rounded" />
          <div className="h-2.5 w-3/5 bg-white/[0.05] rounded" />
        </li>
      ))}
    </ul>
  )
}

// 个股代码才可能有公告+研报；指数（399xxx / 上证指数）走全市场
const looksLikeAShare = (sym) => {
  const s = String(sym || '').replace(/\s/g, '').toUpperCase()
  const m = s.match(/^(?:(?:SH|SZ|BJ)(\d{6})|(\d{6})(?:\.(?:SH|SZ|BJ))?)$/)
  if (!m) return false
  const code = m[1] || m[2]
  return !code.startsWith('399') && !code.startsWith('93')
}

function CompareRow({ item }) {
  const [side, setSide] = useState('clean') // clean = 清洗后，raw = 原始
  const text = side === 'clean' ? item.clean_content || item.title : item.raw_content || item.title
  return (
    <div className="mt-2 rounded-lg border hairline bg-black/20">
      <div className="flex items-center gap-1 px-2.5 pt-2">
        <button
          onClick={() => setSide('clean')}
          className={`px-2 py-0.5 rounded text-[10px] transition-colors ${
            side === 'clean' ? 'bg-accent/15 text-accent' : 'text-subink hover:text-ink'
          }`}
        >
          清洗后
        </button>
        <button
          onClick={() => setSide('raw')}
          className={`px-2 py-0.5 rounded text-[10px] transition-colors ${
            side === 'raw' ? 'bg-white/[0.1] text-ink' : 'text-subink hover:text-ink'
          }`}
        >
          原始文本
        </button>
        <span className="ml-auto text-[10px] text-subink/50 mono tnum">
          {text.length} 字
        </span>
      </div>
      <p className="px-2.5 py-2 text-[12px] leading-relaxed text-subink whitespace-pre-wrap break-words">
        {text}
      </p>
    </div>
  )
}

export default function NewsFeed({ symbol }) {
  const [scope, setScope] = useState(() => (looksLikeAShare(symbol) ? 'symbol' : 'market'))
  const [source, setSource] = useState('all')
  const [sort, setSort] = useState('time')
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [stats, setStats] = useState(null)
  const [query, setQuery] = useState('')
  const [keyword, setKeyword] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [flash, setFlash] = useState(null) // 本次抓取结果提示
  const [openId, setOpenId] = useState(null) // 展开对比的条目
  const reqId = useRef(0)
  const fallback = useRef(null)

  const load = useCallback(async () => {
    const id = ++reqId.current
    setLoading(true)
    setError(null)
    try {
      const data = await getNews({
        symbol: scope === 'symbol' && !keyword ? symbol : undefined,
        q: keyword || undefined,
        source,
        sort,
        limit: 40,
      })
      if (id !== reqId.current) return
      const list = data.items || []
      // 个股无命中（指数、冷门标的）时兜底到全市场，避免空白
      if (list.length === 0 && scope === 'symbol' && !keyword && fallback.current !== symbol) {
        fallback.current = symbol
        setScope('market')
        return
      }
      setItems(list)
      setTotal(data.total || 0)
    } catch (err) {
      if (id !== reqId.current) return
      setError(err.kind === 'timeout' ? '数据源响应超时' : '暂时无法获取场外信息')
      setItems([])
    } finally {
      if (id === reqId.current) setLoading(false)
    }
  }, [symbol, scope, source, sort, keyword])

  useEffect(() => {
    load()
  }, [load])

  // 切换标的时重置筛选
  useEffect(() => {
    setQuery('')
    setKeyword('')
    setSource('all')
    setScope(looksLikeAShare(symbol) ? 'symbol' : 'market')
  }, [symbol])

  // 统计只在挂载和手动抓取后刷新
  useEffect(() => {
    getNewsStats().then(setStats).catch(() => setStats(null))
  }, [])

  // 检索防抖
  useEffect(() => {
    const timer = setTimeout(() => setKeyword(query.trim()), 420)
    return () => clearTimeout(timer)
  }, [query])

  const target = keyword || (scope === 'symbol' ? symbol : '')

  const onRefresh = async () => {
    if (!target) {
      setFlash({ text: '请先选择个股或输入关键词', bad: true })
      return
    }
    setRefreshing(true)
    setFlash(null)
    try {
      const res = await fetchIntel(target, 20)
      setFlash({
        text: `本次新增 ${res.inserted} 条，跳过重复 ${res.skipped} 条（抓取 ${res.fetched} 条）`,
      })
    } catch {
      setFlash({ text: '抓取失败，源站可能限流，稍后自动重试', bad: true })
    }
    await load()
    getNewsStats().then(setStats).catch(() => {})
    setRefreshing(false)
  }

  // 「上次自动更新于 HH:MM」取各源最近成功时间
  const lastOk = stats?.sources
    ?.map((s) => s.last_ok)
    .filter(Boolean)
    .sort()
    .pop()

  return (
    <section className="mt-0 border-t hairline pt-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-2">
          <h2 className="text-[12px] text-subink tracking-[0.14em] uppercase">场外信息</h2>
          <span className="text-[11px] text-subink/60">公告 · 研报 · 7×24 快讯｜已清洗去重</span>
        </div>
        <button
          onClick={onRefresh}
          disabled={refreshing}
          className="text-[11px] text-accent hover:underline disabled:text-subink/50 disabled:no-underline"
        >
          {refreshing ? '抓取中…' : '立即抓取'}
        </button>
      </div>

      {/* 第一行：范围 + 来源过滤 */}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="flex items-center bg-surface rounded-full p-0.5">
          {[
            { key: 'symbol', label: '个股' },
            { key: 'market', label: '全市场' },
          ].map((s) => (
            <button
              key={s.key}
              onClick={() => setScope(s.key)}
              className={`px-3 py-1 text-[11px] rounded-full transition-colors ${
                scope === s.key ? 'bg-white/[0.12] text-ink' : 'text-subink hover:text-ink'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        <span className="w-px h-3 bg-white/10" />

        <div className="flex items-center gap-1">
          {SOURCE_FILTERS.map((f) => (
            <button
              key={f.key}
              onClick={() => setSource(f.key)}
              className={`px-2.5 py-1 rounded-full text-[11px] border transition-colors ${
                source === f.key
                  ? 'border-accent/50 text-accent bg-accent/[0.08]'
                  : 'border-white/10 text-subink hover:text-ink'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1 ml-auto">
          {SORTS.map((s) => (
            <button
              key={s.key}
              onClick={() => setSort(s.key)}
              className={`px-2 py-1 text-[11px] transition-colors ${
                sort === s.key ? 'text-ink' : 'text-subink/60 hover:text-subink'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      {/* 第二行：关键词检索 */}
      <div className="mt-3 relative">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="按关键词检索全库，如 回购 / 分红 / 减持"
          className="w-full bg-surface/80 border hairline rounded-full pl-3 pr-8 py-1.5 text-[12px] text-ink placeholder:text-subink/60 outline-none focus:border-accent/60 transition-colors"
        />
        {query && (
          <button
            onClick={() => setQuery('')}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[13px] leading-none text-subink hover:text-ink"
            aria-label="清空检索"
          >
            ×
          </button>
        )}
      </div>

      {flash && (
        <p className={`mt-3 text-[11px] ${flash.bad ? 'text-[#FF453A]' : 'text-accent'}`}>
          {flash.text}
        </p>
      )}

      {error && (
        <p className="mt-3 text-[12px] text-subink">
          {error}，可点击右上「立即抓取」重试；若源站限流，稍后会自动恢复。
        </p>
      )}

      {loading ? (
        <Skeleton />
      ) : items.length === 0 ? (
        <div className="py-10 text-center">
          <p className="text-[12px] text-subink">
            {keyword
              ? `没有匹配「${keyword}」的条目，换个关键词试试。`
              : scope === 'symbol'
                ? '该标的近期没有抓取到场外信息（非 A 股代码或暂无公告）。'
                : '该来源暂无数据，点击「立即抓取」拉取最新内容。'}
          </p>
        </div>
      ) : (
        <ul className="mt-2">
          {items.map((item) => {
            const open = openId === item.id
            return (
              <li key={item.id} className="border-b border-white/[0.06] last:border-0 py-3.5">
                <div className="flex items-center gap-2 text-[10px]">
                  <span className={`px-1.5 py-0.5 rounded border ${badge(item.source)} leading-none`}>
                    {item.source_label}
                  </span>
                  <span className="text-subink/70 mono">
                    {item.stock_code === 'MARKET' ? '全市场' : item.stock_code}
                  </span>
                  {item.category && <span className="text-subink/55 truncate max-w-[40%]">{item.category}</span>}
                  <span className="ml-auto text-subink/60 mono tnum">{whenLabel(item.published_at)}</span>
                </div>

                <button
                  onClick={() => setOpenId(open ? null : item.id)}
                  className="mt-1.5 text-left w-full group"
                >
                  <p className="text-[13px] leading-relaxed text-ink group-hover:text-accent transition-colors">
                    {item.title}
                  </p>
                </button>

                <div className="mt-1 flex items-center gap-3 text-[10px] text-subink/60">
                  <button
                    onClick={() => setOpenId(open ? null : item.id)}
                    className="hover:text-subink transition-colors"
                  >
                    {open ? '收起对比' : '清洗前后对比'}
                  </button>
                  {item.dup_count > 1 && <span>重复命中 {item.dup_count} 次</span>}
                  {sort === 'hot' && <span className="mono tnum">热度 {item.score}</span>}
                  {item.url && (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer"
                      className="ml-auto hover:text-accent transition-colors"
                    >
                      原文 ↗
                    </a>
                  )}
                </div>

                {open && <CompareRow item={item} />}
              </li>
            )
          })}
        </ul>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-subink/50">
        <span>来源：东方财富公告 / 研报 · 新浪财经 7×24</span>
        {total > 0 && <span>命中 {total} 条</span>}
        {stats && (
          <>
            <span>库存 {stats.total} 条</span>
            <span>累计拦截重复 {stats.duplicates_removed} 次</span>
          </>
        )}
        {lastOk && <span>上次自动更新于 {hhmm(lastOk)}</span>}
      </div>
    </section>
  )
}