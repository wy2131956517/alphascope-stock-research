<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>龙虎榜跟单模拟</h1>
      <p class="tool-lead">
        把每日龙虎榜当作公开的「大额资金痕迹」来做 T+1 开盘跟单模拟：同一套规则分别跑「只跟 elite 席位」与「跟全部上榜信号」，看纪律和席位筛选是否真的能带来差别。
        <span class="muted">数据日 {{ payload?.latest_date || '—' }} · 生成于 {{ payload?.generated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !payload" class="tool-empty">正在加载龙虎榜数据…</p>
    <div v-else-if="error && !payload" class="tool-error">
      龙虎榜数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refresh">重试</button>
    </div>
    <div v-else-if="!payload || !payload.ok" class="tool-empty">暂无龙虎榜数据。</div>

    <template v-else>
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">Elite 席位组合</div><div class="v num" :class="chgClass(em.total_ret)">{{ pct(em.total_ret) }}</div><div class="n">年化 {{ pct(em.ann_ret) }} · 最大回撤 {{ pct(em.max_dd) }}</div></div>
        <div class="tool-kpi"><div class="k">全信号基准组合</div><div class="v num" :class="chgClass(bm.total_ret)">{{ pct(bm.total_ret) }}</div><div class="n">年化 {{ pct(bm.ann_ret) }} · 最大回撤 {{ pct(bm.max_dd) }}</div></div>
        <div class="tool-kpi"><div class="k">Elite 规则信号</div><div class="v num">{{ fmt(summary.elite_main?.n, 0) }}</div><div class="n">T+1 开盘均值 {{ fmt(summary.elite_main?.mean) }}% · 胜率 {{ fmt(summary.elite_main?.win) }}%</div></div>
        <div class="tool-kpi"><div class="k">今日 Elite 触发</div><div class="v num">{{ eliteSignals.length }}</div><div class="n">{{ today.rows?.length || 0 }} 条上榜 · 活跃席位 {{ today.active_seats?.length || 0 }}</div></div>
      </div>

      <section v-if="eliteSignals.length" class="tool-card">
        <h3>今日 Elite 信号 <span class="tool-tag brand">{{ today.date }}</span></h3>
        <div class="tool-grid3">
          <div v-for="sig in eliteSignals" :key="sig.code" class="lhb-sig">
            <div class="lhb-sig-head">
              <b>{{ sig.name }} <span class="tool-sub num">{{ sig.code }}</span></b>
              <span class="num" :class="chgClass(sig.chg)">{{ pct(sig.chg) }}</span>
            </div>
            <div class="tool-sub">方式：{{ sig.cat }} · 净买额 {{ fmt(sig.net_amount_yi, 2) }} 亿 · 上榜净占比 {{ fmt(sig.net_ratio, 1) }}%</div>
            <div class="tool-sub" style="margin-top:4px">席位：{{ (sig.seats || []).map((x: any) => x.short || x.seat).join('、') }}</div>
            <div class="tool-note" style="margin-top:6px;font-size:11.5px">{{ sig.action }}</div>
          </div>
        </div>
      </section>

      <section class="tool-card">
        <h3>跟单规则模拟对比 <span class="tool-sub">起始 100 万 · 2025-12 至 {{ payload.latest_date }}</span></h3>
        <div class="lhb-layout">
          <div class="lhb-chart">
            <svg viewBox="0 0 640 230" preserveAspectRatio="none" role="img" aria-label="组合净值对比">
              <line v-for="g in curveGrid" :key="g.v" x1="48" x2="628" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" />
              <text v-for="g in curveGrid" :key="`t${g.v}`" x="42" :y="g.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ g.v.toFixed(1) }}x</text>
              <path v-if="curvePaths[0]?.d" :d="curvePaths[0].d" fill="none" stroke="#dc2626" stroke-width="1.9" stroke-linejoin="round" />
              <path v-if="curvePaths[1]?.d" :d="curvePaths[1].d" fill="none" stroke="#64748b" stroke-width="1.6" stroke-dasharray="4 3" stroke-linejoin="round" />
            </svg>
            <div class="lhb-legend"><span><i style="background:#dc2626" />Elite 席位组合</span><span><i style="background:#64748b" />全信号基准组合</span></div>
          </div>
          <div class="tool-scroll">
            <table class="tool-table">
              <thead><tr><th>指标</th><th class="r">Elite</th><th class="r">全信号基准</th></tr></thead>
              <tbody>
                <tr v-for="row in compareRows" :key="row.k">
                  <td>{{ row.k }}</td>
                  <td class="r num" :class="row.chg ? chgClass(row.a) : ''">{{ row.fmtA }}</td>
                  <td class="r num" :class="row.chg ? chgClass(row.b) : ''">{{ row.fmtB }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        <p class="tool-sub" style="margin-top:8px">规则：T 日上榜 → T+1 若高开 0~5% 且未涨停则开盘买入 → T+2 收盘卖出；ST 股与一字板跳过。未计佣金、印花税与冲击成本，实盘结果会明显低于纸面。</p>
      </section>

      <section class="tool-card">
        <h3>今日龙虎榜明细 <span class="tool-sub">{{ today.date }} · {{ today.rows?.length || 0 }} 只</span></h3>
        <div class="tool-ctl">
          <input v-model="q" class="tool-input" type="search" placeholder="搜索代码 / 名称 / 上榜原因 / 席位" />
          <select v-model="filter" class="tool-select">
            <option value="">全部</option>
            <option value="elite">只看 Elite 席位</option>
            <option value="netbuy">净买入为正</option>
            <option value="st">ST 股</option>
          </select>
          <span class="tool-cnt">命中 <b>{{ filteredToday.length }}</b> / {{ today.rows?.length || 0 }}</span>
        </div>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead>
              <tr><th>标的</th><th>方式</th><th class="r">涨跌%</th><th class="r">净买额(亿)</th><th class="r">净占比%</th><th>标签</th><th>解读</th><th></th></tr>
            </thead>
            <tbody>
              <template v-for="r in filteredToday" :key="r.code">
                <tr>
                  <td><b>{{ r.name }}</b><div class="tool-sub num">{{ r.code }} · 收 {{ fmt(r.close, 2) }}</div></td>
                  <td class="tool-sub">{{ r.cat }}<div style="max-width:150px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" :title="r.reason">{{ r.reason }}</div></td>
                  <td class="r num" :class="chgClass(r.chg)">{{ pct(r.chg) }}</td>
                  <td class="r num" :class="chgClass(r.net_yi)">{{ fmt(r.net_yi, 2) }}</td>
                  <td class="r num">{{ fmt(r.net_ratio, 1) }}%</td>
                  <td><span v-for="t in r.tags || []" :key="t" class="tool-tag" style="margin:1px 3px 1px 0">{{ t }}</span><span v-if="r.is_elite" class="tool-tag brand">Elite</span></td>
                  <td class="tool-sub" style="max-width:210px">{{ r.read }}</td>
                  <td><button class="tool-btn sm" type="button" @click="expanded = expanded === r.code ? '' : r.code">{{ expanded === r.code ? '收起' : '买卖席位' }}</button></td>
                </tr>
                <tr v-if="expanded === r.code">
                  <td colspan="8" style="background:var(--surface-2)">
                    <div class="tool-grid2">
                      <div>
                        <h4>买入前五</h4>
                        <div v-for="(b, i) in r.buyers || []" :key="i" class="lhb-seat-line"><span>{{ b.name }} <span v-if="b.elite" class="tool-tag brand">Elite</span></span><b class="num">¥{{ fmt(b.amt, 2) }} 亿</b></div>
                        <div v-if="!(r.buyers || []).length" class="tool-sub">—</div>
                      </div>
                      <div>
                        <h4>卖出前五</h4>
                        <div v-for="(b, i) in r.sellers || []" :key="i" class="lhb-seat-line"><span>{{ b.name }} <span v-if="b.elite" class="tool-tag brand">Elite</span></span><b class="num">¥{{ fmt(b.amt, 2) }} 亿</b></div>
                        <div v-if="!(r.sellers || []).length" class="tool-sub">—</div>
                      </div>
                    </div>
                  </td>
                </tr>
              </template>
              <tr v-if="!filteredToday.length"><td colspan="8" class="tool-empty">没有匹配的榜单记录</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <div class="tool-grid2">
        <section class="tool-card">
          <h3>Elite / 顶级席位表现 <span class="tool-sub">近 5 日平均收益排序</span></h3>
          <div class="tool-scroll" style="max-height:460px">
            <table class="tool-table">
              <thead><tr><th>席位</th><th class="r">5 日均值</th><th class="r">5 日胜率</th><th class="r">样本</th><th class="r">1 日均值</th><th>趋势</th></tr></thead>
              <tbody>
                <tr v-for="s in payload.seat_rank || []" :key="s.seat_name || s.seat">
                  <td><b>{{ s.seat_name || s.seat }}</b><div class="tool-sub">{{ s.type }}<span v-if="s.is_elite"> · Elite</span></div></td>
                  <td class="r num" :class="chgClass(s.mean5)">{{ pct(s.mean5) }}</td>
                  <td class="r num">{{ fmt(s.win5) }}%</td>
                  <td class="r num">{{ s.n5 }}</td>
                  <td class="r num" :class="chgClass(s.mean1)">{{ pct(s.mean1) }}</td>
                  <td class="tool-sub">{{ s.trend }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <section class="tool-card">
          <h3>近期模拟成交</h3>
          <div class="tool-scroll" style="max-height:300px">
            <table class="tool-table">
              <thead><tr><th>信号日</th><th>标的</th><th class="r">买/卖</th><th class="r">高开%</th><th class="r">收益%</th><th class="r">盈亏</th></tr></thead>
              <tbody>
                <tr v-for="(t, i) in (payload.portfolio?.elite?.trades_recent || []).slice(0, 30)" :key="i">
                  <td class="tool-sub">{{ t.signal_date }}<div>{{ t.entry_date }} → {{ t.exit_date }}</div></td>
                  <td><b>{{ t.name }}</b><div class="tool-sub num">{{ t.code }}</div></td>
                  <td class="r num">{{ fmt(t.entry, 2) }} / {{ fmt(t.exit, 2) }}</td>
                  <td class="r num">{{ fmt(t.gap) }}%</td>
                  <td class="r num" :class="chgClass(t.ret_pct)">{{ pct(t.ret_pct) }}</td>
                  <td class="r num" :class="chgClass(t.pnl)">{{ fmt(t.pnl, 0) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <h4 style="margin:12px 0 6px">需要回避的席位</h4>
          <div class="tool-pill-row">
            <span v-for="s in (payload.avoid_seats || []).slice(0, 8)" :key="s.seat" class="tool-tag bad" :title="`5 日均值 ${s.mean5}% · 胜率 ${s.win5}%`">{{ s.seat_name || s.seat }}（{{ s.mean5 }}%）</span>
          </div>
        </section>
      </div>

      <section class="tool-card">
        <h3>活跃席位（今日）</h3>
        <div class="tool-scroll" style="max-height:300px">
          <table class="tool-table">
            <thead><tr><th>席位</th><th>类型</th><th class="r">买/卖次数</th><th class="r">净买额(亿)</th><th>涉及标的</th></tr></thead>
            <tbody>
              <tr v-for="s in today.active_seats || []" :key="s.seat_name">
                <td><b>{{ s.short || s.seat_name }}</b><div class="tool-sub">{{ s.seat_name }}</div></td>
                <td class="tool-sub">{{ s.type }} <span v-if="s.is_elite" class="tool-tag bad">Elite</span></td>
                <td class="r num">{{ s.buy_n }} / {{ s.sell_n }}</td>
                <td class="r num" :class="chgClass(s.net_yi)">{{ fmt(s.net_yi, 2) }}</td>
                <td class="tool-sub">{{ (s.stocks || []).join('、') }}<span v-if="s.stocks_more"> 等 +{{ s.stocks_more }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="tool-card">
        <h3>口径与局限</h3>
        <ul class="op-list">
          <li>本页为基于公开龙虎榜数据的规则化历史模拟，不是实盘跟单建议；T+1 开盘与 T+2 收盘的成交价格假设可能无法真实复现。</li>
          <li>席位分类（Elite / 顶级 / 回避）来自历史统计，存在样本内选择偏差；行业惯例中的「游资打法」会随市场风格变化。</li>
          <li v-for="(a, i) in payload.assumptions || []" :key="i">{{ a }}</li>
        </ul>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 数据来源：公开龙虎榜与行情快照 · 不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

useHead({ title: '龙虎榜 · AlphaScope' })

interface SeatRow { seat_name?: string; seat?: string; type?: string; is_elite?: boolean; mean1?: number; win1?: number; n1?: number; mean5?: number; win5?: number; n5?: number; trend?: string }
interface LhbRow { code: string; name: string; chg?: number; close?: number; reason?: string; cat?: string; net_yi?: number; net_ratio?: number; read?: string; tags?: string[]; buyers?: Array<{ name: string; amt?: number; elite?: boolean }>; sellers?: Array<{ name: string; amt?: number; elite?: boolean }>; is_elite?: boolean; is_st?: boolean }
interface LhbPayload {
  ok?: boolean; generated_at?: string; latest_date?: string
  summary?: Record<string, any>
  seat_summary?: Record<string, any>
  elite_seats?: string[]
  seat_rank?: SeatRow[]
  avoid_seats?: SeatRow[]
  today?: { date?: string; rows?: LhbRow[]; elite_signals?: any[]; active_seats?: any[] }
  portfolio?: Record<string, any>
  assumptions?: string[]
}

const { data: payload, error, loading, refresh } = usePortalData<LhbPayload>('lhb')
const summary = computed<Record<string, any>>(() => payload.value?.summary || {})
const today = computed(() => payload.value?.today || {})
const eliteSignals = computed<any[]>(() => today.value.elite_signals || [])
const em = computed<Record<string, any>>(() => payload.value?.portfolio?.elite?.metrics || summary.value.elite_portfolio || {})
const bm = computed<Record<string, any>>(() => payload.value?.portfolio?.baseline?.metrics || summary.value.baseline_portfolio || {})

const q = ref('')
const filter = ref('')
const expanded = ref('')
const filteredToday = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return (today.value.rows || []).filter((r) => {
    if (filter.value === 'elite' && !r.is_elite) return false
    if (filter.value === 'netbuy' && !((r.net_yi || 0) > 0)) return false
    if (filter.value === 'st' && !r.is_st) return false
    if (!kw) return true
    const hay = [r.code, r.name, r.reason, r.cat, r.read, ...(r.buyers || []).map((b) => b.name), ...(r.sellers || []).map((b) => b.name)].join(' ').toLowerCase()
    return hay.includes(kw)
  })
})

const compareRows = computed(() => [
  { k: '累计收益', a: em.value.total_ret, b: bm.value.total_ret, fmtA: pct(em.value.total_ret), fmtB: pct(bm.value.total_ret), chg: true },
  { k: '年化收益', a: em.value.ann_ret, b: bm.value.ann_ret, fmtA: pct(em.value.ann_ret), fmtB: pct(bm.value.ann_ret), chg: true },
  { k: '最大回撤', a: em.value.max_dd, b: bm.value.max_dd, fmtA: pct(em.value.max_dd), fmtB: pct(bm.value.max_dd), chg: true },
  { k: '成交笔数', a: em.value.trades, b: bm.value.trades, fmtA: fmt(em.value.trades, 0), fmtB: fmt(bm.value.trades, 0), chg: false },
  { k: '胜率', a: em.value.win_rate, b: bm.value.win_rate, fmtA: `${fmt(em.value.win_rate)}%`, fmtB: `${fmt(bm.value.win_rate)}%`, chg: false },
  { k: '单笔平均', a: em.value.avg_trade, b: bm.value.avg_trade, fmtA: pct(em.value.avg_trade), fmtB: pct(bm.value.avg_trade), chg: true },
  { k: '盈亏比', a: em.value.profit_factor, b: bm.value.profit_factor, fmtA: fmt(em.value.profit_factor, 2), fmtB: fmt(bm.value.profit_factor, 2), chg: false },
  { k: '期末权益（万）', a: em.value.final_equity, b: bm.value.final_equity, fmtA: fmt(em.value.final_equity ? em.value.final_equity / 10000 : null, 1), fmtB: fmt(bm.value.final_equity ? bm.value.final_equity / 10000 : null, 1), chg: false },
])

const curvePaths = computed(() => {
  const elite = payload.value?.portfolio?.elite?.curve || []
  const base = payload.value?.portfolio?.baseline?.curve || []
  const all = [...elite, ...base].map((x: any) => Number(x.equity || 0)).filter((x: number) => x > 0)
  if (!all.length) return []
  const max = Math.max(...all), min = Math.min(...all, 1000000) * 0.9
  const span = Math.max(1, max - min)
  const dates = elite.map((x: any) => x.date)
  const baseMap = new Map(base.map((x: any) => [x.date, Number(x.equity || 0)]))
  const x0 = 48, x1 = 628, y0 = 12, y1 = 206
  function path(rows: any[], pick: (d: any) => number) {
    return rows.map((r, i) => {
      const x = x0 + (rows.length <= 1 ? 0 : (i / (rows.length - 1)) * (x1 - x0))
      const y = y1 - ((pick(r) - min) / span) * (y1 - y0)
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
    }).join(' ')
  }
  const ePath = path(elite, (r) => Number(r.equity || 0))
  const bRows = dates.map((d: string) => ({ equity: baseMap.get(d) || 0 })).filter((r: any) => r.equity > 0)
  const bPath = path(bRows, (r) => Number(r.equity || 0))
  return [{ d: ePath }, { d: bPath }]
})
const curveGrid = computed(() => {
  const elite = payload.value?.portfolio?.elite?.curve || []
  const base = payload.value?.portfolio?.baseline?.curve || []
  const all = [...elite, ...base].map((x: any) => Number(x.equity || 0)).filter((x: number) => x > 0)
  if (!all.length) return []
  const max = Math.max(...all), min = Math.min(...all, 1000000) * 0.9
  const span = Math.max(1, max - min)
  return [0, 0.5, 1].map((f) => {
    const val = (min + span * f) / 1000000
    return { v: val, y: 206 - f * 194 }
  })
})

function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
</script>

<style scoped>
.lhb-sig { border: 1px solid var(--line); border-radius: 11px; padding: 11px 12px; background: var(--surface-2); }
.lhb-sig-head { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
.lhb-layout { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 14px; align-items: start; }
.lhb-chart { border: 1px solid var(--line-soft); border-radius: 11px; padding: 8px 8px 6px; background: var(--surface-2); }
.lhb-chart svg { display: block; width: 100%; height: 230px; }
.lhb-legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 11.5px; color: var(--muted); padding: 2px 4px 0; }
.lhb-legend span { display: inline-flex; align-items: center; gap: 5px; }
.lhb-legend i { width: 14px; height: 3px; border-radius: 2px; display: inline-block; }
.lhb-seat-line { display: flex; justify-content: space-between; gap: 10px; font-size: 12px; padding: 4px 0; border-bottom: 1px dashed var(--line-soft); }
.op-list { margin: 4px 0 0; padding-left: 18px; font-size: 12px; line-height: 1.7; color: var(--ink-2); }
.op-list li { margin-bottom: 4px; }
@media (max-width: 900px) { .lhb-layout { grid-template-columns: 1fr; } }
</style>