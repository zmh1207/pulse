import { compact, volumeLabel } from '../utils/format'

const fx = (n) =>
  n === null || n === undefined
    ? '—'
    : n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export default function MetricsGrid({ quote, loading }) {
  const items =
    loading || !quote
      ? Array.from({ length: 8 }, (_, i) => [`—`, '—'])
      : [
          ['今开', fx(quote.open)],
          ['昨收', fx(quote.prev_close)],
          ['最高', fx(quote.high)],
          ['最低', fx(quote.low)],
          ['成交量', volumeLabel(quote.volume)],
          ['成交额', compact(quote.turnover)],
          ['市盈率 PE', quote.pe === null || quote.pe === undefined ? '—' : Number(quote.pe).toFixed(2)],
          ['总市值', quote.market_cap === null || quote.market_cap === undefined ? '—' : compact(quote.market_cap * 1e8)],
        ]

  return (
    <section className="mt-8 md:mt-10">
      {/* 1px 发丝线网格：用 1px gap + 底色实现，零边框、零投影 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-px bg-white/[0.12] border-y border-white/[0.12]">
        {items.map(([label, value], i) => (
          <div key={label + i} className="bg-black py-5 md:py-6 px-4 md:px-5">
            <div className="text-[11px] text-subink tracking-wide">{label}</div>
            <div className={`mt-2 text-[16px] md:text-[19px] mono tnum ${loading ? 'text-subink/40' : ''}`}>
              {value}
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
