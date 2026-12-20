// 统一 API 封装：环境变量基址 + 超时 + 一次重试（应对 Render 冷启动）
const BASE = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')
// /api/intel 挂在 /api 下，不是 /api/v1 下
const ROOT = /\/v1$/.test(BASE) ? BASE.replace(/\/v1$/, '') : `${BASE}/api`
const TIMEOUT = 15000

class ApiError extends Error {
  constructor(message, kind = 'network') {
    super(message)
    this.kind = kind
  }
}

async function request(path, { method = 'GET', body } = {}, base = BASE) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), TIMEOUT)
  try {
    const res = await fetch(`${base}${path}`, {
      method,
      headers: body
        ? { Accept: 'application/json', 'Content-Type': 'application/json' }
        : { Accept: 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
    if (!res.ok) throw new ApiError(`HTTP ${res.status}`, 'http')
    return await res.json()
  } catch (err) {
    if (err.name === 'AbortError') throw new ApiError('请求超时', 'timeout')
    if (err instanceof ApiError) throw err
    throw new ApiError('网络连接失败', 'network')
  } finally {
    clearTimeout(timer)
  }
}

// 契约接口在 /api/intel（不在 /api/v1 前缀下）
async function requestAbsolute(path, opts) {
  return request(path, opts, ROOT)
}

async function withRetry(fn) {
  try {
    return await fn()
  } catch (err) {
    if (err.kind === 'http') throw err
    await new Promise((r) => setTimeout(r, 600))
    return fn()
  }
}

export const getQuote = (symbol) =>
  withRetry(() => request(`/stocks/${encodeURIComponent(symbol)}/quote`))

export const getHistory = (symbol, range) =>
  withRetry(() => request(`/stocks/${encodeURIComponent(symbol)}/history?range=${range}`))

export const searchStocks = (q) =>
  withRetry(() => request(`/stocks/search?q=${encodeURIComponent(q)}`))

export const getWatchlist = () => withRetry(() => request('/stocks/watchlist'))

export const getHealth = () => request('/health')

// —— 真实行情（腾讯日/周/月 K、分时、资金流、大盘对比）——
export const getKlines = ({ symbol, period = 'day', adjust = 'qfq', limit = 260 }) => {
  const p = new URLSearchParams({ symbol, period, adjust, limit: String(limit) })
  return withRetry(() => request(`/market/klines?${p.toString()}`))
}

export const getMinute = (symbol) =>
  withRetry(() => request(`/market/minute?symbol=${encodeURIComponent(symbol)}`))

export const getFlow = (symbol) =>
  withRetry(() => request(`/market/flow?symbol=${encodeURIComponent(symbol)}`))

export const getCompare = (symbol, period = 'day', limit = 120) =>
  withRetry(() =>
    request(`/market/compare?symbol=${encodeURIComponent(symbol)}&period=${period}&limit=${limit}`),
  )

export const getOverview = () => withRetry(() => request('/market/overview'))

// —— 场外信息（真实公告 / 研报 / 快讯）——
export const getNews = ({ symbol, q, source, sort = 'time', limit = 20, offset = 0 } = {}) => {
  const p = new URLSearchParams()
  if (symbol) p.set('symbol', symbol)
  if (q) p.set('q', q)
  if (source && source !== 'all') p.set('source', source)
  p.set('sort', sort)
  p.set('limit', String(limit))
  if (offset) p.set('offset', String(offset))
  return withRetry(() => request(`/news?${p.toString()}`))
}

export const getHotNews = (limit = 20, sort = 'hot') =>
  withRetry(() => request(`/news/hot?limit=${limit}&sort=${sort}`))

export const getNewsStats = () => request('/news/stats')

export const refreshNews = (symbol) =>
  request(`/news/refresh${symbol ? `?symbol=${encodeURIComponent(symbol)}` : ''}`, { method: 'POST' })

// 课程契约接口：抓取一次并返回 {query, fetched, inserted, skipped}
export const fetchIntel = (query, limit = 20) =>
  requestAbsolute('/intel/fetch', { method: 'POST', body: { query, limit } })

export { ApiError }
