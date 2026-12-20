import { signed } from '../utils/format'

export default function PriceHero({ quote, loading }) {
  if (loading || !quote) {
    return (
      <div className="pt-14 pb-10 md:pt-20 animate-pulse">
        <div className="h-9 w-56 bg-white/[0.06] rounded-md" />
        <div className="h-14 w-72 bg-white/[0.06] rounded-md mt-6" />
        <div className="h-5 w-40 bg-white/[0.06] rounded-md mt-4" />
      </div>
    )
  }

  const up = quote.change >= 0
  const color = up ? 'var(--up)' : 'var(--down)'

  return (
    <section className="pt-12 md:pt-18 pb-8 md:pb-10">
      <div className="flex items-center gap-2.5">
        <span className="w-[7px] h-[7px] rounded-full bg-[var(--up)] shadow-none" style={{ background: color }} />
        <h1 className="text-[22px] md:text-[26px] font-semibold tracking-tight leading-none">{quote.name}</h1>
        <span className="text-[11px] text-subink mono tracking-wider mt-0.5">
          {quote.symbol} · {quote.exchange}
        </span>
      </div>

      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 mt-5 md:mt-6">
        <span
          className="text-[44px] leading-[1] sm:text-[52px] md:text-[68px] font-semibold tracking-[-0.03em] tnum mono"
          style={{ color: 'var(--text-primary)' }}
        >
          {quote.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        </span>
        <span className="flex items-baseline gap-2.5 text-[15px] md:text-[19px] tnum mono" style={{ color }}>
          <span>{signed(quote.change)}</span>
          <span className="px-2 py-0.5 rounded-md text-[13px] md:text-[14px]" style={{ background: up ? 'rgba(48,209,88,0.12)' : 'rgba(255,69,58,0.12)', color }}>
            {signed(quote.change_pct)}%
          </span>
        </span>
        <span className="text-[13px] text-subink mono">{quote.currency}</span>
      </div>

      <div className="mt-4 flex items-center gap-3 text-[11px] text-subink">
        <span className="px-1.5 py-0.5 rounded border border-white/15 text-[10px] tracking-widest">
          {quote.is_mock ? 'MOCK DATA' : 'LIVE'}
        </span>
        <span className="mono">更新 {new Date(quote.timestamp).toLocaleTimeString('zh-CN', { hour12: false })}</span>
      </div>
    </section>
  )
}
