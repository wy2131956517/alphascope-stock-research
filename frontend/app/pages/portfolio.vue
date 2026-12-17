<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>组合风险 · 分散与相对基准</h1>
      <p class="tool-lead">
        把自选池当成一个组合来看：分散得好不好，比单只股票选得准不准更能决定结果。权重只在起点计算一次，之后不再调整；这里衡量的是分散效果，不含择时。
        <span class="muted">{{ r?.start || '—' }} → {{ r?.end || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !payload" class="tool-empty">正在加载组合风险数据…</p>
    <div v-else-if="error && !payload" class="tool-error">
      组合风险数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refresh">重试</button>
    </div>
    <div v-else-if="!payload || !r?.ok" class="tool-error">
      组合统计暂不可用：{{ r?.reason || '暂无数据' }}
    </div>

    <template v-else>
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">纳入标的</div><div class="v num">{{ r.symbol_count }}</div><div class="n">有完整日线快照</div></div>
        <div class="tool-kpi"><div class="k">样本交易日</div><div class="v num">{{ r.days }}</div><div class="n">{{ r.start }} → {{ r.end }}</div></div>
        <div class="tool-kpi"><div class="k">等效板块数</div><div class="v num">{{ fmt(r.sector_concentration?.effective_sectors) }}</div><div class="n">板块集中度 HHI {{ fmt(r.sector_concentration?.hhi, 3) }}</div></div>
        <div class="tool-kpi"><div class="k">评分加权区间收益</div><div class="v num" :class="chgClass(scoreScheme?.total_return_pct)">{{ pct(scoreScheme?.total_return_pct) }}</div><div class="n">年化波动 {{ fmt(scoreScheme?.ann_vol_pct) }}% · 夏普 {{ fmt(scoreScheme?.sharpe, 2) }}</div></div>
      </div>

      <section class="tool-card">
        <h3>三种权重方案的净值 <span class="tool-sub">起点归一为 1.00</span></h3>
        <div class="pf-chart">
          <svg viewBox="0 0 640 220" preserveAspectRatio="none" role="img" aria-label="权重方案净值走势">
            <line v-for="y in gridYs" :key="y.v" :x1="44" :x2="628" :y1="y.y" :y2="y.y" stroke="var(--line-soft)" stroke-width="1" />
            <text v-for="y in gridYs" :key="`t${y.v}`" x="38" :y="y.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ y.v.toFixed(2) }}</text>
            <path v-for="s in navPaths" :key="s.scheme" :d="s.d" fill="none" :stroke="s.color" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" />
          </svg>
          <div class="pf-legend"><span v-for="s in navPaths" :key="s.scheme"><i :style="{ background: s.color }" />{{ s.label }}（{{ pct(s.last) }}）</span></div>
        </div>
        <div class="tool-scroll" style="margin-top:10px">
          <table class="tool-table">
            <thead><tr><th>权重方案</th><th class="r">区间收益</th><th class="r">年化收益</th><th class="r">年化波动</th><th class="r">夏普</th><th class="r">最大回撤</th><th class="r">卡玛</th><th class="r">日胜率</th></tr></thead>
            <tbody>
              <tr v-for="s in r.schemes || []" :key="s.scheme || s.label">
                <td><b>{{ s.label }}</b></td>
                <td class="r num" :class="chgClass(s.total_return_pct)">{{ pct(s.total_return_pct) }}</td>
                <td class="r num" :class="chgClass(s.ann_return_pct)">{{ pct(s.ann_return_pct) }}</td>
                <td class="r num">{{ fmt(s.ann_vol_pct) }}%</td>
                <td class="r num">{{ fmt(s.sharpe, 2) }}</td>
                <td class="r num down">{{ pct(s.max_drawdown_pct) }}</td>
                <td class="r num">{{ fmt(s.calmar, 2) }}</td>
                <td class="r num">{{ fmt(s.win_rate_pct) }}%</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div class="tool-grid2">
        <section class="tool-card">
          <h3>相对基准：等权组合 vs 指数</h3>
          <div class="tool-scroll" style="max-height:360px">
            <table class="tool-table">
              <thead><tr><th>指数</th><th>方案</th><th class="r">组合</th><th class="r">基准</th><th class="r">超额</th><th class="r">Beta</th><th class="r">年化 Alpha</th><th class="r">相关</th><th class="r">信息比率</th></tr></thead>
              <tbody>
                <tr v-for="b in r.benchmark_records || []" :key="b.code + (b.scheme || '')">
                  <td><b>{{ b.name }}</b><div class="tool-sub">{{ b.days }} 日</div></td>
                  <td class="tool-sub">{{ schemeLabel(b.scheme) }}</td>
                  <td class="r num" :class="chgClass(b.portfolio_total_pct)">{{ pct(b.portfolio_total_pct) }}</td>
                  <td class="r num" :class="chgClass(b.benchmark_total_pct)">{{ pct(b.benchmark_total_pct) }}</td>
                  <td class="r num" :class="chgClass(b.excess_total_pct)">{{ pct(b.excess_total_pct) }}</td>
                  <td class="r num">{{ fmt(b.beta, 2) }}</td>
                  <td class="r num" :class="chgClass(b.alpha_ann_pct)">{{ pct(b.alpha_ann_pct) }}</td>
                  <td class="r num">{{ fmt(b.corr, 2) }}</td>
                  <td class="r num">{{ fmt(b.information_ratio, 2) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="tool-sub" style="margin-top:8px">{{ r.benchmark_note }}</p>
        </section>

        <section class="tool-card">
          <h3>收益归因（相对基准）</h3>
          <div class="tool-scroll" style="max-height:360px">
            <table class="tool-table">
              <thead><tr><th>方案</th><th class="r">组合</th><th class="r">基准</th><th class="r">主动收益</th><th class="r">配置</th><th class="r">选股</th><th class="r">交互</th></tr></thead>
              <tbody>
                <tr v-for="a in r.attribution || []" :key="a.scheme || a.label">
                  <td><b>{{ a.label }}</b></td>
                  <td class="r num" :class="chgClass(a.portfolio_return_pct)">{{ pct(a.portfolio_return_pct) }}</td>
                  <td class="r num">{{ pct(a.benchmark_return_pct) }}</td>
                  <td class="r num" :class="chgClass(a.active_return_pct)">{{ pct(a.active_return_pct) }}</td>
                  <td class="r num" :class="chgClass(a.allocation_pct)">{{ pct(a.allocation_pct) }}</td>
                  <td class="r num" :class="chgClass(a.selection_pct)">{{ pct(a.selection_pct) }}</td>
                  <td class="r num">{{ pct(a.interaction_pct) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="tool-sub" style="margin-top:8px">归因展示配置 / 选股 / 交互三项分解；细分行业表见旧版说明口径。</p>
        </section>
      </div>

      <div class="tool-grid2">
        <section class="tool-card">
          <h3>板块权重分布 <span class="tool-sub">HHI {{ fmt(r.sector_concentration?.hhi, 3) }}</span></h3>
          <div class="pf-bars">
            <div v-for="it in (r.sector_concentration?.items || []).slice(0, 16)" :key="it.name" class="pf-bar-row">
              <span class="pf-bar-name">{{ it.name }}</span>
              <span class="tool-bar"><i :style="{ width: barWidth(it.weight_pct) }" /></span>
              <span class="num pf-bar-val">{{ fmt(it.weight_pct) }}%</span>
            </div>
          </div>
        </section>

        <section class="tool-card">
          <h3>评分加权前 20 大持仓</h3>
          <div class="tool-scroll" style="max-height:480px">
            <table class="tool-table">
              <thead><tr><th>标的</th><th>板块</th><th class="r">权重</th><th class="r">综合分</th><th class="r">区间收益</th><th class="r">年化波动</th><th class="r">股息%</th></tr></thead>
              <tbody>
                <tr v-for="h in r.holdings || []" :key="h.symbol">
                  <td><a class="tool-link" :href="href(h.report_href)">{{ h.name }}</a><div class="tool-sub num">{{ h.symbol }} · {{ h.rating }}</div></td>
                  <td class="tool-sub">{{ h.sector_name }}</td>
                  <td class="r num">{{ fmt(h.weight_pct, 2) }}%</td>
                  <td class="r num">{{ fmt(h.score) }}</td>
                  <td class="r num" :class="chgClass(h.period_return_pct)">{{ pct(h.period_return_pct) }}</td>
                  <td class="r num">{{ fmt(h.annual_vol_pct) }}%</td>
                  <td class="r num">{{ fmt(h.dividend_yield_pct) }}%</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section class="tool-card">
        <h3>高相关标的对 <span class="tool-sub">分散前先检查是否买成了同一只股票</span></h3>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead><tr><th>标的 A</th><th>标的 B</th><th class="r">相关系数</th></tr></thead>
            <tbody>
              <tr v-for="c in r.top_correlations || []" :key="c.a + c.b">
                <td><b>{{ nameOf(c.a) }}</b> <span class="tool-sub num">{{ c.a }}</span></td>
                <td><b>{{ nameOf(c.b) }}</b> <span class="tool-sub num">{{ c.b }}</span></td>
                <td class="r num">{{ fmt(c.corr, 2) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="tool-sub" style="margin-top:8px">{{ r.rebalance_note }}</p>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 数据按固定规则计算，不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'

useHead({ title: '组合风险 · AlphaScope' })

interface Scheme { scheme?: string; label: string; total_return_pct?: number; ann_return_pct?: number; ann_vol_pct?: number; sharpe?: number; max_drawdown_pct?: number; calmar?: number; win_rate_pct?: number; nav?: number[] }
interface Holding { symbol: string; name: string; sector_name?: string; weight_pct?: number; score?: number; rating?: string; period_return_pct?: number; annual_vol_pct?: number; dividend_yield_pct?: number; report_href?: string }
interface PortfolioReport {
  ok?: boolean; reason?: string; symbol_count?: number; days?: number; start?: string; end?: string
  schemes?: Scheme[]
  holdings?: Holding[]
  benchmark_records?: Array<Record<string, any>>
  attribution?: Array<Record<string, any>>
  sector_concentration?: { items?: Array<{ name: string; weight_pct: number }>; hhi?: number; effective_sectors?: number }
  top_correlations?: Array<{ a: string; b: string; corr: number }>
  benchmark_note?: string; rebalance_note?: string
}
interface Payload { updated_at?: string; report?: PortfolioReport }

const { data: payload, error, loading, refresh } = usePortalData<Payload>('portfolio')
const r = computed(() => payload.value?.report || null)
const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

const COLORS = ['#2563eb', '#dc2626', '#059669']
const scoreScheme = computed(() => (r.value?.schemes || []).find((s) => s.scheme === 'score') || (r.value?.schemes || [])[1] || null)

const navPaths = computed(() => {
  const schemes = r.value?.schemes || []
  const all = schemes.flatMap((s) => s.nav || [])
  if (!all.length) return []
  const min = Math.min(...all), max = Math.max(...all)
  const span = Math.max(0.01, max - min)
  const x0 = 44, x1 = 628, y0 = 16, y1 = 200
  return schemes.map((s, idx) => {
    const nav = s.nav || []
    const d = nav.map((v, i) => {
      const x = x0 + (nav.length <= 1 ? 0 : (i / (nav.length - 1)) * (x1 - x0))
      const y = y1 - ((v - min) / span) * (y1 - y0)
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
    }).join(' ')
    return { scheme: s.scheme || s.label, label: s.label, color: COLORS[idx % COLORS.length], d, last: (s.total_return_pct ?? ((nav[nav.length - 1] ?? 1) - 1) * 100) }
  })
})
const gridYs = computed(() => {
  const schemes = r.value?.schemes || []
  const all = schemes.flatMap((s) => s.nav || [])
  if (!all.length) return []
  const min = Math.min(...all), max = Math.max(...all)
  const span = Math.max(0.01, max - min)
  return [0, 0.5, 1].map((f) => {
    const v = min + span * f
    return { v, y: 200 - f * 184 }
  })
})

const nameMap = computed(() => {
  const m: Record<string, string> = {}
  for (const h of r.value?.holdings || []) m[h.symbol] = h.name
  return m
})
function nameOf(code: string) { return nameMap.value[code] || code }
function schemeLabel(s?: string) {
  if (s === 'score') return '评分加权'
  if (s === 'inverse_vol') return '逆波动加权'
  if (s === 'equal') return '等权'
  return s || '等权'
}
const maxWeight = computed(() => Math.max(1, ...(r.value?.sector_concentration?.items || []).map((i) => i.weight_pct || 0)))
function barWidth(w?: number) { return `${Math.min(100, ((w || 0) / maxWeight.value) * 100)}%` }
function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
</script>

<style scoped>
.pf-chart { border: 1px solid var(--line-soft); border-radius: 12px; background: var(--surface-2); padding: 8px 10px 6px; }
.pf-chart svg { display: block; width: 100%; height: 220px; }
.pf-legend { display: flex; flex-wrap: wrap; gap: 8px 14px; margin-top: 4px; font-size: 11.5px; color: var(--muted); }
.pf-legend span { display: inline-flex; align-items: center; gap: 5px; }
.pf-legend i { width: 10px; height: 3px; border-radius: 2px; display: inline-block; }
.pf-bars { display: flex; flex-direction: column; gap: 6px; }
.pf-bar-row { display: grid; grid-template-columns: 76px minmax(0, 1fr) 52px; gap: 8px; align-items: center; font-size: 12px; }
.pf-bar-name { color: var(--ink-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pf-bar-val { text-align: right; color: var(--muted); font-size: 11.5px; }
</style>