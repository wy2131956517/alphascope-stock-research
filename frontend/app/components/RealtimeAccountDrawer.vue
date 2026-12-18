<template>
  <div class="ad-backdrop" @click.self="$emit('close')">
    <aside class="ad-panel" aria-label="策略账户详情">
      <header class="ad-head">
        <div class="ad-title-wrap">
          <div class="ad-title">
            <span class="ad-dot" :style="{ background: account.color }" />
            <span class="ad-name">{{ account.displayName }}</span>
            <span v-if="account.alias" class="ad-origin">{{ account.name }}</span>
          </div>
          <div class="ad-sub">
            <span class="tool-tag brand">{{ account.group || '策略账户' }}</span>
            <span>{{ account.tag || account.horizon_label }}</span>
          </div>
        </div>
        <div class="ad-actions">
          <button
            type="button"
            class="ad-icon-btn"
            :class="{ on: pinned }"
            :title="pinned ? '取消置顶' : '置顶关注'"
            @click="$emit('toggle-pin', account.id)"
          >{{ pinned ? '★ 已置顶' : '☆ 置顶' }}</button>
          <button type="button" class="ad-icon-btn" @click="$emit('toggle-hidden', account.id)">
            {{ hidden ? '恢复显示' : '隐藏账户' }}
          </button>
          <button class="ad-close" type="button" aria-label="关闭" @click="$emit('close')">✕</button>
        </div>
      </header>

      <div class="ad-kpis">
        <div class="ad-kpi">
          <span>实时权益</span>
          <b class="num">{{ fmtMoney(account.equity) }}</b>
          <small>初始 {{ fmtBig(account.initial) }}</small>
        </div>
        <div class="ad-kpi">
          <span>今日盈亏</span>
          <b class="num" :class="clsOf(account.day_pnl)">{{ fmtSignedMoney(account.day_pnl) }}</b>
          <small class="num" :class="clsOf(account.day_pnl)">{{ fmtPct(account.day_pct) }}</small>
        </div>
        <div class="ad-kpi">
          <span>累计盈亏</span>
          <b class="num" :class="clsOf(account.total_pnl)">{{ fmtSignedMoney(account.total_pnl) }}</b>
          <small class="num" :class="clsOf(account.total_pnl)">{{ fmtPct(account.total_pct) }}</small>
        </div>
        <div class="ad-kpi">
          <span>仓位 / 现金</span>
          <b class="num">{{ fmtPct(account.position_ratio, 1, false) }}</b>
          <small>现金 {{ fmtBig(account.cash) }} · {{ account.position_count }} 只持仓</small>
        </div>
      </div>

      <section class="ad-card">
        <div class="ad-card-head">
          <h4>账户净值曲线</h4>
          <span class="tool-sub">{{ account.history.length ? `${series[0]?.rawDate || ''} 至 ${series[series.length - 1]?.rawDate || ''}` : '今日起点' }}</span>
        </div>
        <div class="ad-chart">
          <svg :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" role="img" aria-label="账户净值曲线">
            <defs>
              <linearGradient :id="`ad-grad-${account.id}`" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#2563eb" stop-opacity=".18" />
                <stop offset="100%" stop-color="#2563eb" stop-opacity="0" />
              </linearGradient>
            </defs>
            <line v-for="g in chart.grid" :key="g.y" :x1="PAD_L" :x2="W - PAD_R" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" />
            <text v-for="g in chart.grid" :key="`t${g.y}`" :x="PAD_L - 5" :y="g.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ g.label }}</text>
            <line v-if="chart.baseY != null" :x1="PAD_L" :x2="W - PAD_R" :y1="chart.baseY" :y2="chart.baseY" stroke="var(--muted-2)" stroke-dasharray="4 4" />
            <path v-if="chart.area" :d="chart.area" :fill="`url(#ad-grad-${account.id})`" />
            <path v-if="chart.line" :d="chart.line" fill="none" stroke="#2563eb" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
            <circle v-if="chart.last" :cx="chart.last.x" :cy="chart.last.y" r="3.4" fill="#2563eb" stroke="#fff" stroke-width="1.6" />
          </svg>
          <div v-if="!series.length" class="ad-chart-empty">暂无净值数据</div>
        </div>
        <div class="ad-chart-foot">
          <span>区间最高 <b class="num">{{ fmtMoney(chart.max) }}</b></span>
          <span>区间最低 <b class="num">{{ fmtMoney(chart.min) }}</b></span>
          <span>当前 <b class="num" :class="clsOf(account.total_pnl)">{{ fmtMoney(account.equity) }}</b></span>
        </div>
      </section>

      <div class="ad-tabs">
        <button type="button" :class="{ on: innerTab === 'positions' }" @click="innerTab = 'positions'">持仓 {{ account.position_count }}</button>
        <button type="button" :class="{ on: innerTab === 'orders' }" @click="innerTab = 'orders'">今日委托 {{ account.orders_today }}</button>
        <button type="button" :class="{ on: innerTab === 'rules' }" @click="innerTab = 'rules'">规则与备注</button>
      </div>

      <section v-if="innerTab === 'positions'" class="ad-card">
        <div v-if="account.positions.length" class="ad-scroll">
          <table class="tool-table ad-table">
            <thead><tr><th>标的</th><th class="r">现价</th><th class="r">涨跌</th><th class="r">股数</th><th class="r">成本</th><th class="r">市值</th><th class="r">盈亏</th></tr></thead>
            <tbody>
              <tr v-for="p in account.positions" :key="p.code">
                <td>
                  <button type="button" class="ad-stock" @click="$emit('open-stock', p.code, p.name, p.price, p.prev_close)">
                    <b>{{ p.name }}</b><span class="num">{{ p.code }}</span>
                  </button>
                </td>
                <td class="r num">
                  <span :class="[clsOf(p.chg_pct), flashClass(p.tc)]">{{ fmtPrice(p.price) }}</span>
                </td>
                <td class="r num" :class="clsOf(p.chg_pct)">{{ fmtPct(p.chg_pct) }}</td>
                <td class="r num">{{ fmtInt(p.shares) }}</td>
                <td class="r num">{{ fmtPrice(p.cost_price) }}</td>
                <td class="r num">{{ fmtBig(p.market_value) }}</td>
                <td class="r num" :class="clsOf(p.pnl)">
                  {{ fmtSignedBig(p.pnl) }}
                  <div class="tool-sub">{{ fmtPct(p.pnl_pct) }}</div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="tool-empty">当前空仓 · 可用现金 {{ fmtMoney(account.cash) }}</div>
      </section>

      <section v-else-if="innerTab === 'orders'" class="ad-card">
        <div v-if="account.orders.length" class="ad-orders">
          <button
            v-for="(o, i) in account.orders"
            :key="o.order_id || i"
            type="button"
            class="ad-order"
            @click="$emit('open-stock', o.code, o.name, o.fill_price || fallbackOrderPrice(o), o.fill_price || fallbackOrderPrice(o))"
          >
            <div class="ad-order-top">
              <span class="tool-tag" :class="o.side === 'BUY' ? 'bad' : 'ok'">{{ o.side === 'BUY' ? '买入' : '卖出' }}</span>
              <b>{{ o.name }}</b><span class="num tool-sub">{{ o.code }}</span>
              <span class="ad-order-time num">{{ o.date?.slice(5) }} {{ o.time }}</span>
            </div>
            <div class="ad-order-bottom">
              <span class="tool-tag" :class="o.status === 'FILLED' ? 'ok' : o.status === 'SKIPPED' ? 'warn' : 'brand'">{{ statusLabel(o.status) }}</span>
              <span class="num">{{ o.status === 'FILLED' ? `成交 ${fmtPrice(o.fill_price)} × ${fmtInt(o.fill_shares)} 股` : '未成交' }}</span>
              <span class="tool-sub">{{ o.skip_reason || o.reason || '—' }}</span>
            </div>
          </button>
        </div>
        <div v-else class="tool-empty">该账户今日暂无委托记录</div>
      </section>

      <section v-else class="ad-card ad-rules">
        <div class="ad-rule-grid">
          <div><span>期限标签</span><b>{{ account.horizon_label || '—' }}</b></div>
          <div><span>调仓周期</span><b>{{ account.rebalance_days ? `${account.rebalance_days} 个交易日` : '—' }}</b></div>
          <div><span>止损线</span><b>{{ account.stop_loss ? fmtPct(account.stop_loss * 100, 1, false) : '按策略规则' }}</b></div>
          <div><span>最近信号日</span><b class="num">{{ account.last_signal_date || '—' }}</b></div>
        </div>
        <p v-if="account.rule" class="ad-rule-text"><b>选股 / 调仓规则：</b>{{ account.rule }}</p>
        <p v-if="account.regime_rule" class="ad-rule-text"><b>大盘过滤：</b>{{ account.regime_rule }}</p>
        <p v-if="account.stop_rule" class="ad-rule-text"><b>止损 / 卖出：</b>{{ account.stop_rule }}</p>
        <p v-if="account.bias_note" class="ad-bias">风险提示：{{ account.bias_note }}</p>

        <div class="ad-pref">
          <h4>本机账户备注</h4>
          <div class="ad-pref-row">
            <label>自定义别名</label>
            <input v-model="aliasDraft" class="tool-input" type="text" maxlength="24" placeholder="例如：短线主力账户" />
          </div>
          <div class="ad-pref-row">
            <label>备注</label>
            <textarea v-model="noteDraft" class="ad-textarea" rows="2" maxlength="200" placeholder="记录你对这套策略的观察（仅保存在本机浏览器）" />
          </div>
          <div class="ad-pref-foot">
            <span class="tool-sub">别名、备注、置顶和隐藏都保存在本机浏览器，不会改动模拟盘原始数据。</span>
            <button type="button" class="tool-btn sm primary" @click="savePrefs">保存</button>
          </div>
        </div>
      </section>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AccountView, LiveQuote, RealtimeOrder } from '~/types/realtime'
import {
  clsOf, fmtBig, fmtInt, fmtMoney, fmtPct, fmtPrice, fmtSignedBig, fmtSignedMoney, statusLabel,
} from '~/utils/quant'
import { tcOf } from '~/composables/useLiveQuotes'

const props = defineProps<{
  account: AccountView
  pinned: boolean
  hidden: boolean
  note: string
  today: string
  quotes: Record<string, LiveQuote>
  flash: Record<string, string>
}>()

const emit = defineEmits<{
  close: []
  'toggle-pin': [id: string]
  'toggle-hidden': [id: string]
  'open-stock': [code: string, name: string, price: number, prev: number]
  'update-pref': [id: string, patch: { alias?: string; note?: string }]
}>()

const innerTab = ref<'positions' | 'orders' | 'rules'>('positions')
const aliasDraft = ref(props.account.alias || '')
const noteDraft = ref(props.note || '')

watch(
  () => props.account.id,
  () => {
    innerTab.value = 'positions'
    aliasDraft.value = props.account.alias || ''
    noteDraft.value = props.note || ''
  },
)
watch(
  () => props.account.alias,
  (v) => { aliasDraft.value = v || '' },
)
watch(
  () => props.note,
  (v) => { noteDraft.value = v || '' },
)

function savePrefs() {
  emit('update-pref', props.account.id, { alias: aliasDraft.value.trim(), note: noteDraft.value.trim() })
}

function fallbackOrderPrice(o: RealtimeOrder): number {
  return Number(o.fill_price || o.price_hint || 0)
}

function flashClass(tc: string): string {
  const dir = props.flash[tcOf(tc)]
  return dir ? `flash-${dir}` : ''
}

interface SeriesPoint { rawDate: string; label: string; value: number; live: boolean }

const series = computed<SeriesPoint[]>(() => {
  const hist = props.account.history || []
  const pts: SeriesPoint[] = []
  for (const h of hist) {
    if (!h.date || !(h.equity > 0)) continue
    pts.push({ rawDate: h.date, label: h.date.slice(5), value: h.equity, live: false })
  }
  const liveValue = props.account.equity
  const lastPt = pts[pts.length - 1]
  if (lastPt && lastPt.rawDate === props.today) {
    lastPt.value = liveValue
    lastPt.live = true
  } else if (liveValue > 0) {
    if (!pts.length) pts.push({ rawDate: props.account.history[0]?.date || '起点', label: '起点', value: props.account.initial, live: false })
    pts.push({ rawDate: props.today, label: '今日', value: liveValue, live: true })
  }
  return pts
})

const W = 480
const H = 150
const PAD_L = 52
const PAD_R = 12
const PAD_T = 12
const PAD_B = 14

const chart = computed(() => {
  const pts = series.value
  const vals = pts.map((p) => p.value)
  const base = props.account.initial
  const all = vals.length ? [...vals, base] : [base]
  let mn = Math.min(...all)
  let mx = Math.max(...all)
  const span = Math.max(mx - mn, Math.abs(base) * 0.001, 1)
  mn -= span * 0.12
  mx += span * 0.12
  const n = pts.length
  const xAt = (i: number) => (n <= 1 ? PAD_L + (W - PAD_L - PAD_R) / 2 : PAD_L + ((W - PAD_L - PAD_R) * i) / (n - 1))
  const yAt = (v: number) => PAD_T + (H - PAD_T - PAD_B) * (1 - (v - mn) / (mx - mn))
  const coords = pts.map((p, i) => ({ x: xAt(i), y: yAt(p.value) }))
  let line = ''
  let area = ''
  if (coords.length) {
    const firstPt = coords[0]!
    const draw = coords.length === 1 ? [firstPt, { x: firstPt.x + 1, y: firstPt.y }] : coords
    line = `M ${draw.map((c) => `${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(' L ')}`
    const last = draw[draw.length - 1]!
    const first = draw[0]!
    area = `${line} L ${last.x.toFixed(1)} ${H - PAD_B} L ${first.x.toFixed(1)} ${H - PAD_B} Z`
  }
  const grid = [0, 0.5, 1].map((f) => {
    const v = mn + (mx - mn) * f
    return { y: yAt(v), label: fmtBig(v, 1) }
  })
  return {
    line,
    area,
    grid,
    baseY: yAt(base),
    max: vals.length ? Math.max(...vals) : null,
    min: vals.length ? Math.min(...vals) : null,
    last: coords.length ? coords[coords.length - 1] : null,
  }
})
</script>

<style scoped>
.ad-backdrop { position: fixed; inset: 0; z-index: 70; background: rgba(15, 23, 42, .44); display: flex; justify-content: flex-end; }
.ad-panel { width: min(560px, 100vw); height: 100%; overflow-y: auto; background: var(--bg); border-left: 1px solid var(--line); box-shadow: -14px 0 40px rgba(15, 23, 42, .2); padding: 16px 16px 30px; }
.ad-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.ad-title-wrap { min-width: 0; }
.ad-title { display: flex; align-items: baseline; gap: 7px; flex-wrap: wrap; }
.ad-dot { width: 10px; height: 10px; border-radius: 50%; align-self: center; }
.ad-name { font-size: 19px; font-weight: 800; color: var(--ink); }
.ad-origin { font-size: 11px; color: var(--muted-2); }
.ad-sub { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; margin-top: 5px; font-size: 11.5px; color: var(--muted); }
.ad-actions { display: flex; gap: 5px; align-items: center; flex-wrap: wrap; justify-content: flex-end; }
.ad-icon-btn { height: 28px; border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); border-radius: 8px; padding: 0 8px; font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
.ad-icon-btn:hover, .ad-icon-btn.on { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }
.ad-close { width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--line); background: var(--surface); color: var(--muted); cursor: pointer; }
.ad-kpis { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 13px 0 10px; }
.ad-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 11px; padding: 9px 11px; min-width: 0; }
.ad-kpi span { display: block; font-size: 11px; color: var(--muted); font-weight: 700; }
.ad-kpi b { display: block; font-size: 17px; font-weight: 800; margin-top: 2px; color: var(--ink); overflow-wrap: anywhere; }
.ad-kpi small { display: block; font-size: 10.5px; color: var(--muted-2); margin-top: 2px; }
.ad-card { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 11px 12px; margin-bottom: 10px; }
.ad-card-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.ad-card h4 { margin: 0 0 7px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
.ad-chart { position: relative; }
.ad-chart svg { display: block; width: 100%; height: 150px; }
.ad-chart-empty { position: absolute; inset: 0; display: grid; place-items: center; font-size: 12px; color: var(--muted-2); }
.ad-chart-foot { display: flex; gap: 12px; flex-wrap: wrap; font-size: 10.5px; color: var(--muted); margin-top: 4px; }
.ad-chart-foot b { color: var(--ink-2); }
.ad-tabs { display: flex; gap: 6px; margin: 2px 0 9px; flex-wrap: wrap; }
.ad-tabs button { height: 30px; border: 1px solid var(--line); background: var(--surface); color: var(--muted); border-radius: 8px; padding: 0 10px; font-size: 12px; font-weight: 700; cursor: pointer; }
.ad-tabs button.on { background: var(--brand); border-color: var(--brand); color: #fff; }
.ad-scroll { overflow-x: auto; }
.ad-table { min-width: 500px; font-size: 11.5px; }
.ad-table th, .ad-table td { padding: 7px 6px; }
.ad-stock { border: none; background: none; padding: 0; text-align: left; cursor: pointer; font: inherit; color: var(--ink); }
.ad-stock b { display: block; font-size: 12px; }
.ad-stock span { display: block; font-size: 10px; color: var(--muted-2); }
.ad-stock:hover b { color: var(--brand); }
.ad-orders { display: flex; flex-direction: column; gap: 6px; }
.ad-order { border: 1px solid var(--line-soft); background: var(--surface-2); border-radius: 9px; padding: 7px 9px; text-align: left; cursor: pointer; font: inherit; color: var(--ink-2); }
.ad-order:hover { border-color: var(--brand); }
.ad-order-top, .ad-order-bottom { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 11.5px; }
.ad-order-bottom { margin-top: 4px; font-size: 11px; }
.ad-order-time { margin-left: auto; color: var(--muted-2); font-size: 10.5px; }
.ad-rule-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 12px; margin-bottom: 8px; }
.ad-rule-grid div { display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px; padding: 4px 0; border-bottom: 1px solid var(--line-soft); }
.ad-rule-grid span { color: var(--muted); }
.ad-rule-grid b { color: var(--ink-2); font-weight: 700; text-align: right; }
.ad-rule-text { margin: 6px 0 0; font-size: 12px; line-height: 1.7; color: var(--ink-2); }
.ad-rule-text b { color: var(--ink); }
.ad-bias { margin: 8px 0 0; background: #fffbeb; border: 1px solid #fde68a; color: #78350f; border-radius: 8px; padding: 7px 9px; font-size: 11px; line-height: 1.6; }
.ad-pref { border-top: 1px dashed var(--line); margin-top: 10px; padding-top: 9px; }
.ad-pref-row { display: flex; flex-direction: column; gap: 4px; margin-bottom: 7px; }
.ad-pref-row label { font-size: 11px; color: var(--muted); font-weight: 700; }
.ad-pref-row .tool-input { max-width: none; width: 100%; box-sizing: border-box; }
.ad-textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink); border-radius: 9px; padding: 7px 9px; font-size: 12px; font-family: inherit; resize: vertical; }
.ad-textarea:focus { border-color: var(--brand); outline: none; background: var(--surface); }
.ad-pref-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.flash-up { animation: ad-flash-up .9s ease-out; }
.flash-down { animation: ad-flash-down .9s ease-out; }
@keyframes ad-flash-up { 0% { background: var(--up-soft); } 100% { background: transparent; } }
@keyframes ad-flash-down { 0% { background: var(--down-soft); } 100% { background: transparent; } }
@media (max-width: 520px) {
  .ad-kpis { grid-template-columns: 1fr 1fr; }
  .ad-rule-grid { grid-template-columns: 1fr; }
}
</style>