import { useEffect, useRef, useState } from 'react'
import { searchStocks } from '../services/api'

const EXAMPLES = ['SZ399001', 'AAPL', 'NVDA', '00700.HK']

export default function SearchBar({ onSelect, busy }) {
  const [q, setQ] = useState('')
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [loading, setLoading] = useState(false)
  const boxRef = useRef(null)
  const timer = useRef(null)

  useEffect(() => {
    const onDocClick = (e) => {
      if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [])

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current)
    if (!open) return
    setLoading(true)
    timer.current = setTimeout(async () => {
      try {
        const data = await searchStocks(q)
        setItems(data.items || [])
        setActive(-1)
      } catch {
        setItems([])
      } finally {
        setLoading(false)
      }
    }, 220)
    return () => clearTimeout(timer.current)
  }, [q, open])

  const commit = (symbol) => {
    if (!symbol) return
    onSelect(symbol)
    setOpen(false)
    setQ('')
    setItems([])
  }

  const onKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setOpen(true)
      setActive((i) => Math.min(i + 1, items.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const hit = items[active]
      commit(hit ? hit.symbol : q.trim().toUpperCase())
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div ref={boxRef} className="relative w-full max-w-[440px] mx-auto">
      {/* 胶囊搜索框：无投影，靠明度差 */}
      <div
        className={`flex items-center gap-2 h-9 px-4 rounded-full bg-surface border transition-colors duration-200 ${
          open ? 'border-accent' : 'border-transparent hover:border-white/20'
        }`}
      >
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="shrink-0">
          <circle cx="6.8" cy="6.8" r="4.9" stroke="#A1A1A6" strokeWidth="1.4" />
          <path d="m10.6 10.6 3.4 3.4" stroke="#A1A1A6" strokeWidth="1.4" />
        </svg>
        <input
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          placeholder="搜索代码 / 名称，如 SZ399001"
          aria-label="股票代码搜索"
          spellCheck={false}
          autoComplete="off"
          className="flex-1 min-w-0 bg-transparent outline-none text-[13px] tracking-wide placeholder:text-subink/70"
        />
        <kbd className="hidden sm:inline text-[10px] text-subink/60 mono border border-white/10 rounded px-1.5 py-0.5">
          ↵
        </kbd>
        {busy && <span className="w-1.5 h-1.5 rounded-full bg-accent animate-pulse shrink-0" />}
      </div>

      {open && (
        <div
          className="absolute left-0 right-0 top-11 z-40 rounded-2xl bg-surface/95 backdrop-blur-xl border border-white/10 overflow-hidden"
          role="listbox"
        >
          {loading && <div className="px-4 py-3 text-[12px] text-subink">检索中…</div>}
          {!loading && items.length === 0 && (
            <div className="px-4 py-3 text-[12px] text-subink">没有匹配结果，回车可直接查询该代码</div>
          )}
          {items.map((it, i) => (
            <button
              key={it.symbol + i}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => commit(it.symbol)}
              className={`w-full flex items-center justify-between gap-3 px-4 py-2.5 text-left transition-colors ${
                i === active ? 'bg-white/[0.08]' : 'hover:bg-white/[0.05]'
              }`}
            >
              <span className="min-w-0">
                <span className="block text-[13px] font-medium truncate">{it.name}</span>
                <span className="block text-[11px] text-subink mono mt-0.5">{it.symbol}</span>
              </span>
              <span className="text-[10px] text-subink border border-white/15 rounded px-1.5 py-0.5">
                {it.exchange}
              </span>
            </button>
          ))}
          {!q && (
            <div className="flex flex-wrap gap-1.5 px-4 py-3 border-t border-white/10">
              {EXAMPLES.map((s) => (
                <button
                  key={s}
                  onClick={() => commit(s)}
                  className="text-[11px] mono text-subink hover:text-ink border border-white/10 hover:border-white/25 rounded-full px-2.5 py-1 transition-colors"
                >
                  {s}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
