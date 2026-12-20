import { useEffect, useRef, useState } from 'react'
import { createChart, ColorType, CrosshairMode } from 'lightweight-charts'

const fmt = (v) =>
  v == null ? '—' : Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const hexA = (hex, a) => {
  const h = hex.replace('#', '')
  return `rgba(${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)},${a})`
}

const toArea = (points) => points.map((p) => ({ time: p.time, value: p.close }))

const volData = (points) =>
  points.map((p) => ({
    time: p.time,
    value: p.volume,
    color: p.close >= p.open ? 'rgba(48,209,88,0.25)' : 'rgba(255,69,58,0.25)',
  }))

const BASE_OPTS = {
  layout: {
    background: { type: ColorType.Solid, color: '#000000' },
    textColor: '#A1A1A6',
    fontSize: 11,
    fontFamily: "'SF Mono', ui-monospace, monospace",
    attributionLogo: true,
  },
  grid: {
    vertLines: { color: 'rgba(255,255,255,0.055)' },
    horzLines: { color: 'rgba(255,255,255,0.055)' },
  },
  rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.24 } },
  timeScale: { borderVisible: false, timeVisible: true, secondsVisible: false, rightOffset: 3 },
  crosshair: {
    mode: CrosshairMode.Normal,
    vertLine: { color: 'rgba(41,151,255,0.55)', width: 1, style: 1, labelVisible: false },
    horzLine: { color: 'rgba(41,151,255,0.55)', width: 1, style: 1, labelVisible: true },
  },
  autoSize: true,
}

export default function StockChart({ points, range, type, loading, up, down }) {
  const holder = useRef(null)
  const chartRef = useRef(null)
  const seriesRef = useRef(null)
  const volRef = useRef(null)
  const dataRef = useRef(null)
  const typeRef = useRef(type)
  const [hover, setHover] = useState(null)

  const intraday = range === '1D' || range === '5D'
  const last = points?.[points?.length - 1]
  const tone = points?.length > 1 && last.close >= points[0].close ? up : down

  typeRef.current = type
  dataRef.current = points

  // 1) 图表只创建一次
  useEffect(() => {
    if (!holder.current) return
    const chart = createChart(holder.current, BASE_OPTS)
    chartRef.current = chart

    chart.subscribeCrosshairMove((param) => {
      const s = seriesRef.current
      if (!param?.point || !s || !param.seriesData) {
        setHover(null)
        return
      }
      const raw = param.seriesData.get(s)
      if (!raw) {
        setHover(null)
        return
      }
      // 面积/折线只返回 {time,value}，映射回完整 OHLC 用于读数条
      let d = raw
      if (raw.close === undefined) {
        const pt = dataRef.current?.find((x) => x.time === raw.time)
        d = pt ? { ...pt } : { close: raw.value, open: raw.value, high: raw.value, low: raw.value }
      }
      const v = volRef.current ? param.seriesData.get(volRef.current) : null
      setHover({ ...d, volume: v?.value })
    })

    return () => {
      seriesRef.current = null
      volRef.current = null
      chart.remove()
      chartRef.current = null
    }
  }, [])

  // 2) 形态切换：重建 series 并回填数据
  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return

    try {
      if (seriesRef.current) chart.removeSeries(seriesRef.current)
      if (volRef.current) chart.removeSeries(volRef.current)
    } catch {
      /* 随旧图表销毁 */
    }
    seriesRef.current = null
    volRef.current = null
    setHover(null)

    const common = {
      priceLineVisible: false,
      lastValueVisible: false,
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    }

    if (typeRef.current === 'candle') {
      seriesRef.current = chart.addCandlestickSeries({
        ...common,
        upColor: up,
        downColor: down,
        borderVisible: false,
        wickUpColor: up,
        wickDownColor: down,
      })
    } else {
      seriesRef.current = chart.addAreaSeries({
        ...common,
        lineColor: tone,
        lineWidth: 2,
        topColor: hexA(tone, 0.2),
        bottomColor: 'rgba(0,0,0,0)',
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 3,
        crosshairMarkerBorderColor: '#000000',
        crosshairMarkerBackgroundColor: tone,
      })
    }

    volRef.current = chart.addHistogramSeries({
      priceScaleId: '',
      priceFormat: { type: 'volume' },
      priceLineVisible: false,
      lastValueVisible: false,
    })
    try {
      chart.priceScale('').applyOptions({ scaleMargins: { top: 0.86, bottom: 0 } })
    } catch {
      /* 忽略空 ID 告警 */
    }

    if (dataRef.current?.length) {
      seriesRef.current.setData(typeRef.current === 'candle' ? dataRef.current : toArea(dataRef.current))
      volRef.current.setData(volData(dataRef.current))
      chart.timeScale().fitContent()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [type])

  // 3) 数据更新
  useEffect(() => {
    const chart = chartRef.current
    if (!chart || !seriesRef.current || !points?.length) return
    seriesRef.current.setData(typeRef.current === 'candle' ? points : toArea(points))
    volRef.current?.setData(volData(points))
    chart.applyOptions({ timeScale: { timeVisible: intraday } })
    chart.timeScale().fitContent()
  }, [points, intraday])

  // 4) 趋势色 / 市场配色（只改颜色，不重建 series）
  useEffect(() => {
    const s = seriesRef.current
    if (!s) return
    if (type === 'candle') {
      s.applyOptions({ upColor: up, downColor: down, wickUpColor: up, wickDownColor: down })
    } else {
      s.applyOptions({
        lineColor: tone,
        topColor: hexA(tone, 0.2),
        crosshairMarkerBackgroundColor: tone,
      })
    }
  }, [tone, up, down, type])

  const shown = hover || last
  const base = points?.[0]?.close

  return (
    <section className="mt-6">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-subink mono pb-3 border-b hairline">
        <span>O <span className="text-ink">{fmt(shown?.open)}</span></span>
        <span>H <span className="text-ink">{fmt(shown?.high)}</span></span>
        <span>L <span className="text-ink">{fmt(shown?.low)}</span></span>
        <span>C <span className="text-ink">{fmt(shown?.close)}</span></span>
        {shown?.volume != null && (
          <span className="hidden sm:inline">
            VOL <span className="text-ink">{(shown.volume / 1e4).toFixed(1)} 万</span>
          </span>
        )}
        {range === '1D' && <span className="ml-auto text-subink/70">{hover ? '悬停读数' : '最新'}</span>}
      </div>

      <div className="relative w-full overflow-hidden">
        <div ref={holder} className="w-full h-[320px] md:h-[420px]" />
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/40 pointer-events-none">
            <span className="flex items-center gap-2 text-[12px] text-subink">
              <span className="w-2 h-2 rounded-full bg-accent animate-ping" />
              载入走势…
            </span>
          </div>
        )}
      </div>

      {base ? (
        <div className="mt-3 text-[11px] text-subink mono">
          区间涨跌{' '}
          <span style={{ color: (last?.close ?? 0) >= base ? up : down }}>
            {(((last.close - base) / base) * 100).toFixed(2)}%
          </span>
          <span className="ml-3 text-subink/60">{intraday ? '分钟线' : '日线'}</span>
        </div>
      ) : null}
    </section>
  )
}
