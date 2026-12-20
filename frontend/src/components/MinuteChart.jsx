import { useEffect, useMemo, useRef, useState } from 'react'
import { ColorType, CrosshairMode, LineStyle, createChart } from 'lightweight-charts'

const fmt = (v) =>
  v == null ? '—' : Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const baseOpts = {
  layout: {
    background: { type: ColorType.Solid, color: '#000000' },
    textColor: '#8E8E93',
    fontSize: 10,
    fontFamily: "'SF Mono', ui-monospace, monospace",
    attributionLogo: false,
    locale: 'zh-CN',
  },
  grid: {
    vertLines: { color: 'rgba(255,255,255,0.045)' },
    horzLines: { color: 'rgba(255,255,255,0.045)' },
  },
  rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.26 } },
  timeScale: { borderVisible: false, timeVisible: true, secondsVisible: false, rightOffset: 4 },
  crosshair: {
    mode: CrosshairMode.Normal,
    vertLine: { color: 'rgba(41,151,255,0.5)', width: 1, style: LineStyle.Dashed, labelVisible: true },
    horzLine: { color: 'rgba(41,151,255,0.5)', width: 1, style: LineStyle.Dashed, labelVisible: true },
  },
  autoSize: true,
}

// "0930" + 交易日 -> Unix 秒，保证时间轴连续
function toTs(date, hhmm) {
  const y = Number(date.slice(0, 4)) || new Date().getFullYear()
  const m = Number(date.slice(4, 6)) || 1
  const d = Number(date.slice(6, 8)) || 1
  const [hh, mm] = hhmm.split(':').map(Number)
  // 用 UTC 构造，使图表按 09:30–15:00 直接显示，不受浏览器时区影响
  return Math.floor(Date.UTC(y, m - 1, d, hh || 0, mm || 0) / 1000)
}

export default function MinuteChart({ data, up, down, loading }) {
  const holder = useRef(null)
  const chartRef = useRef(null)
  const sRef = useRef({})
  const preLine = useRef(null)
  const [hover, setHover] = useState(null)

  const raw = useMemo(() => data?.points || [], [data])
  const pre = data?.pre_close

  const points = useMemo(
    () =>
      raw.map((p) => ({
        ...p,
        ts: toTs(data?.date || '', p.time),
      })),
    [raw, data?.date],
  )

  useEffect(() => {
    if (!holder.current) return
    const chart = createChart(holder.current, baseOpts)
    chartRef.current = chart

    const price = chart.addAreaSeries({
      lineColor: '#0A84FF',
      lineWidth: 2,
      topColor: 'rgba(10,132,255,0.22)',
      bottomColor: 'rgba(10,132,255,0)',
      priceLineVisible: true,
      priceLineStyle: LineStyle.Dotted,
      priceLineColor: 'rgba(255,255,255,0.3)',
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    })
    const avg = chart.addLineSeries({
      color: '#FF9F0A',
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    })
    const vol = chart.addHistogramSeries({
      priceScaleId: 'vol',
      priceFormat: { type: 'volume' },
      priceLineVisible: false,
      lastValueVisible: false,
    })
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } })
    sRef.current = { price, avg, vol }

    chart.subscribeCrosshairMove((param) => {
      if (!param?.time) {
        setHover(null)
        return
      }
      const p = param.seriesData.get(price)
      const v = param.seriesData.get(vol)
      const src = points.find((x) => x.ts === param.time)
      setHover({ time: src?.time, price: p?.value ?? src?.price, avg: src?.avg, volume: v?.value ?? src?.volume })
    })

    return () => {
      sRef.current = {}
      preLine.current = null
      chart.remove()
      chartRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const s = sRef.current
    if (!s.price || !points.length) return
    const toneUp = (points[points.length - 1]?.price ?? 0) >= (pre ?? points[0].price)
    const tone = toneUp ? up : down
    s.price.applyOptions({
      lineColor: tone,
      topColor: toneUp ? `${up}33` : `${down}33`,
      bottomColor: 'rgba(0,0,0,0)',
    })
    s.price.setData(points.map((p) => ({ time: p.ts, value: p.price })))
    s.avg.setData(points.map((p) => ({ time: p.ts, value: p.avg })))
    s.vol.setData(
      points.map((p) => ({
        time: p.ts,
        value: p.volume,
        color: p.price >= (pre ?? p.price) ? `${up}44` : `${down}44`,
      })),
    )
    if (pre) {
      if (preLine.current) {
        try {
          s.price.removePriceLine(preLine.current)
        } catch {
          /* noop */
        }
      }
      preLine.current = s.price.createPriceLine({
        price: pre,
        color: 'rgba(255,255,255,0.28)',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: '昨收',
      })
    }
    chartsFit(chartRef.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points, pre, up, down])

  const shown = hover || (points.length ? { ...points[points.length - 1], price: points[points.length - 1].price } : null)
  const pct = shown?.price && pre ? ((shown.price / pre - 1) * 100) : null

  return (
    <div className="relative">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-subink mono pb-2 border-b hairline">
        <span className="text-ink">{shown?.time || '—'}</span>
        <span>价 <span className="text-ink">{fmt(shown?.price)}</span></span>
        <span>均 <span className="text-ink">{fmt(shown?.avg)}</span></span>
        {pct != null && (
          <span style={{ color: pct >= 0 ? up : down }}>{pct > 0 ? '+' : ''}{pct.toFixed(2)}%</span>
        )}
        <span>VOL <span className="text-ink">{(shown?.cum_volume || shown?.volume) ? `${((shown.cum_volume || shown.volume) / 1e4).toFixed(1)} 万` : '—'}</span></span>
        <span className="ml-auto text-subink/50">{hover ? '悬停读数' : '分时'}</span>
      </div>
      <div ref={holder} className="w-full h-[340px] md:h-[400px]" />
      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/40 pointer-events-none">
          <span className="flex items-center gap-2 text-[12px] text-subink">
            <span className="w-2 h-2 rounded-full bg-accent animate-ping" />
            载入分时…
          </span>
        </div>
      )}
    </div>
  )
}

function chartsFit(chart) {
  try {
    chart?.timeScale().fitContent()
  } catch {
    /* noop */
  }
}