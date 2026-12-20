import { useEffect, useMemo, useRef } from 'react'
import { ColorType, LineStyle, createChart } from 'lightweight-charts'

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

const PICK = ['sh000001', 'sh000300', 'sz399006']
const COLORS = { self: '#FFFFFF', sh000001: '#0A84FF', sh000300: '#FF9F0A', sz399006: '#BF5AF2' }

/** 个股与大盘的归一化收益率对比（起点统一为 0%）。 */
export default function CompareChart({ compare, up, down }) {
  const holder = useRef(null)
  const chartRef = useRef(null)
  const sRef = useRef({})

  const stock = useMemo(() => compare?.stock?.points || [], [compare])
  const benches = useMemo(
    () => (compare?.benchmarks || []).filter((b) => PICK.includes(b.code)),
    [compare],
  )

  useEffect(() => {
    if (!holder.current) return
    const chart = createChart(holder.current, {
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
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.15, bottom: 0.12 } },
      timeScale: { borderVisible: false, timeVisible: false, rightOffset: 2, barSpacing: 4, tickMarkFormatter: fmtTick },
      crosshair: {
        vertLine: { color: 'rgba(41,151,255,0.45)', width: 1, style: LineStyle.Dashed, labelVisible: false },
        horzLine: { color: 'rgba(41,151,255,0.45)', width: 1, style: LineStyle.Dashed, labelVisible: true },
      },
      autoSize: true,
    })
    chartRef.current = chart
    const self = chart.addLineSeries({
      color: COLORS.self,
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: true,
      priceFormat: { type: 'custom', formatter: (v) => `${v > 0 ? '+' : ''}${v.toFixed(1)}%` },
    })
    self.createPriceLine({
      price: 0,
      color: 'rgba(255,255,255,0.2)',
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      axisLabelVisible: false,
    })
    const others = {}
    PICK.forEach((code) => {
      others[code] = chart.addLineSeries({
        color: COLORS[code],
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
      })
    })
    sRef.current = { self, others }
    return () => {
      sRef.current = {}
      chart.remove()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    const s = sRef.current
    if (!s.self) return
    s.self.setData(stock.map((p) => ({ time: p.date, value: p.value })))
    PICK.forEach((code) => {
      const b = benches.find((x) => x.code === code)
      s.others[code]?.setData((b?.points || []).map((p) => ({ time: p.date, value: p.value })))
    })
    chartRef.current?.timeScale().fitContent()
  }, [stock, benches])

  return (
    <div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pb-2 text-[10px] text-subink/70">
        <span className="flex items-center gap-1.5">
          <span className="w-2.5 h-px" style={{ background: COLORS.self }} />
          个股
        </span>
        {benches.map((b) => (
          <span key={b.code} className="flex items-center gap-1.5">
            <span className="w-2.5 h-px" style={{ background: COLORS[b.code] || '#8E8E93' }} />
            {b.name}
          </span>
        ))}
        <span className="ml-auto">归一化收益率（区间起点 = 0%）</span>
      </div>
      <div ref={holder} className="w-full h-[200px]" />
    </div>
  )
}