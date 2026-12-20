import { useEffect, useMemo, useRef, useState } from 'react'
import { ColorType, CrosshairMode, LineStyle, createChart } from 'lightweight-charts'

const MA_DEFS = [
  { key: 'ma5', label: 'MA5', color: '#FFD60A' },
  { key: 'ma10', label: 'MA10', color: '#0A84FF' },
  { key: 'ma20', label: 'MA20', color: '#BF5AF2' },
  { key: 'ma60', label: 'MA60', color: '#64D2FF' },
]

const BOLL_DEFS = [
  { key: 'boll_up', label: 'UP', color: '#8E8E93', style: LineStyle.Dashed },
  { key: 'boll_mid', label: 'MID', color: '#FF9F0A', style: LineStyle.Dotted },
  { key: 'boll_low', label: 'LOW', color: '#8E8E93', style: LineStyle.Dashed },
]

// 中文刻度：月初显示「M月」，其余显示「M/D」
const fmtTick = (time) => {
  if (typeof time === 'string') {
    const [, mm, dd] = time.split('-')
    if (!mm) return time
    return `${Number(mm)}/${Number(dd)}`
  }
  if (typeof time === 'number') {
    const d = new Date(time * 1000)
    return `${d.getUTCHours().toString().padStart(2, '0')}:${d.getUTCMinutes().toString().padStart(2, '0')}`
  }
  return ''
}

const RSI_DEFS = [
  { key: 'rsi6', label: 'RSI6', color: '#FFD60A' },
  { key: 'rsi12', label: 'RSI12', color: '#0A84FF' },
  { key: 'rsi24', label: 'RSI24', color: '#BF5AF2' },
]

const baseOpts = () => ({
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
  timeScale: { borderVisible: false, timeVisible: false, secondsVisible: false, rightOffset: 4, barSpacing: 6, tickMarkFormatter: fmtTick },
  crosshair: {
    mode: CrosshairMode.Normal,
    vertLine: { color: 'rgba(41,151,255,0.5)', width: 1, style: LineStyle.Dashed, labelVisible: false },
    horzLine: { color: 'rgba(41,151,255,0.5)', width: 1, style: LineStyle.Dashed, labelVisible: true },
  },
  handleScroll: { mouseWheel: true, pressedMouseMove: true },
  autoSize: true,
})

const fmt = (v) =>
  v == null ? '—' : Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export default function KLineChart({ data, indicators, up, down, loading }) {
  const mainRef = useRef(null)
  const subRef = useRef(null)
  const charts = useRef({ main: null, sub: null })
  const series = useRef({})
  const chartSubSeries = useRef({})
  const [hover, setHover] = useState(null)

  const points = useMemo(() => data?.points || [], [data])
  const showSub = indicators.macd || indicators.rsi
  const last = points[points.length - 1]

  // 1) 建图（只一次）
  useEffect(() => {
    if (!mainRef.current) return
    const main = createChart(mainRef.current, baseOpts())
    main.priceScale('right').applyOptions({ scaleMargins: { top: 0.08, bottom: 0.26 } })
    charts.current.main = main

    const candle = main.addCandlestickSeries({
      priceLineVisible: true,
      priceLineColor: 'rgba(255,255,255,0.35)',
      priceLineStyle: LineStyle.Dotted,
      lastValueVisible: true,
      priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
    })
    const vol = main.addHistogramSeries({
      priceScaleId: 'vol',
      priceFormat: { type: 'volume' },
      priceLineVisible: false,
      lastValueVisible: false,
    })
    main.priceScale('vol').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } })

    const maSeries = {}
    MA_DEFS.forEach((d) => {
      maSeries[d.key] = main.addLineSeries({
        color: d.color,
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
      })
    })
    const bollSeries = {}
    BOLL_DEFS.forEach((d) => {
      bollSeries[d.key] = main.addLineSeries({
        color: d.color,
        lineWidth: 1,
        lineStyle: d.style,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
      })
    })
    series.current = { candle, vol, ...maSeries, ...bollSeries }

    main.subscribeCrosshairMove((param) => {
      if (!param?.point || !param.time) {
        setHover(null)
        return
      }
      const bar = param.seriesData.get(candle)
      const v = param.seriesData.get(vol)
      if (!bar) {
        setHover(null)
        return
      }
      const idx = points.findIndex((p) => p.date === bar.time)
      const src = idx >= 0 ? points[idx] : null
      setHover({ ...(src || {}), ...bar, volume: v?.value ?? src?.volume })
    })

    return () => {
      series.current = {}
      main.remove()
      charts.current.main = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 2) 副图（MACD / RSI）随开关与高度变化重建
  useEffect(() => {
    const subEl = subRef.current
    if (!subEl) return
    if (!showSub) {
      if (charts.current.sub) {
        charts.current.sub.remove()
        charts.current.sub = null
      }
      return
    }
    if (charts.current.sub) return

    const sub = createChart(subEl, {
      ...baseOpts(),
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.15, bottom: 0.12 } },
      timeScale: { borderVisible: false, timeVisible: false, secondsVisible: false, rightOffset: 4, barSpacing: 6, tickMarkFormatter: fmtTick },
    })
    chartSubSeries.current = {}
    charts.current.sub = sub

    const sub_s = chartSubSeries.current
    // MACD 与 RSI 同时开启时上下分区显示，互不遮挡
    const both = indicators.macd && indicators.rsi
    const macdScale = both ? 'macd' : 'right'
    const rsiScale = both ? 'rsi' : 'right'

    if (indicators.macd) {
      sub_s.macdHist = sub.addHistogramSeries({
        priceScaleId: macdScale, priceLineVisible: false, lastValueVisible: false,
      })
      sub_s.dif = sub.addLineSeries({
        priceScaleId: macdScale, color: '#FFD60A', lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
      })
      sub_s.dea = sub.addLineSeries({
        priceScaleId: macdScale, color: '#0A84FF', lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
      })
      sub_s.dif.createPriceLine({
        price: 0, color: 'rgba(255,255,255,0.18)', lineWidth: 1,
        lineStyle: LineStyle.Dotted, axisLabelVisible: false,
      })
    }
    if (indicators.rsi) {
      RSI_DEFS.forEach((d) => {
        sub_s[d.key] = sub.addLineSeries({
          priceScaleId: rsiScale, color: d.color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
        })
      })
      ;[30, 70].forEach((lvl) =>
        sub_s.rsi6?.createPriceLine({
          price: lvl, color: 'rgba(255,255,255,0.16)', lineWidth: 1,
          lineStyle: LineStyle.Dashed, axisLabelVisible: !both, title: String(lvl),
        }),
      )
    }
    if (both) {
      sub.priceScale('macd').applyOptions({
        scaleMargins: { top: 0.02, bottom: 0.55 }, borderVisible: false, visible: false,
      })
      sub.priceScale('rsi').applyOptions({
        scaleMargins: { top: 0.62, bottom: 0.02 }, borderVisible: false, visible: true,
      })
    }

    // 主副图时间轴联动
    const link = (a, b) => {
      const handler = (r) => {
        if (r) b.timeScale().setVisibleLogicalRange(r)
      }
      a.timeScale().subscribeVisibleLogicalRangeChange(handler)
      return () => a.timeScale().unsubscribeVisibleLogicalRangeChange(handler)
    }
    const un1 = charts.current.main ? link(charts.current.main, sub) : () => {}
    const un2 = link(sub, charts.current.main)
    return () => {
      un1()
      un2()
      chartSubSeries.current = {}
      sub.remove()
      charts.current.sub = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showSub, indicators.macd, indicators.rsi])

  // 3) 回填数据 + 显隐
  useEffect(() => {
    const s = series.current
    if (!s.candle || !points.length) return

    s.candle.applyOptions({ upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false })
    s.candle.setData(points.map((p) => ({ time: p.date, open: p.open, high: p.high, low: p.low, close: p.close })))
    s.vol.setData(
      points.map((p) => ({
        time: p.date,
        value: p.volume,
        color: p.close >= p.open ? `${up}55` : `${down}55`,
      })),
    )

    MA_DEFS.forEach((d) => {
      const line = s[d.key]
      if (!line) return
      line.applyOptions({ visible: indicators.ma })
      if (indicators.ma) {
        line.setData(points.filter((p) => p[d.key] != null).map((p) => ({ time: p.date, value: p[d.key] })))
      }
    })
    BOLL_DEFS.forEach((d) => {
      const line = s[d.key]
      if (!line) return
      line.applyOptions({ visible: indicators.boll })
      if (indicators.boll) {
        line.setData(points.filter((p) => p[d.key] != null).map((p) => ({ time: p.date, value: p[d.key] })))
      }
    })

    const markers = (data?.signals || [])
      .filter((sig) => {
        if (sig.type === 'volume_spike') return indicators.vol
        return true
      })
      .map((sig) => ({
        time: sig.date,
        position: sig.type === 'limit_down' ? 'aboveBar' : 'belowBar',
        color: sig.type === 'limit_down' ? down : sig.type === 'limit_up' ? up : '#FF9F0A',
        shape: sig.type === 'volume_spike' ? 'circle' : sig.type === 'limit_down' ? 'arrowDown' : 'arrowUp',
        text: sig.label,
      }))
    s.candle.setMarkers(markers)

    charts.current.main?.timeScale().fitContent()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points, indicators.ma, indicators.boll, indicators.vol, up, down, data?.signals])

  // 4) 副图数据
  useEffect(() => {
    const s = chartSubSeries.current
    if (!points.length) return
    if (indicators.macd && s.macdHist) {
      s.macdHist.setData(
        points.filter((p) => p.macd != null).map((p) => ({
          time: p.date,
          value: p.macd,
          color: p.macd >= 0 ? `${up}88` : `${down}88`,
        })),
      )
      s.dif?.setData(points.filter((p) => p.dif != null).map((p) => ({ time: p.date, value: p.dif })))
      s.dea?.setData(points.filter((p) => p.dea != null).map((p) => ({ time: p.date, value: p.dea })))
    }
    if (indicators.rsi && s.rsi6) {
      RSI_DEFS.forEach((d) => {
        s[d.key]?.setData(points.filter((p) => p[d.key] != null).map((p) => ({ time: p.date, value: p[d.key] })))
      })
    }
    charts.current.sub?.timeScale().fitContent()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points, indicators.macd, indicators.rsi])

  const shown = hover || last

  return (
    <div className="relative">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-subink mono pb-2 border-b hairline">
        <span>O <span className="text-ink">{fmt(shown?.open)}</span></span>
        <span>H <span className="text-ink">{fmt(shown?.high)}</span></span>
        <span>L <span className="text-ink">{fmt(shown?.low)}</span></span>
        <span>C <span className="text-ink">{fmt(shown?.close)}</span></span>
        <span>VOL <span className="text-ink">{shown?.volume ? `${(shown.volume / 1e4).toFixed(1)} 万` : '—'}</span></span>
        {shown?.pct != null && (
          <span style={{ color: shown.pct >= 0 ? up : down }}>{shown.pct > 0 ? '+' : ''}{shown.pct}%</span>
        )}
        {indicators.ma && shown?.ma20 != null && (
          <span className="hidden sm:inline text-subink/80">MA20 {fmt(shown.ma20)}</span>
        )}
        <span className="ml-auto text-subink/50">{hover ? '悬停读数' : '最新'}</span>
      </div>

      <div ref={mainRef} className="w-full h-[340px] md:h-[400px]" />

      {showSub && (
        <>
          <div className="flex items-center gap-3 pt-2 text-[10px] text-subink/70 mono">
            {indicators.macd && (
              <>
                <span className="text-[#FFD60A]">DIF {shown?.dif ?? '—'}</span>
                <span className="text-[#0A84FF]">DEA {shown?.dea ?? '—'}</span>
                <span style={{ color: (shown?.macd ?? 0) >= 0 ? up : down }}>MACD {shown?.macd ?? '—'}</span>
              </>
            )}
            {indicators.macd && indicators.rsi && <span className="text-subink/25">|</span>}
            {indicators.rsi &&
              RSI_DEFS.map((d) => (
                <span key={d.key} style={{ color: d.color }}>
                  {d.label} {shown?.[d.key] ?? '—'}
                </span>
              ))}
          </div>
          <div
            ref={subRef}
            className={`w-full ${indicators.macd && indicators.rsi ? 'h-[180px]' : 'h-[110px]'}`}
          />
        </>
      )}

      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/40 pointer-events-none">
          <span className="flex items-center gap-2 text-[12px] text-subink">
            <span className="w-2 h-2 rounded-full bg-accent animate-ping" />
            载入行情…
          </span>
        </div>
      )}
    </div>
  )
}