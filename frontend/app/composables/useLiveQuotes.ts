import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { LiveQuote } from '~/types/realtime'

/**
 * 浏览器端 A 股实时行情引擎。
 *
 * 静态站点没有常驻后端，历史快照里的价格只到快照生成时点；这里用腾讯公开行情
 * 接口的 JSONP（script 标签，免 CORS）在浏览器内直接拉取最新价，实时覆盖账户、
 * 持仓和成交的价格。交易时段 5 秒一轮，休市自动降频。
 */

const QUOTE_BASE = 'https://qt.gtimg.cn/q='
const MAX_BATCH = 50
const REQUEST_TIMEOUT_MS = 5000

export function tcOf(code: string): string {
  const c = String(code || '').trim().toLowerCase()
  if (c.startsWith('sh') || c.startsWith('sz') || c.startsWith('bj')) return c
  const digits = c.split('.')[0] || ''
  // 北交所 920xxx / 8xxxxx / 4xxxxx 必须先于沪市 900xxx 判断
  if (digits.startsWith('92') || digits.startsWith('8') || digits.startsWith('4')) return `bj${digits}`
  if (digits.startsWith('6') || digits.startsWith('9') || digits.startsWith('5')) return `sh${digits}`
  return `sz${digits}`
}

function pad2(n: number): string {
  return n < 10 ? `0${n}` : String(n)
}

export interface CnClock {
  date: string
  time: string
  hm: number
  weekday: number
  minutes: number
}

/** 取北京时间（不依赖设备本地时区）。 */
export function cnClock(): CnClock {
  const now = new Date()
  let y = now.getFullYear()
  let mo = now.getMonth() + 1
  let d = now.getDate()
  let hh = now.getHours()
  let mm = now.getMinutes()
  let ss = now.getSeconds()
  try {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).formatToParts(now)
    const get = (type: string) => Number(parts.find((p) => p.type === type)?.value || 0)
    y = get('year')
    mo = get('month')
    d = get('day')
    hh = get('hour') % 24
    mm = get('minute')
    ss = get('second')
  } catch {
    /* 兜底用本地时间 */
  }
  const date = `${y}-${pad2(mo)}-${pad2(d)}`
  const weekday = new Date(Date.UTC(y, mo - 1, d)).getUTCDay()
  return {
    date,
    time: `${pad2(hh)}:${pad2(mm)}:${pad2(ss)}`,
    hm: hh * 100 + mm,
    weekday,
    minutes: hh * 60 + mm,
  }
}

export function marketPhaseOf(c: CnClock): string {
  if (c.weekday === 0 || c.weekday === 6) return '周末休市'
  if (c.minutes < 9 * 60 + 15) return '未开盘'
  if (c.minutes < 9 * 60 + 30) return '集合竞价'
  if (c.minutes < 11 * 60 + 30) return '交易中'
  if (c.minutes < 13 * 60) return '午间休市'
  if (c.minutes < 15 * 60) return '交易中'
  return '已收盘'
}

export function pollIntervalFor(phase: string): number {
  if (phase === '交易中' || phase === '集合竞价') return 5000
  if (phase === '午间休市') return 20000
  if (phase === '未开盘') return 30000
  if (phase === '已收盘') return 60000
  return 120000
}

export function isTradingPhase(phase: string): boolean {
  return phase === '交易中' || phase === '集合竞价'
}

export function formatQuoteClock(raw: string): { date: string; time: string } {
  const s = String(raw || '')
  if (s.length >= 14) {
    return { date: `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`, time: `${s.slice(8, 10)}:${s.slice(10, 12)}:${s.slice(12, 14)}` }
  }
  if (s.includes(' ')) {
    const [date = '', time = ''] = s.split(' ')
    return { date, time }
  }
  if (s.length === 8 && /^\d{8}$/.test(s)) {
    return { date: `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`, time: '' }
  }
  return { date: '', time: s.length === 6 && /^\d{6}$/.test(s) ? `${s.slice(0, 2)}:${s.slice(2, 4)}:${s.slice(4, 6)}` : s }
}

export function parseTencentQuote(tc: string, raw: unknown): LiveQuote | null {
  if (!raw) return null
  const p = String(raw).split('~')
  if (p.length < 50) return null
  const price = Number(p[3])
  if (!(price > 0)) return null
  const bids: { price: number; volume: number }[] = []
  const asks: { price: number; volume: number }[] = []
  for (let i = 0; i < 5; i++) {
    const bp = Number(p[9 + i * 2]) || 0
    const bv = Number(p[10 + i * 2]) || 0
    const ap = Number(p[19 + i * 2]) || 0
    const av = Number(p[20 + i * 2]) || 0
    if (bp > 0) bids.push({ price: bp, volume: bv })
    if (ap > 0) asks.push({ price: ap, volume: av })
  }
  const clock = formatQuoteClock(String(p[30] || ''))
  const prev = Number(p[4]) || 0
  let pct = Number(p[32]) || 0
  if (!pct && prev > 0) pct = (price / prev - 1) * 100
  return {
    tc,
    code: String(p[2] || tc.replace(/^(sh|sz|bj)/, '')),
    name: String(p[1] || ''),
    price,
    prev,
    open: Number(p[5]) || 0,
    high: Number(p[33]) || 0,
    low: Number(p[34]) || 0,
    pct,
    change: Number(p[31]) || (prev > 0 ? price - prev : 0),
    time: String(p[30] || ''),
    date: clock.date,
    quoteTime: clock.time,
    // 腾讯接口：成交量/外盘/内盘单位是「手」，成交额单位是「万元」；统一换算为股与元。
    volume: (Number(p[6]) || 0) * 100,
    amount: (Number(p[37]) || 0) * 10000,
    turnover: Number(p[38]) || 0,
    amplitude: Number(p[43]) || 0,
    volRatio: Number(p[49]) || 0,
    avg: Number(p[51]) || 0,
    limitUp: Number(p[47]) || 0,
    limitDown: Number(p[48]) || 0,
    outer: (Number(p[7]) || 0) * 100,
    inner: (Number(p[8]) || 0) * 100,
    bids,
    asks,
  }
}

function loadBatch(batch: string[], seq: number): Promise<Record<string, LiveQuote>> {
  return new Promise((resolve) => {
    const win = window as unknown as Record<string, unknown>
    // 请求前清除旧全局变量，避免网络超时或失败时误把旧缓存当成新行情
    for (const tc of batch) {
      try {
        delete win[`v_${tc}`]
      } catch {
        win[`v_${tc}`] = undefined
      }
    }
    const sc = document.createElement('script')
    sc.charset = 'gbk'
    sc.async = true
    sc.src = `${QUOTE_BASE}${batch.join(',')}&_r=${Date.now()}_${Math.floor(Math.random() * 100000)}_${seq}`
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      try {
        sc.remove()
      } catch {
        /* 忽略 */
      }
      const out: Record<string, LiveQuote> = {}
      for (const tc of batch) {
        try {
          const q = parseTencentQuote(tc, win[`v_${tc}`])
          if (q) out[tc] = q
        } catch {
          /* 单个行情解析失败不影响整批 */
        }
      }
      resolve(out)
    }
    sc.onload = finish
    sc.onerror = finish
    window.setTimeout(finish, REQUEST_TIMEOUT_MS)
    document.head.appendChild(sc)
  })
}

export function useLiveQuotes() {
  const quotes = ref<Record<string, LiveQuote>>({})
  const loading = ref(false)
  const connected = ref(false)
  const error = ref('')
  const lastFetchAt = ref('')
  const lastErrorAt = ref('')
  let seq = 0
  let disposed = false

  async function fetchQuotes(codes: string[]): Promise<void> {
    if (typeof window === 'undefined' || disposed) return
    const seen = new Set<string>()
    const list: string[] = []
    for (const raw of codes) {
      const tc = tcOf(raw)
      if (tc && !seen.has(tc)) {
        seen.add(tc)
        list.push(tc)
      }
    }
    if (!list.length) {
      connected.value = false
      return
    }
    loading.value = true
    const mySeq = ++seq
    try {
      const batches: string[][] = []
      for (let i = 0; i < list.length; i += MAX_BATCH) batches.push(list.slice(i, i + MAX_BATCH))
      const results = await Promise.all(batches.map((b) => loadBatch(b, mySeq)))
      if (disposed || mySeq !== seq) return
      const merged = { ...quotes.value }
      let ok = 0
      for (const part of results) {
        for (const [tc, q] of Object.entries(part)) {
          merged[tc] = q
          ok++
        }
      }
      if (ok > 0) {
        quotes.value = merged
        connected.value = true
        error.value = ''
        lastFetchAt.value = cnClock().time
      } else {
        connected.value = false
        error.value = '实时行情接口暂不可用，显示快照价'
        lastErrorAt.value = cnClock().time
      }
    } catch {
      if (!disposed && mySeq === seq) {
        connected.value = false
        error.value = '实时行情接口暂不可用，显示快照价'
        lastErrorAt.value = cnClock().time
      }
    } finally {
      if (!disposed && mySeq === seq) loading.value = false
    }
  }

  function dispose() {
    disposed = true
    seq++
  }

  return { quotes, loading, connected, error, lastFetchAt, lastErrorAt, fetchQuotes, dispose }
}

export function useMarketClock() {
  // 预渲染与首屏水合统一使用占位时间，避免静态 HTML 的构建时刻与浏览器当前时刻不一致导致水合告警；
  // onMounted 之后再切到真实北京时间。
  const clock = ref<CnClock>({ date: '', time: '--:--:--', hm: 0, weekday: -1, minutes: -1 })
  let timer: ReturnType<typeof setInterval> | null = null
  onMounted(() => {
    clock.value = cnClock()
    timer = setInterval(() => {
      clock.value = cnClock()
    }, 1000)
  })
  onBeforeUnmount(() => {
    if (timer) clearInterval(timer)
  })
  const phase = computed(() => marketPhaseOf(clock.value))
  return { clock, phase }
}