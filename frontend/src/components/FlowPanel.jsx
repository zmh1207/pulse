import { compact } from '../utils/format'

/**
 * 资金流向 + 大盘对比。
 * flow: /market/flow 返回；compare: /market/compare 返回。
 */
export default function FlowPanel({ flow, compare, up, down, loading }) {
  const tiers = flow?.tiers || []
  const maxAbs = Math.max(1, ...tiers.map((t) => Math.abs(t.net)))
  const mainNet = flow?.main_net

  const benches = compare?.benchmarks || []
  const stockPct = compare?.stock?.change_pct
  const rows = [
    { name: compare?.name || '个股', pct: stockPct, key: 'self' },
    ...benches.map((b) => ({ name: b.name, pct: b.change_pct, key: b.code })),
  ]

  return (
    <section className="mt-10 grid lg:grid-cols-2 gap-px bg-white/[0.12] border-y border-white/[0.12]">
      {/* 资金流向 */}
      <div className="bg-black py-5 px-4 md:px-5">
        <div className="flex items-baseline justify-between">
          <h3 className="text-[12px] text-subink tracking-[0.14em] uppercase">资金流向</h3>
          <span className="text-[10px] text-subink/50">当日 · 新浪五档</span>
        </div>

        {loading ? (
          <div className="mt-5 animate-pulse space-y-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-3 bg-white/[0.06] rounded" />
            ))}
          </div>
        ) : !tiers.length ? (
          <p className="mt-5 text-[12px] text-subink/70">
            资金流向暂不可用（收盘后或接口限流），其余指标不受影响。
          </p>
        ) : (
          <>
            <div className="mt-4 flex items-baseline gap-2">
              <span
                className="text-[26px] mono tnum"
                style={{ color: (mainNet ?? 0) >= 0 ? up : down }}
              >
                {(mainNet ?? 0) >= 0 ? '+' : ''}
                {compact(mainNet)}
              </span>
              <span className="text-[11px] text-subink">主力净额（超大单 + 大单）</span>
            </div>

            <ul className="mt-4 space-y-2.5">
              {tiers.map((t) => {
                const pos = t.net >= 0
                return (
                  <li key={t.key} className="flex items-center gap-3">
                    <span className="w-12 shrink-0 text-[11px] text-subink">{t.label}</span>
                    <div className="flex-1 h-1.5 bg-white/[0.05] rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${Math.max(4, (Math.abs(t.net) / maxAbs) * 100)}%`,
                          background: pos ? up : down,
                          marginLeft: pos ? 0 : 'auto',
                        }}
                      />
                    </div>
                    <span
                      className="w-20 shrink-0 text-right text-[11px] mono tnum"
                      style={{ color: pos ? up : down }}
                    >
                      {pos ? '+' : ''}
                      {compact(t.net)}
                    </span>
                  </li>
                )
              })}
            </ul>
            <p className="mt-3 text-[10px] text-subink/45">
              净额 = 流入 − 流出；主力为超大单与大单合计，散户为中单与小单合计。
            </p>
          </>
        )}
      </div>

      {/* 大盘对比 */}
      <div className="bg-black py-5 px-4 md:px-5">
        <div className="flex items-baseline justify-between">
          <h3 className="text-[12px] text-subink tracking-[0.14em] uppercase">大盘对比</h3>
          <span className="text-[10px] text-subink/50">同区间涨跌幅</span>
        </div>

        {loading ? (
          <div className="mt-5 animate-pulse space-y-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-3 bg-white/[0.06] rounded" />
            ))}
          </div>
        ) : (
          <>
            <ul className="mt-3 divide-y divide-white/[0.06]">
              {rows.map((r) => (
                <li key={r.key} className="flex items-center gap-3 py-2">
                  <span className={`text-[12px] ${r.key === 'self' ? 'text-ink' : 'text-subink'}`}>
                    {r.name}
                  </span>
                  <span className="ml-auto text-[12px] mono tnum" style={{ color: (r.pct ?? 0) >= 0 ? up : down }}>
                    {r.pct == null ? '—' : `${r.pct > 0 ? '+' : ''}${r.pct.toFixed(2)}%`}
                  </span>
                </li>
              ))}
            </ul>
            {compare?.excess_pct != null && (
              <p className="mt-3 text-[11px] text-subink">
                相对上证指数超额收益{' '}
                <span className="mono" style={{ color: compare.excess_pct >= 0 ? up : down }}>
                  {compare.excess_pct > 0 ? '+' : ''}
                  {compare.excess_pct.toFixed(2)}%
                </span>
              </p>
            )}
          </>
        )}
      </div>
    </section>
  )
}