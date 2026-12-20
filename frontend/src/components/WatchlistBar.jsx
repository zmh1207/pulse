import { useEffect, useState } from 'react'

const fmt = (v) => Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export default function WatchlistBar({ items, active, onSelect, loading }) {
  return (
    <section className="mt-10 md:mt-12 pb-8">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-[12px] text-subink tracking-[0.14em] uppercase">自选观察</h2>
        <span className="text-[11px] text-subink/60">点击切换标的 · 实时刷新</span>
      </div>
      <div className="flex gap-px overflow-x-auto no-scrollbar bg-white/[0.12] border-y border-white/[0.12]">
        {(loading ? Array.from({ length: 7 }, () => null) : items).map((q, i) => {
          const isActive = q && q.symbol === active
          const up = q && q.change >= 0
          return (
            <button
              key={q?.symbol || i}
              onClick={() => q && onSelect(q.symbol)}
              className={`group shrink-0 w-[148px] md:w-[164px] py-4 px-4 text-left transition-colors ${
                isActive ? 'bg-white/[0.07]' : 'bg-black hover:bg-white/[0.04]'
              }`}
            >
              {q ? (
                <>
                  <div className="text-[12px] font-medium truncate">{q.name}</div>
                  <div className="text-[10px] text-subink mono mt-0.5 truncate">{q.symbol}</div>
                  <div className="mt-2 flex items-baseline gap-2">
                    <span className="text-[15px] mono tnum">{fmt(q.price)}</span>
                    <span className="text-[11px] mono tnum" style={{ color: up ? 'var(--up)' : 'var(--down)' }}>
                      {(q.change_pct > 0 ? '+' : '') + q.change_pct.toFixed(2)}%
                    </span>
                  </div>
                </>
              ) : (
                <div className="space-y-2 animate-pulse">
                  <div className="h-3 w-16 bg-white/[0.06] rounded" />
                  <div className="h-2.5 w-12 bg-white/[0.06] rounded" />
                  <div className="h-4 w-20 bg-white/[0.06] rounded" />
                </div>
              )}
            </button>
          )
        })}
      </div>
    </section>
  )
}
