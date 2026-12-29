<template>
  <main class="sc-wrap">
    <!-- 加载态 -->
    <p v-if="loading && !payload" class="sc-state">正在加载选股数据…</p>

    <!-- 错误态：不写硬报错文案，提供重试 -->
    <div v-else-if="error && !payload" class="sc-state sc-error">
      <p>选股数据暂时不可用，请稍后重试。</p>
      <button class="sc-btn" type="button" @click="refresh">重新加载</button>
    </div>

    <!-- 空态：接口与静态 JSON 均无数据 -->
    <div v-else-if="!payload" class="sc-state">暂无数据</div>

    <template v-else>
      <p class="sc-lead">
        条件选股把 {{ stocks.length }} 只标的的行情、评分、估值、风险与三视角信号放在一张表里；所有指标由研报快照按固定规则计算，属于规则化刻度，不是买入建议。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <!-- 顶部 KPI -->
      <div class="sc-kpis">
        <div class="sc-kpi">
          <div class="k">池内总数</div>
          <div class="v num">{{ kpis.total }}</div>
          <div class="n">A股 {{ kpis.markets.A }} · 港股 {{ kpis.markets.HK }} · 美股 {{ kpis.markets.US }}</div>
        </div>
        <div class="sc-kpi">
          <div class="k">平均综合评分</div>
          <div class="v num">{{ kpis.avgScore != null ? kpis.avgScore.toFixed(1) : '—' }}</div>
          <div class="n">可评分 {{ kpis.scoredCount }}/{{ kpis.total }} 只</div>
        </div>
        <div class="sc-kpi">
          <div class="k">技术面看多</div>
          <div class="v num">{{ kpis.bullish }}</div>
          <div class="n">中性 {{ kpis.neutral }} · 看空 {{ kpis.bearish }}</div>
        </div>
        <div class="sc-kpi">
          <div class="k">多头排列</div>
          <div class="v num">{{ kpis.longBias }}</div>
          <div class="n">震荡偏强 {{ kpis.strongSide }} · 震荡偏弱 {{ kpis.weakSide }} · 空头排列 {{ kpis.shortBias }}</div>
        </div>
      </div>

      <section class="sc-card">
        <!-- 筛选行 -->
        <div class="sc-ctl">
          <input v-model="q" class="sc-input" type="text" placeholder="按代码 / 名称 / 行业搜索" />
          <select v-model="market" class="sc-select">
            <option value="">全部市场</option>
            <option value="A">A股</option>
            <option value="HK">港股</option>
            <option value="US">美股</option>
          </select>
          <select v-model="rating" class="sc-select">
            <option value="">全部评级</option>
            <option v-for="opt in ratingOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select v-model="trend" class="sc-select">
            <option value="">全部趋势</option>
            <option v-for="opt in trendOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select v-model="sector" class="sc-select">
            <option value="">全部板块</option>
            <option v-for="opt in sectorOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <button type="button" class="sc-btn" @click="resetFilters">重置</button>
          <span class="sc-cnt">命中 <b class="num">{{ filtered.length }}</b> / {{ stocks.length }} 只</span>
        </div>

        <!-- 数据表 -->
        <div class="sc-scroll">
          <table class="sc-t">
            <thead>
              <tr>
                <th>标的</th>
                <th>板块</th>
                <th class="r" @click="toggleSort('price')">现价 <span class="arrow">{{ arrow('price') }}</span></th>
                <th class="r" @click="toggleSort('change_pct')">涨跌幅 <span class="arrow">{{ arrow('change_pct') }}</span></th>
                <th class="r" @click="toggleSort('overall_score')">综合评分 <span class="arrow">{{ arrow('overall_score') }}</span></th>
                <th>评级</th>
                <th>趋势</th>
                <th>技术信号</th>
                <th>操作建议</th>
                <th>风险等级</th>
                <th class="r" @click="toggleSort('pe_ttm')">PE <span class="arrow">{{ arrow('pe_ttm') }}</span></th>
                <th class="r" @click="toggleSort('pb')">PB <span class="arrow">{{ arrow('pb') }}</span></th>
                <th class="r" @click="toggleSort('dividend_yield_pct')">股息率 <span class="arrow">{{ arrow('dividend_yield_pct') }}</span></th>
                <th class="r" @click="toggleSort('roe_pct')">ROE <span class="arrow">{{ arrow('roe_pct') }}</span></th>
                <th class="r" @click="toggleSort('h_short')">短线 <span class="arrow">{{ arrow('h_short') }}</span></th>
                <th class="r" @click="toggleSort('h_mid')">中线 <span class="arrow">{{ arrow('h_mid') }}</span></th>
                <th class="r" @click="toggleSort('h_long')">长线 <span class="arrow">{{ arrow('h_long') }}</span></th>
                <th>龙虎榜15日</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in paged" :key="row.symbol">
                <td>
                  <a class="sc-nm" :href="reportHref(row.report_href)">{{ row.name || '—' }}</a>
                  <div class="sc-sub">{{ row.symbol || '—' }} · {{ marketLabel(row.market) }}</div>
                </td>
                <td>
                  <div>{{ row.sector_name || '—' }}</div>
                  <div v-if="row.industry" class="sc-sub">{{ row.industry }}</div>
                </td>
                <td class="r num">{{ fmtNum(row.price, 2) }}</td>
                <td class="r num" :class="chgClass(row.change_pct)">{{ fmtPct(row.change_pct) }}</td>
                <td class="r num sc-score">{{ fmtNum(row.overall_score, 1) }}</td>
                <td><span class="sc-tag">{{ row.rating || '—' }}</span></td>
                <td>{{ row.trend_status || '—' }}</td>
                <td>{{ row.tech_signal || '—' }}</td>
                <td class="sc-action">{{ row.action_label || '—' }}</td>
                <td>{{ row.risk_level || '—' }}</td>
                <td class="r num">{{ fmtNum(row.pe_ttm, 1) }}</td>
                <td class="r num">{{ fmtNum(row.pb, 2) }}</td>
                <td class="r num">{{ fmtPct(row.dividend_yield_pct) }}</td>
                <td class="r num">{{ fmtPct(row.roe_pct) }}</td>
                <td class="r num">{{ horizonCell(row.h_short) }}</td>
                <td class="r num">{{ horizonCell(row.h_mid) }}</td>
                <td class="r num">{{ horizonCell(row.h_long) }}</td>
                <td class="sc-sub">{{ lhbText(row) }}</td>
              </tr>
              <tr v-if="!paged.length">
                <td colspan="18" class="sc-empty">暂无符合条件的标的</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- 分页 -->
        <div class="sc-pager">
          <button type="button" class="sc-btn" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button type="button" class="sc-btn" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span class="muted">每页 {{ PAGE_SIZE }} 条</span>
        </div>
      </section>

      <p class="sc-foot">页面由 Nuxt 静态生成 · 数据契约与后端 /api/v1/screener 同源，静态产物回退 public/data/screener.json；表内指标为规则化刻度，不构成收益预测。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ScreenerPayload, ScreenerStockItem, ScreenerHorizonView } from '~/types/screener'

useHead({ title: '条件选股 · AlphaScope' })

const PAGE_SIZE = 50

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const reportHref = (href?: string | null) => (href ? `${base}${String(href).replace(/^\/+/, '')}` : '#')

const { data: payload, error, loading, refresh } = usePortalData<ScreenerPayload>('screener')

const stocks = computed<ScreenerStockItem[]>(() => payload.value?.stocks ?? [])

// ---------------- 筛选状态 ----------------
const q = ref('')
const market = ref('')
const rating = ref('')
const trend = ref('')
const sector = ref('')
const sortKey = ref<string>('overall_score')
const sortDir = ref<-1 | 1>(-1)
const page = ref(1)

watch([q, market, rating, trend, sector], () => {
  page.value = 1
})

// ---------------- KPI ----------------
const kpis = computed(() => {
  const all = stocks.value
  const markets: Record<string, number> = { A: 0, HK: 0, US: 0 }
  const scores: number[] = []
  let bullish = 0
  let neutral = 0
  let bearish = 0
  let longBias = 0
  let strongSide = 0
  let weakSide = 0
  let shortBias = 0
  for (const r of all) {
    markets[r.market || ''] = (markets[r.market || ''] || 0) + 1
    if (typeof r.overall_score === 'number') scores.push(r.overall_score)
    if (r.tech_signal === '看多') bullish += 1
    else if (r.tech_signal === '看空') bearish += 1
    else neutral += 1
    if (r.trend_status === '多头排列') longBias += 1
    else if (r.trend_status === '震荡偏强') strongSide += 1
    else if (r.trend_status === '震荡偏弱') weakSide += 1
    else if (r.trend_status === '空头排列') shortBias += 1
  }
  return {
    total: all.length,
    markets,
    scoredCount: scores.length,
    avgScore: scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null,
    bullish,
    neutral,
    bearish,
    longBias,
    strongSide,
    weakSide,
    shortBias,
  }
})

// ---------------- 下拉选项 ----------------
function countBy(access: (r: ScreenerStockItem) => string | null | undefined) {
  const counter: Record<string, number> = {}
  for (const r of stocks.value) {
    const v = access(r) || ''
    if (!v) continue
    counter[v] = (counter[v] || 0) + 1
  }
  return Object.entries(counter)
    .sort((a, b) => b[1] - a[1])
    .map(([value, n]) => ({ value, label: `${value} (${n})` }))
}
const ratingOptions = computed(() => countBy((r) => r.rating))
const trendOptions = computed(() => countBy((r) => r.trend_status))
const sectorOptions = computed(() => countBy((r) => r.sector_name))

// ---------------- 过滤 + 排序 ----------------
function matchText(r: ScreenerStockItem, kw: string) {
  const hay = `${r.symbol || ''} ${r.name || ''} ${r.industry || ''}`.toLowerCase()
  return hay.includes(kw)
}

const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const out = stocks.value.filter((r) => {
    if (kw && !matchText(r, kw)) return false
    if (market.value && r.market !== market.value) return false
    if (rating.value && r.rating !== rating.value) return false
    if (trend.value && r.trend_status !== trend.value) return false
    if (sector.value && r.sector_name !== sector.value) return false
    return true
  })

  const key = sortKey.value
  const dir = sortDir.value
  out.sort((a, b) => {
    const av = sortValue(a, key)
    const bv = sortValue(b, key)
    if (av == null && bv == null) return 0
    if (av == null) return 1
    if (bv == null) return -1
    if (typeof av === 'number' && typeof bv === 'number') return (av - bv) * dir
    return String(av).localeCompare(String(bv)) * dir
  })
  return out
})

function sortValue(r: ScreenerStockItem, key: string): number | string | null {
  if (key.startsWith('h_')) {
    const block = r[key as 'h_short' | 'h_mid' | 'h_long'] as ScreenerHorizonView | null | undefined
    return block?.score ?? null
  }
  const v = r[key]
  if (v == null || v === '') return null
  if (typeof v === 'number') return v
  return String(v)
}

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))

watch(totalPages, (tp) => {
  if (page.value > tp) page.value = tp
})

const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

function toggleSort(key: string) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === -1 ? 1 : -1
  } else {
    sortKey.value = key
    sortDir.value = -1
  }
}

function arrow(key: string) {
  if (sortKey.value !== key) return ''
  return sortDir.value === -1 ? '▼' : '▲'
}

function resetFilters() {
  q.value = ''
  market.value = ''
  rating.value = ''
  trend.value = ''
  sector.value = ''
  page.value = 1
}

// ---------------- 展示格式化 ----------------
function fmtNum(v: number | null | undefined, digits = 2): string {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(digits)
}
function fmtPct(v: number | null | undefined): string {
  return v == null || Number.isNaN(Number(v)) ? '—' : `${Number(v).toFixed(2)}%`
}
function chgClass(v: number | null | undefined) {
  if (typeof v !== 'number') return 'muted'
  return v > 0 ? 'up' : v < 0 ? 'down' : 'muted'
}
function marketLabel(m?: string | null) {
  if (m === 'A') return 'A股'
  if (m === 'HK') return '港股'
  if (m === 'US') return '美股'
  return m || '—'
}
function horizonCell(block: ScreenerHorizonView | null | undefined): string {
  if (!block || block.score == null) return '—'
  const grade = block.grade ? ` · ${block.grade}` : ''
  return `${Number(block.score).toFixed(1)}${grade}`
}
function lhbText(r: ScreenerStockItem): string {
  const times = r.lhb_times_15d
  if (!times || times <= 0) return '—'
  const net = r.lhb_net_buy_yi
  const netLabel = net == null ? '' : Number(net) > 0 ? '净买' : '净卖'
  return netLabel ? `${times}次·${netLabel}` : `${times}次`
}
</script>

<style scoped>
.sc-wrap { max-width: 1280px; margin: 0 auto; padding: 26px 22px 60px; }
.sc-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.sc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.sc-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.sc-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.sc-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.sc-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.sc-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.sc-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.sc-input, .sc-select { border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 9px; padding: 7px 10px; font-size: 12.5px; font-family: inherit; }
.sc-input { min-width: 200px; }
.sc-btn { border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); border-radius: 9px; padding: 7px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer; transition: .15s; }
.sc-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.sc-btn:disabled { opacity: .45; cursor: not-allowed; }
.sc-cnt { font-size: 12px; color: var(--muted); margin-left: auto; }
.sc-scroll { overflow-x: auto; }
.sc-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 1180px; }
.sc-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.sc-t th.r { text-align: right; }
.sc-t th[class*='r'] { cursor: pointer; user-select: none; }
.sc-t th:hover { color: var(--brand); }
.sc-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.sc-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.sc-t tr:last-child td { border-bottom: none; }
.sc-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.sc-nm:hover { text-decoration: underline; }
.sc-sub { font-size: 11px; color: var(--muted-2); margin-top: 3px; white-space: nowrap; }
.sc-score { font-weight: 800; }
.sc-tag { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); white-space: nowrap; }
.sc-action { max-width: 190px; white-space: normal; line-height: 1.55; }
.up { color: var(--up); }
.down { color: var(--down); }
.arrow { font-size: 10px; color: var(--brand); }
.sc-empty { color: var(--muted-2); text-align: center; padding: 26px 0; }
.sc-pager { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; font-size: 12.5px; color: var(--ink-2); }
.sc-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.sc-state { color: var(--muted); padding: 30px 0; font-size: 13px; }
.sc-error { display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
@media (max-width: 720px) {
  .sc-kpi .v { font-size: 17px; }
  .sc-input { min-width: 140px; }
}
</style>
