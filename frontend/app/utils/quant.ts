export function priceDigits(v: number | null | undefined): number {
  return Math.abs(Number(v || 0)) < 10 ? 3 : 2
}

export function fmtPrice(v: number | null | undefined, digits?: number): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return n.toFixed(digits ?? priceDigits(n))
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  return Number(v).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function fmtInt(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  return Math.round(Number(v)).toLocaleString('zh-CN')
}

export function fmtMoney(v: number | null | undefined, digits = 2): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  const sign = n < 0 ? '-' : ''
  return `${sign}¥${Math.abs(n).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
}

export function fmtSignedMoney(v: number | null | undefined, digits = 2): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  const sign = n > 0 ? '+' : n < 0 ? '-' : ''
  return `${sign}¥${Math.abs(n).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
}

/** 大额数字用万 / 亿显示，统一带人民币 ¥ 符号，便于 KPI 和账户行快速阅读。 */
export function fmtBig(v: number | null | undefined, digits = 2): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  const abs = Math.abs(n)
  const sign = n < 0 ? '-' : ''
  if (abs >= 1e8) return `${sign}¥${(abs / 1e8).toFixed(digits)} 亿`
  if (abs >= 1e4) return `${sign}¥${(abs / 1e4).toFixed(digits)} 万`
  return `${sign}¥${abs.toFixed(0)}`
}

export function fmtSignedBig(v: number | null | undefined, digits = 2): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  if (n === 0) return fmtBig(0, digits)
  return `${n > 0 ? '+' : ''}${fmtBig(n, digits)}`
}

export function fmtPct(v: number | null | undefined, digits = 2, signed = true): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  const sign = signed && n > 0 ? '+' : ''
  return `${sign}${n.toFixed(digits)}%`
}

export function clsOf(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return ''
  const n = Number(v)
  return n > 0 ? 'up' : n < 0 ? 'down' : 'flat'
}

export function fmtVolumeHands(volume: number | null | undefined): string {
  if (volume == null || Number.isNaN(Number(volume))) return '—'
  const hands = Number(volume) / 100
  if (hands >= 1e4) return `${(hands / 1e4).toFixed(2)} 万手`
  return `${fmtInt(hands)} 手`
}

export function fmtAmountYi(amount: number | null | undefined): string {
  if (amount == null || Number.isNaN(Number(amount))) return '—'
  return `${(Number(amount) / 1e8).toFixed(2)} 亿`
}

export function statusLabel(s?: string): string {
  if (s === 'FILLED') return '已成交'
  if (s === 'SKIPPED') return '已跳过'
  if (s === 'PENDING') return '待成交'
  if (s === 'CANCELLED') return '已撤单'
  return s || '—'
}