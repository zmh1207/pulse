export const signed = (n) => `${n > 0 ? '+' : ''}${Number(n).toFixed(2)}`

export function compact(n, unit = '') {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  const abs = Math.abs(n)
  if (abs >= 1e12) return `${(n / 1e12).toFixed(2)} 万亿${unit}`
  if (abs >= 1e8) return `${(n / 1e8).toFixed(2)} 亿${unit}`
  if (abs >= 1e4) return `${(n / 1e4).toFixed(2)} 万${unit}`
  return `${n.toFixed(2)}${unit}`
}

export function volumeLabel(n) {
  if (n === null || n === undefined) return '—'
  if (n >= 1e8) return `${(n / 1e8).toFixed(2)} 亿股`
  if (n >= 1e4) return `${(n / 1e4).toFixed(2)} 万股`
  return `${n} 股`
}
