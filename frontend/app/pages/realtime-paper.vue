<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>盘中模拟实盘 · 34 套账户</h1>
      <p class="tool-lead">
        用实时行情驱动的模拟实盘：34 套策略各自管理 100 万虚拟账户，盘中按规则产生委托并撮合。页面每 20 秒自动刷新一次静态快照，不会连接你的券商。
        <span class="muted">{{ data?.session_date || '—' }} · {{ data?.market_status || '—' }} · 刷新于 {{ data?.updated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载盘中模拟快照…</p>
    <div v-else-if="error && !data" class="tool-error">
      盘中模拟快照暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="reload">重试</button>
    </div>

    <template v-else-if="data">
      <div class="tool-ctl" style="margin-bottom:8px">
        <span class="rt-live"><i :class="{ on: !isClosed }" />{{ data.market_status || '—' }}</span>
        <span class="tool-sub">行情时间 {{ data.last_quote_time || '—' }} · 基准 {{ data.bench?.name || '沪深300ETF' }} {{ fmt(data.bench?.price, 3) }}（{{ pct(data.bench?.pct) }}）</span>
        <button class="tool-btn sm" type="button" style="margin-left:auto" @click="reload">立即刷新</button>
      </div>

      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">总权益</div><div class="v num">{{ fmtMoney(totals.equity) }}</div><div class="n">现金 {{ fmtMoney(totals.cash) }} · 市值 {{ fmtMoney(totals.market_value) }}</div></div>
        <div class="tool-kpi"><div class="k">今日盈亏</div><div class="v num" :class="chgClass(totals.day_pnl)">{{ fmtSignedMoney(totals.day_pnl) }} <small style="font-size:12px">{{ pct(totals.day_ret_pct) }}</small></div><div class="n">日初权益 {{ fmtMoney(totals.day_start_equity) }}</div></div>
        <div class="tool-kpi"><div class="k">累计盈亏</div><div class="v num" :class="chgClass(totals.total_pnl)">{{ fmtSignedMoney(totals.total_pnl) }} <small style="font-size:12px">{{ pct(totals.total_ret_pct) }}</small></div><div class="n">初始 {{ fmtMoney(totals.initial) }}</div></div>
        <div class="tool-kpi"><div class="k">持仓 / 委托</div><div class="v num">{{ totals.positions_count }} / {{ totals.orders_today }}</div><div class="n">今日成交 {{ totals.trades_today }} 笔 · 去重持仓 {{ (data.aggregate || []).length }} 只</div></div>
      </div>

      <div class="tool-ctl rt-tabs">
        <button type="button" class="tool-btn" :class="{ primary: tab === 'overview' }" @click="tab = 'overview'">资金总览</button>
        <button type="button" class="tool-btn" :class="{ primary: tab === 'accounts' }" @click="tab = 'accounts'">34 个账户</button>
        <button type="button" class="tool-btn" :class="{ primary: tab === 'holdings' }" @click="tab = 'holdings'">合并持仓 ({{ (data.aggregate || []).length }})</button>
        <button type="button" class="tool-btn" :class="{ primary: tab === 'orders' }" @click="tab = 'orders'">委托成交 ({{ (data.orders || []).length }})</button>
      </div>

      <template v-if="tab === 'overview'">
        <section class="tool-card">
          <h3>日内权益曲线 <span class="tool-sub">{{ intraday.length }} 个行情点</span></h3>
          <div v-if="intraday.length > 1" class="rt-chart">
            <svg viewBox="0 0 640 210" preserveAspectRatio="none">
              <line v-for="g in intradayGrid" :key="g.v" x1="58" x2="628" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" />
              <text v-for="g in intradayGrid" :key="`t${g.v}`" x="52" :y="g.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ g.label }}</text>
              <path v-if="intradayPath" :d="intradayPath" fill="none" stroke="#2563eb" stroke-width="2" stroke-linejoin="round" />
            </svg>
            <div class="tool-sub" style="display:flex;justify-content:space-between;padding:0 6px"><span>{{ intraday[0]?.t }}</span><span>{{ intraday[intraday.length - 1]?.t }}</span></div>
          </div>
          <div v-else class="tool-empty">今日暂无分时权益点（开盘后会自动累积）。</div>
        </section>

        <section class="tool-card">
          <h3>34 套账户速览</h3>
          <div class="tool-scroll" style="max-height:520px">
            <table class="tool-table">
              <thead><tr><th>账户</th><th>标签</th><th class="r">现金</th><th class="r">持仓市值</th><th class="r">权益</th><th class="r">今日盈亏</th><th class="r">收益率</th><th class="r">持仓数</th></tr></thead>
              <tbody>
                <tr v-for="a in accountRows" :key="a.id">
                  <td><b>{{ a.name }}</b><div class="tool-sub">{{ a.horizon_label || '—' }}</div></td>
                  <td class="tool-sub" style="max-width:240px">{{ a.tag || '—' }}</td>
                  <td class="r num">{{ fmtMoney(a.cash) }}</td>
                  <td class="r num">{{ fmtMoney(a.marketValue) }}</td>
                  <td class="r num"><b>{{ fmtMoney(a.equity) }}</b></td>
                  <td class="r num" :class="chgClass(a.dayPnl)">{{ fmtSignedMoney(a.dayPnl) }}</td>
                  <td class="r num" :class="chgClass(a.dayPnl)">{{ pct(a.dayPct) }}</td>
                  <td class="r num">{{ a.positionCount }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <template v-else-if="tab === 'accounts'">
        <div class="tool-grid2">
          <section v-for="a in accountRows" :key="a.id" class="tool-card">
            <div class="rt-acc-head">
              <div>
                <h3 style="margin-bottom:2px"><span class="rt-dot" :style="{ background: a.color || '#2563eb' }" />{{ a.name }}</h3>
                <div class="tool-sub">{{ a.horizon_label }} · {{ a.tag }}</div>
              </div>
              <div style="text-align:right">
                <div class="num" style="font-weight:800">{{ fmtMoney(a.equity) }}</div>
                <div class="num" :class="chgClass(a.dayPct)" style="font-size:12px">今日 {{ pct(a.dayPct) }} · 累计 {{ pct(a.totalPct) }}</div>
              </div>
            </div>
            <p class="tool-sub" style="margin:6px 0">{{ a.rule }}</p>
            <div v-if="(a.positions || []).length" class="tool-scroll" style="max-height:230px">
              <table class="tool-table">
                <thead><tr><th>标的</th><th class="r">股数</th><th class="r">成本</th><th class="r">现价</th><th class="r">市值</th><th class="r">今日盈亏</th></tr></thead>
                <tbody>
                  <tr v-for="p in a.positions" :key="p.code">
                    <td><b>{{ p.name }}</b><div class="tool-sub num">{{ p.code }}</div></td>
                    <td class="r num">{{ p.shares }}</td>
                    <td class="r num">{{ fmt(p.costPrice, 2) }}</td>
                    <td class="r num">{{ fmt(p.price, 2) }}</td>
                    <td class="r num">{{ fmtMoney(p.marketValue) }}</td>
                    <td class="r num" :class="chgClass(p.todayPnl)">{{ fmtSignedMoney(p.todayPnl) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="tool-sub">当前空仓 · 现金 {{ fmtMoney(a.cash) }}</div>
          </section>
        </div>
      </template>

      <template v-else-if="tab === 'holdings'">
        <section class="tool-card">
          <div class="tool-ctl">
            <input v-model="holdingQ" class="tool-input" type="search" placeholder="搜索代码 / 名称 / 策略名" />
            <select v-model="holdingSort" class="tool-select" style="margin-left:auto">
              <option value="mv">按市值排序</option><option value="pnl">按今日盈亏排序</option><option value="pnlpct">按盈亏%排序</option>
            </select>
            <span class="tool-cnt">命中 <b>{{ filteredAggregate.length }}</b> 只</span>
          </div>
          <div class="tool-scroll" style="max-height:600px">
            <table class="tool-table">
              <thead><tr><th>标的</th><th class="r">合并股数</th><th class="r">成本</th><th class="r">现价</th><th class="r">涨跌%</th><th class="r">市值</th><th class="r">今日盈亏</th><th class="r">累计盈亏</th><th>持有策略</th></tr></thead>
              <tbody>
                <tr v-for="p in pagedAggregate" :key="p.code">
                  <td><b>{{ p.name }}</b><div class="tool-sub num">{{ p.code }}</div></td>
                  <td class="r num">{{ p.shares }}</td>
                  <td class="r num">{{ fmt(p.cost_price, 2) }}</td>
                  <td class="r num">{{ fmt(p.price, 2) }}</td>
                  <td class="r num" :class="chgClass(p.chg_pct)">{{ pct(p.chg_pct) }}</td>
                  <td class="r num">{{ fmtMoney(p.market_value) }}</td>
                  <td class="r num" :class="chgClass(p.today_pnl)">{{ fmtSignedMoney(p.today_pnl) }}</td>
                  <td class="r num" :class="chgClass(p.pnl)">{{ fmtSignedMoney(p.pnl) }} <span class="tool-sub">{{ pct(p.pnl_pct) }}</span></td>
                  <td class="tool-sub" style="max-width:240px">{{ (p.strategies || []).join('、') }} <span v-if="p.strategy_count > 1">({{ p.strategy_count }})</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="holdingPage <= 1" @click="holdingPage -= 1">上一页</button>
            <span class="num">第 {{ holdingPage }} / {{ holdingPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="holdingPage >= holdingPages" @click="holdingPage += 1">下一页</button>
            <span>每页 {{ PAGE_SIZE }} 条</span>
          </div>
        </section>
      </template>

      <template v-else>
        <section class="tool-card">
          <div class="tool-ctl">
            <input v-model="orderQ" class="tool-input" type="search" placeholder="搜索代码 / 名称 / 策略 / 原因" />
            <select v-model="orderSide" class="tool-select"><option value="">全部方向</option><option value="BUY">买入</option><option value="SELL">卖出</option></select>
            <select v-model="orderStatus" class="tool-select"><option value="">全部状态</option><option value="FILLED">已成交</option><option value="SKIPPED">跳过</option><option value="PENDING">待成交</option></select>
            <span class="tool-cnt">命中 <b>{{ filteredOrders.length }}</b> 笔</span>
          </div>
          <div class="tool-scroll" style="max-height:600px">
            <table class="tool-table">
              <thead><tr><th>时间</th><th>策略</th><th>方向</th><th>标的</th><th class="r">成交价 / 股数</th><th class="r">金额</th><th>状态</th><th>原因 / 跳过</th></tr></thead>
              <tbody>
                <tr v-for="(o, i) in pagedOrders" :key="i">
                  <td class="tool-sub num">{{ o.time }}</td>
                  <td><b>{{ o.sname }}</b></td>
                  <td><span class="tool-tag" :class="o.side === 'BUY' ? 'bad' : 'ok'">{{ o.side === 'BUY' ? '买入' : '卖出' }}</span></td>
                  <td><b>{{ o.name }}</b> <span class="tool-sub num">{{ o.code }}</span></td>
                  <td class="r num">{{ o.fill_price != null ? fmt(o.fill_price, 3) : '—' }}<div class="tool-sub">{{ o.fill_shares ?? '—' }} 股</div></td>
                  <td class="r num">{{ fmtMoney(o.amount ?? o.order_amount) }}</td>
                  <td><span class="tool-tag" :class="o.status === 'FILLED' ? 'ok' : o.status === 'SKIPPED' ? 'warn' : 'brand'">{{ statusLabel(o.status) }}</span></td>
                  <td class="tool-sub" style="max-width:230px">{{ o.reason || o.skip_reason || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="orderPage <= 1" @click="orderPage -= 1">上一页</button>
            <span class="num">第 {{ orderPage }} / {{ orderPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="orderPage >= orderPages" @click="orderPage += 1">下一页</button>
            <span>每页 {{ PAGE_SIZE }} 笔</span>
          </div>
        </section>
      </template>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 盘中数据由本地/云端定时任务写入 JSON 后每 20 秒轮询 · 模拟盘不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

useHead({ title: '盘中模拟实盘 · AlphaScope' })

const PAGE_SIZE = 20
const { data, error, loading, reload } = useClientJson<any>('realtime-paper.json', { cache: false })
let timer: ReturnType<typeof setInterval> | null = null
onMounted(() => { timer = setInterval(() => { reload() }, 20000) })
onBeforeUnmount(() => { if (timer) clearInterval(timer) })

const tab = ref<'overview' | 'accounts' | 'holdings' | 'orders'>('overview')
const totals = computed<Record<string, any>>(() => data.value?.totals || {})
const intraday = computed<any[]>(() => data.value?.day?.intraday || [])
const isClosed = computed(() => Boolean(data.value?.day?.closed) || String(data.value?.market_status || '').includes('收盘'))

const accountRows = computed(() => {
  const accounts = data.value?.accounts || {}
  return Object.entries(accounts).map(([id, acc]: [string, any]) => {
    const positions = Object.entries(acc.positions || {}).map(([code, p]: [string, any]) => {
      const shares = Number(p.shares || 0), price = Number(p.price || 0), prev = Number(p.prev_close || price)
      const mv = shares * price
      return { code, ...p, shares, price, costPrice: Number(p.cost_price || 0), marketValue: mv, todayPnl: shares * (price - prev) }
    })
    const marketValue = positions.reduce((s, p) => s + p.marketValue, 0)
    const equity = Number(acc.cash || 0) + marketValue
    const dayStart = Number(acc.day_start_equity || acc.initial || 1000000)
    const dayPnl = equity - dayStart
    const totalPnl = equity - Number(acc.initial || 1000000)
    return {
      id, ...acc, positions,
      marketValue,
      equity,
      dayPnl,
      dayPct: dayStart ? (dayPnl / dayStart) * 100 : 0,
      totalPct: Number(acc.initial || 1000000) ? (totalPnl / Number(acc.initial || 1000000)) * 100 : 0,
      positionCount: positions.length,
    }
  }).sort((a, b) => b.equity - a.equity)
})

const intradayPath = computed(() => {
  const pts = intraday.value
  if (pts.length < 2) return ''
  const vals = pts.map((p) => Number(p.equity || 0))
  const min = Math.min(...vals), max = Math.max(...vals)
  const span = Math.max(1, max - min)
  return vals.map((v, i) => {
    const x = 58 + (i / (vals.length - 1)) * 570
    const y = 194 - ((v - min) / span) * 174
    return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
  }).join(' ')
})
const intradayGrid = computed(() => {
  const vals = intraday.value.map((p) => Number(p.equity || 0))
  if (!vals.length) return []
  const min = Math.min(...vals), max = Math.max(...vals)
  const span = Math.max(1, max - min)
  return [0, 0.5, 1].map((f) => {
    const v = min + span * f
    const yi = (v / 10000).toFixed(1)
    return { v: yi, label: `${yi}万`, y: 194 - f * 174 }
  })
})

const holdingQ = ref('')
const holdingSort = ref<'mv' | 'pnl' | 'pnlpct'>('mv')
const holdingPage = ref(1)
watch([holdingQ, holdingSort], () => { holdingPage.value = 1 })
const filteredAggregate = computed(() => {
  const kw = holdingQ.value.trim().toLowerCase()
  const list = (data.value?.aggregate || []).filter((p: any) => !kw || `${p.code} ${p.name} ${(p.strategies || []).join(' ')}`.toLowerCase().includes(kw))
  list.sort((a: any, b: any) => {
    if (holdingSort.value === 'pnl') return (b.today_pnl ?? 0) - (a.today_pnl ?? 0)
    if (holdingSort.value === 'pnlpct') return (b.pnl_pct ?? 0) - (a.pnl_pct ?? 0)
    return (b.market_value ?? 0) - (a.market_value ?? 0)
  })
  return list
})
const holdingPages = computed(() => Math.max(1, Math.ceil(filteredAggregate.value.length / PAGE_SIZE)))
watch(holdingPages, (n) => { if (holdingPage.value > n) holdingPage.value = n })
const pagedAggregate = computed(() => filteredAggregate.value.slice((holdingPage.value - 1) * PAGE_SIZE, holdingPage.value * PAGE_SIZE))

const orderQ = ref('')
const orderSide = ref('')
const orderStatus = ref('')
const orderPage = ref(1)
watch([orderQ, orderSide, orderStatus], () => { orderPage.value = 1 })
const filteredOrders = computed(() => {
  const kw = orderQ.value.trim().toLowerCase()
  return (data.value?.orders || []).filter((o: any) => {
    if (orderSide.value && o.side !== orderSide.value) return false
    if (orderStatus.value && o.status !== orderStatus.value) return false
    if (kw && !`${o.code} ${o.name} ${o.sname} ${o.reason || ''} ${o.skip_reason || ''}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const orderPages = computed(() => Math.max(1, Math.ceil(filteredOrders.value.length / PAGE_SIZE)))
watch(orderPages, (n) => { if (orderPage.value > n) orderPage.value = n })
const pagedOrders = computed(() => filteredOrders.value.slice((orderPage.value - 1) * PAGE_SIZE, orderPage.value * PAGE_SIZE))

function statusLabel(s?: string) { return s === 'FILLED' ? '已成交' : s === 'SKIPPED' ? '已跳过' : s === 'PENDING' ? '待成交' : (s || '—') }
function fmt(v?: number | null, d = 2) { return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function fmtMoney(v?: number | null) {
  if (v == null) return '—'
  const abs = Math.abs(Number(v)), sign = Number(v) < 0 ? '-' : ''
  if (abs >= 1e8) return `${sign}${(abs / 1e8).toFixed(2)} 亿`
  if (abs >= 1e4) return `${sign}${(abs / 1e4).toFixed(1)} 万`
  return `${sign}${abs.toFixed(0)}`
}
function fmtSignedMoney(v?: number | null) { if (v == null) return '—'; return `${Number(v) > 0 ? '+' : ''}${fmtMoney(v)}`.replace('+-', '-') }
</script>

<style scoped>
.rt-live { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 800; color: var(--brand); }
.rt-live i { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; display: inline-block; }
.rt-live i.on { background: #16a34a; box-shadow: 0 0 0 3px rgba(22,163,74,.18); }
.rt-tabs { margin: 2px 0 12px; }
.rt-chart { border: 1px solid var(--line-soft); border-radius: 11px; background: var(--surface-2); padding: 8px 8px 4px; }
.rt-chart svg { display: block; width: 100%; height: 210px; }
.rt-acc-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.rt-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 5px; }
</style>