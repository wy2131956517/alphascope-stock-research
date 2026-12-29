<template>
  <main class="sc-wrap">
    <!-- 加载态 -->
    <p v-if="loading && !payload" class="sc-state">正在加载选股数据…</p>

    <!-- 错误态 -->
    <div v-else-if="error && !payload" class="sc-state sc-error">
      <p>选股数据暂时不可用，请稍后重试。</p>
      <button class="sc-btn" type="button" @click="refresh">重新加载</button>
    </div>

    <!-- 空态 -->
    <div v-else-if="!payload" class="sc-state">暂无数据</div>

    <template v-else>
      <header class="tool-hero">
        <h1>智能选股与今日买点</h1>
        <p class="sc-lead">
          打开即看 <b>🔥 今日最该买（5 重排雷 + 实时价点位 + 买入理由）</b>，也可切换 <b>核心选股 · 建仓点位 · 研报快查</b> 筛选全池 {{ stocks.length }} 只标的，勾选 A 股一键送入组合回测。
          <span class="muted">研报快照 {{ payload.data_asof || '—' }}</span>
        </p>
      </header>

      <!-- 顶部 KPI -->
      <div class="sc-kpis">
        <button type="button" class="sc-kpi sc-kpi-btn" :class="{ active: viewMode === 'buynow' }" @click="viewMode = 'buynow'">
          <div class="k">🔥 今日立即建仓精选</div>
          <div class="v num up">{{ buyNowData?.summary?.buy_now_count ?? kpis.nearBuyZone }}</div>
          <div class="n">
            <template v-if="buyNowData?.summary">
              过 5 重排雷 · 等回踩 {{ buyNowData.summary.limit_wait_count }} · 淘汰 {{ buyNowData.summary.rejected_count }}
            </template>
            <template v-else>现价 ≤ 买区上沿 +3% 且综合分 ≥ 60</template>
          </div>
        </button>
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
          <div class="k">多头 / 技术看多</div>
          <div class="v num">{{ kpis.longBias }} <span class="sc-kpi-sub">/ {{ kpis.bullish }}</span></div>
          <div class="n">中性 {{ kpis.neutral }} · 看空 {{ kpis.bearish }}</div>
        </div>
      </div>

      <!-- 主视图切换栏 + 组合回测篮子 -->
      <div class="sc-mode-bar">
        <div class="sc-tabs" role="tablist" aria-label="选股视图">
          <button type="button" class="sc-tab sc-tab-hot" :class="{ on: viewMode === 'buynow' }" @click="viewMode = 'buynow'">
            🔥 今日最该买
          </button>
          <button type="button" class="sc-tab" :class="{ on: viewMode === 'core' }" @click="viewMode = 'core'">核心选股</button>
          <button type="button" class="sc-tab" :class="{ on: viewMode === 'plan' }" @click="viewMode = 'plan'">建仓点位</button>
          <button type="button" class="sc-tab" :class="{ on: viewMode === 'report' }" @click="viewMode = 'report'">研报快查</button>
        </div>

        <div v-if="basket.length" class="sc-basket-bar">
          <span>已选组合 <b class="num">{{ basket.length }}/12</b></span>
          <NuxtLink class="tool-btn primary sm" :to="`/portfolio-lab?symbols=${encodeURIComponent(basket.join(','))}`">去组合回测 →</NuxtLink>
          <button type="button" class="tool-btn sm" @click="basket = []">清空</button>
        </div>
      </div>

      <!-- 视图 0：今日最该买（5 重排雷 + 逐股买入理由 + 实时盘口 + 首仓手数） -->
      <TodayBuyRadar
        v-if="viewMode === 'buynow'"
        :basket="basket"
        @toggle-basket="toggleBasket"
      />

      <section v-else class="sc-card">
        <!-- 常用快筛胶囊 -->
        <div class="sc-top-row">
          <div class="sc-presets">
            <button type="button" class="sc-chip" :class="{ on: activePreset === 'buyzone' }" @click="togglePreset('buyzone')">接近买区</button>
            <button type="button" class="sc-chip" :class="{ on: activePreset === 'value' }" @click="togglePreset('value')">低估高息 (PE≤15 &amp; 股息≥3%)</button>
            <button type="button" class="sc-chip" :class="{ on: activePreset === 'roe' }" @click="togglePreset('roe')">高ROE白马 (≥15%)</button>
            <button type="button" class="sc-chip" :class="{ on: activePreset === 'trend' }" @click="togglePreset('trend')">多头且高分 (≥65)</button>
          </div>
          <span class="sc-cnt">命中 <b class="num">{{ filtered.length }}</b> / {{ stocks.length }} 只</span>
        </div>

        <!-- 基础筛选行 -->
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
        </div>

        <!-- 数值条件筛选行 -->
        <div class="sc-num-ctl">
          <label class="sc-nf">综合分 ≥ <input v-model="minScore" type="number" step="1" placeholder="不限" /></label>
          <label class="sc-nf">PE ≤ <input v-model="maxPe" type="number" step="1" placeholder="不限" /></label>
          <label class="sc-nf">股息率 ≥ <input v-model="minDiv" type="number" step="0.5" placeholder="%" /></label>
          <label class="sc-nf">ROE ≥ <input v-model="minRoe" type="number" step="1" placeholder="%" /></label>
        </div>

        <!-- 数据表（3 种精简视图，1280px 完整显示不截断） -->
        <div class="sc-scroll">
          <!-- 视图 1：核心选股（8~10 列） -->
          <table v-if="viewMode === 'core'" class="sc-t">
            <thead>
              <tr>
                <th>标的</th>
                <th class="r sortable" @click="toggleSort('price')">现价 / 涨跌 <span class="arrow">{{ arrow('price') }}</span></th>
                <th class="r sortable" @click="toggleSort('overall_score')">综合分 / 评级 <span class="arrow">{{ arrow('overall_score') }}</span></th>
                <th class="r sortable" @click="toggleSort('h_long')">短 / 中 / 长 <span class="arrow">{{ arrow('h_long') }}</span></th>
                <th class="r sortable" @click="toggleSort('pe_ttm')">PE / PB <span class="arrow">{{ arrow('pe_ttm') }}</span></th>
                <th class="r sortable" @click="toggleSort('dividend_yield_pct')">股息 / ROE <span class="arrow">{{ arrow('dividend_yield_pct') }}</span></th>
                <th>趋势 / 操作建议</th>
                <th class="r">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in paged" :key="row.symbol">
                <td>
                  <a class="sc-nm" :href="reportHref(row.report_href)">{{ row.name || '—' }}</a>
                  <div class="sc-sub">{{ row.symbol || '—' }} · {{ row.sector_name || marketLabel(row.market) }}</div>
                </td>
                <td class="r num">
                  <div><b>{{ fmtNum(row.price, 2) }}</b></div>
                  <div class="sc-sub" :class="chgClass(row.change_pct)">{{ fmtPctSigned(row.change_pct) }}</div>
                </td>
                <td class="r num">
                  <div class="sc-score">{{ fmtNum(row.overall_score, 1) }}</div>
                  <div><span class="sc-tag">{{ row.rating || '—' }}</span></div>
                </td>
                <td class="r num">
                  <div>{{ hzNum(row.h_short) }} / {{ hzNum(row.h_mid) }} / {{ hzNum(row.h_long) }}</div>
                  <div class="sc-sub">{{ hzGrade(row.h_short) }} · {{ hzGrade(row.h_mid) }} · {{ hzGrade(row.h_long) }}</div>
                </td>
                <td class="r num">
                  <div>{{ fmtNum(row.pe_ttm, 1) }}</div>
                  <div class="sc-sub">PB {{ fmtNum(row.pb, 2) }}</div>
                </td>
                <td class="r num">
                  <div>{{ fmtPct(row.dividend_yield_pct) }}</div>
                  <div class="sc-sub">ROE {{ fmtPct(row.roe_pct) }}</div>
                </td>
                <td>
                  <div>{{ row.trend_status || '—' }} <span v-if="row.tech_signal" class="sc-sub">({{ row.tech_signal }})</span></div>
                  <div class="sc-sub">{{ row.action_label || '—' }}</div>
                </td>
                <td class="r sc-ops">
                  <button
                    v-if="row.market === 'A'"
                    type="button"
                    class="sc-op-link"
                    :class="{ primary: basket.includes(row.symbol) }"
                    @click="toggleBasket(row.symbol)"
                  >{{ basket.includes(row.symbol) ? '已选 ✓' : '+组合' }}</button>
                  <a class="sc-op-link" :href="reportHref(row.report_href)">研报</a>
                  <NuxtLink class="sc-op-link primary" :to="`/stock-calc?symbol=${encodeURIComponent(row.symbol)}`">算仓位</NuxtLink>
                </td>
              </tr>
              <tr v-if="!paged.length">
                <td colspan="8" class="sc-empty">暂无符合条件的标的，可尝试放宽数值筛选或点击「重置」。</td>
              </tr>
            </tbody>
          </table>

          <!-- 视图 2：建仓点位（吸收原 /ai-plan） -->
          <table v-else-if="viewMode === 'plan'" class="sc-t">
            <thead>
              <tr>
                <th>标的</th>
                <th class="r sortable" @click="toggleSort('price')">现价 / 涨跌 <span class="arrow">{{ arrow('price') }}</span></th>
                <th class="r sortable" @click="toggleSort('overall_score')">综合分 <span class="arrow">{{ arrow('overall_score') }}</span></th>
                <th class="r">理想买区</th>
                <th class="r sortable" @click="toggleSort('zone_gap')">距买区上沿 <span class="arrow">{{ arrow('zone_gap') }}</span></th>
                <th class="r">止损位</th>
                <th class="r sortable" @click="toggleSort('target_upside_pct')">目标空间 <span class="arrow">{{ arrow('target_upside_pct') }}</span></th>
                <th class="r sortable" @click="toggleSort('atr_pct')">ATR% <span class="arrow">{{ arrow('atr_pct') }}</span></th>
                <th class="r">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in paged" :key="row.symbol">
                <td>
                  <a class="sc-nm" :href="reportHref(row.report_href)">{{ row.name || '—' }}</a>
                  <div class="sc-sub">{{ row.symbol || '—' }} · {{ row.sector_name || marketLabel(row.market) }}</div>
                </td>
                <td class="r num">
                  <div><b>{{ fmtNum(row.price, row.calc?.price_nd || 2) }}</b></div>
                  <div class="sc-sub" :class="chgClass(row.change_pct)">{{ fmtPctSigned(row.change_pct) }}</div>
                </td>
                <td class="r num sc-score">{{ fmtNum(row.overall_score, 1) }}</td>
                <td class="r num">
                  <template v-if="row.calc?.zone_low != null && row.calc?.zone_high != null">
                    {{ fmtNum(row.calc.zone_low, row.calc.price_nd || 2) }} ~ {{ fmtNum(row.calc.zone_high, row.calc.price_nd || 2) }}
                  </template>
                  <template v-else>—</template>
                </td>
                <td class="r num">
                  <span v-if="row.zone_gap != null" :class="row.zone_gap <= 0 ? 'up' : row.zone_gap <= 3 ? '' : 'muted'">
                    {{ row.zone_gap <= 0 ? '买区内' : `+${row.zone_gap.toFixed(1)}%` }}
                  </span>
                  <span v-else>—</span>
                </td>
                <td class="r num down">{{ row.calc?.stop_loss != null ? fmtNum(row.calc.stop_loss, row.calc.price_nd || 2) : '—' }}</td>
                <td class="r num" :class="chgClass(row.calc?.target_upside_pct)">{{ fmtPctSigned(row.calc?.target_upside_pct) }}</td>
                <td class="r num">{{ fmtPct(row.calc?.atr_pct) }}</td>
                <td class="r sc-ops">
                  <NuxtLink class="sc-op-link primary" :to="`/stock-calc?symbol=${encodeURIComponent(row.symbol)}`">算仓位 →</NuxtLink>
                </td>
              </tr>
              <tr v-if="!paged.length">
                <td colspan="9" class="sc-empty">暂无符合条件的标的</td>
              </tr>
            </tbody>
          </table>

          <!-- 视图 3：研报快查（吸收原 /report-index） -->
          <table v-else class="sc-t">
            <thead>
              <tr>
                <th>标的</th>
                <th>板块 / 行业</th>
                <th class="r sortable" @click="toggleSort('price')">现价 / 涨跌 <span class="arrow">{{ arrow('price') }}</span></th>
                <th class="r sortable" @click="toggleSort('overall_score')">综合分 / 评级 <span class="arrow">{{ arrow('overall_score') }}</span></th>
                <th>趋势 / 风险</th>
                <th class="r">深度研报</th>
                <th class="r">操作</th>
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
                <td class="r num">
                  <div><b>{{ fmtNum(row.price, 2) }}</b></div>
                  <div class="sc-sub" :class="chgClass(row.change_pct)">{{ fmtPctSigned(row.change_pct) }}</div>
                </td>
                <td class="r num">
                  <span class="sc-score">{{ fmtNum(row.overall_score, 1) }}</span>
                  <span class="sc-tag" style="margin-left:6px">{{ row.rating || '—' }}</span>
                </td>
                <td>
                  <div>{{ row.trend_status || '—' }}</div>
                  <div class="sc-sub">{{ row.risk_level || '—' }}</div>
                </td>
                <td class="r"><a class="sc-op-link" :href="reportHref(row.report_href)">查看研报 →</a></td>
                <td class="r"><NuxtLink class="sc-op-link primary" :to="`/stock-calc?symbol=${encodeURIComponent(row.symbol)}`">算仓位</NuxtLink></td>
              </tr>
              <tr v-if="!paged.length">
                <td colspan="7" class="sc-empty">暂无符合条件的标的</td>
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

      <p v-if="viewMode !== 'buynow'" class="sc-foot">表内指标与理想买区均按规则化口径计算，仅供筛选与仓位测算参考，不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import type { ScreenerPayload, ScreenerStockItem, ScreenerHorizonView } from '~/types/screener'
import type { BuyNowPayload } from '~/types/buy-now'

useHead({ title: '智能选股与今日买点 · AlphaScope' })

const PAGE_SIZE = 50
const route = useRoute()

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const reportHref = (href?: string | null) => (href ? `${base}${String(href).replace(/^\/+/, '')}` : '#')

const { data: payload, error, loading, refresh } = usePortalData<ScreenerPayload>('screener')
const { data: calcData } = useClientJson<any>('stock-calc.json', { cache: true })
const { data: buyNowData } = useClientJson<BuyNowPayload>('buy-now.json', { cache: true })

const calcMap = computed(() => {
  const m = new Map<string, any>()
  for (const p of calcData.value?.plans || []) {
    if (p?.symbol) m.set(String(p.symbol), p)
  }
  return m
})

const rawStocks = computed<ScreenerStockItem[]>(() => payload.value?.stocks ?? [])
const stocks = computed(() =>
  rawStocks.value.map((r) => {
    const calc = calcMap.value.get(String(r.symbol)) || null
    const px = Number(r.price ?? 0)
    const zh = Number(calc?.zone_high ?? 0)
    const zone_gap = px > 0 && zh > 0 ? ((px / zh) - 1) * 100 : null
    return { ...r, calc, zone_gap }
  }),
)

// ---------------- 视图 & 筛选状态 ----------------
const viewMode = ref<'buynow' | 'core' | 'plan' | 'report'>('buynow')
const activePreset = ref('')
const q = ref('')
const market = ref('')
const rating = ref('')
const trend = ref('')
const sector = ref('')
const minScore = ref<string | number>('')
const maxPe = ref<string | number>('')
const minDiv = ref<string | number>('')
const minRoe = ref<string | number>('')
const sortKey = ref<string>('overall_score')
const sortDir = ref<-1 | 1>(-1)
const page = ref(1)
const basket = ref<string[]>([])

function toggleBasket(sym: string) {
  if (basket.value.includes(sym)) {
    basket.value = basket.value.filter((s) => s !== sym)
  } else if (basket.value.length < 12) {
    basket.value = [...basket.value, sym]
  }
}

function applyPreset(preset: string) {
  activePreset.value = preset
  minScore.value = ''
  maxPe.value = ''
  minDiv.value = ''
  minRoe.value = ''
  trend.value = ''
  if (preset === 'buyzone') {
    minScore.value = 60
    viewMode.value = 'plan'
    sortKey.value = 'zone_gap'
    sortDir.value = 1
  } else if (preset === 'value') {
    if (viewMode.value === 'buynow') viewMode.value = 'core'
    maxPe.value = 15
    minDiv.value = 3
    sortKey.value = 'dividend_yield_pct'
    sortDir.value = -1
  } else if (preset === 'roe') {
    if (viewMode.value === 'buynow') viewMode.value = 'core'
    minRoe.value = 15
    sortKey.value = 'roe_pct'
    sortDir.value = -1
  } else if (preset === 'trend') {
    if (viewMode.value === 'buynow') viewMode.value = 'core'
    minScore.value = 65
    trend.value = '多头排列'
    sortKey.value = 'overall_score'
    sortDir.value = -1
  }
  page.value = 1
}

function togglePreset(preset: string) {
  if (activePreset.value === preset) {
    resetFilters()
  } else {
    applyPreset(preset)
  }
}

onMounted(() => {
  const v = String(route.query.view || '').trim()
  if (v === 'buynow' || v === 'core' || v === 'plan' || v === 'report') {
    viewMode.value = v
  }
  const p = String(route.query.preset || '').trim()
  if (['buyzone', 'value', 'roe', 'trend'].includes(p)) {
    applyPreset(p)
  }
})

watch([q, market, rating, trend, sector, minScore, maxPe, minDiv, minRoe, viewMode], () => {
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
  let nearBuyZone = 0
  for (const r of all) {
    markets[r.market || ''] = (markets[r.market || ''] || 0) + 1
    if (typeof r.overall_score === 'number') scores.push(r.overall_score)
    if (r.tech_signal === '看多') bullish += 1
    else if (r.tech_signal === '看空') bearish += 1
    else neutral += 1
    if (r.trend_status === '多头排列') longBias += 1
    if (r.zone_gap != null && r.zone_gap <= 3 && Number(r.overall_score ?? 0) >= 60) nearBuyZone += 1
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
    nearBuyZone,
  }
})

// ---------------- 下拉选项 ----------------
function countBy(access: (r: any) => string | null | undefined) {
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
function numOrNull(v: string | number): number | null {
  if (v === '' || v == null) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const ms = numOrNull(minScore.value)
  const mp = numOrNull(maxPe.value)
  const md = numOrNull(minDiv.value)
  const mr = numOrNull(minRoe.value)

  const out = stocks.value.filter((r) => {
    if (kw && !`${r.symbol || ''} ${r.name || ''} ${r.industry || ''} ${r.sector_name || ''}`.toLowerCase().includes(kw)) return false
    if (market.value && r.market !== market.value) return false
    if (rating.value && r.rating !== rating.value) return false
    if (trend.value && r.trend_status !== trend.value) return false
    if (sector.value && r.sector_name !== sector.value) return false
    if (ms != null && (r.overall_score == null || Number(r.overall_score) < ms)) return false
    if (mp != null) {
      const pe = r.pe_ttm == null ? null : Number(r.pe_ttm)
      if (pe == null || pe <= 0 || pe > mp) return false
    }
    if (md != null && (r.dividend_yield_pct == null || Number(r.dividend_yield_pct) < md)) return false
    if (mr != null && (r.roe_pct == null || Number(r.roe_pct) < mr)) return false
    if (activePreset.value === 'buyzone' && (r.zone_gap == null || r.zone_gap > 3)) return false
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

function sortValue(r: any, key: string): number | string | null {
  if (key.startsWith('h_')) {
    const block = r[key] as ScreenerHorizonView | null | undefined
    return block?.score ?? null
  }
  if (key === 'target_upside_pct' || key === 'atr_pct') {
    const v = r.calc?.[key]
    return v == null ? null : Number(v)
  }
  const v = r[key]
  if (v == null || v === '') return null
  if (typeof v === 'number') return v
  return String(v)
}

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
watch(totalPages, (tp) => { if (page.value > tp) page.value = tp })
const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

function toggleSort(key: string) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === -1 ? 1 : -1
  } else {
    sortKey.value = key
    sortDir.value = key === 'zone_gap' || key === 'pe_ttm' ? 1 : -1
  }
}

function arrow(key: string) {
  if (sortKey.value !== key) return ''
  return sortDir.value === -1 ? '▼' : '▲'
}

function resetFilters() {
  activePreset.value = ''
  q.value = ''
  market.value = ''
  rating.value = ''
  trend.value = ''
  sector.value = ''
  minScore.value = ''
  maxPe.value = ''
  minDiv.value = ''
  minRoe.value = ''
  sortKey.value = 'overall_score'
  sortDir.value = -1
  page.value = 1
}

// ---------------- 展示格式化 ----------------
function fmtNum(v: number | null | undefined, digits = 2): string {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(digits)
}
function fmtPct(v: number | null | undefined): string {
  return v == null || Number.isNaN(Number(v)) ? '—' : `${Number(v).toFixed(2)}%`
}
function fmtPctSigned(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`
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
function hzNum(block: ScreenerHorizonView | null | undefined): string {
  return block?.score == null ? '—' : String(Math.round(Number(block.score)))
}
function hzGrade(block: ScreenerHorizonView | null | undefined): string {
  return block?.grade || '—'
}
</script>

<style scoped>
.sc-wrap { max-width: 1280px; margin: 0 auto; padding: 22px 20px 60px; }
.sc-lead { font-size: 13.5px; line-height: 1.7; color: var(--muted); max-width: 1000px; }
.sc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin: 16px 0 12px; }
.sc-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 13px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); text-align: left; font-family: inherit; }
.sc-kpi-btn { cursor: pointer; transition: border-color .15s, transform .15s; border-top-color: var(--up); }
.sc-kpi-btn:hover { border-color: var(--up); transform: translateY(-1px); }
.sc-kpi-btn.active { box-shadow: 0 0 0 2px color-mix(in srgb, var(--up) 22%, transparent), var(--shadow); }
.sc-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.sc-kpi .v { font-size: 20px; font-weight: 800; margin-top: 5px; color: var(--ink); }
.sc-kpi-sub { font-size: 14px; font-weight: 600; color: var(--muted); }
.sc-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.45; }
.sc-mode-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin: 4px 0 12px; }
.sc-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); }

.sc-top-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid var(--line-soft); }
.sc-tabs { display: inline-flex; flex-wrap: wrap; background: var(--surface-2); border: 1px solid var(--line); border-radius: 11px; padding: 3px; gap: 3px; }
.sc-tab { border: 0; background: transparent; color: var(--muted); font-size: 12.5px; font-weight: 700; padding: 7px 13px; border-radius: 8px; cursor: pointer; font-family: inherit; transition: .12s; }
.sc-tab:hover { color: var(--ink); }
.sc-tab.on { background: var(--surface); color: var(--brand); box-shadow: 0 1px 3px rgba(0,0,0,.08); }
.sc-tab-hot.on { color: var(--up); }
.sc-presets { display: flex; flex-wrap: wrap; gap: 6px; }
.sc-chip { border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2); font-size: 12px; font-weight: 700; padding: 5px 10px; border-radius: 999px; cursor: pointer; font-family: inherit; transition: .12s; }
.sc-chip:hover { border-color: var(--brand); color: var(--brand); }
.sc-chip.on { background: var(--brand-soft); border-color: var(--brand); color: var(--brand); }

.sc-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
.sc-num-ctl { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 12px; }
.sc-nf { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); font-weight: 700; }
.sc-nf input { width: 74px; border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 8px; padding: 5px 8px; font-size: 12px; font-family: inherit; }
.sc-basket-bar {
  margin-left: auto; display: inline-flex; align-items: center; gap: 7px;
  padding: 4px 10px; border-radius: 999px;
  background: var(--brand-soft); border: 1px solid color-mix(in srgb, var(--brand) 30%, transparent);
  font-size: 12px; color: var(--brand); font-weight: 700;
}
.sc-basket-bar a { text-decoration: none; display: inline-flex; align-items: center; }
.sc-input, .sc-select { border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 9px; padding: 7px 10px; font-size: 12.5px; font-family: inherit; }
.sc-input { min-width: 190px; }
.sc-btn { border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); border-radius: 9px; padding: 7px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer; transition: .15s; }
.sc-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.sc-btn:disabled { opacity: .45; cursor: not-allowed; }
.sc-cnt { font-size: 12px; color: var(--muted); margin-left: auto; }

.sc-scroll { overflow-x: auto; }
.sc-t { border-collapse: collapse; width: 100%; font-size: 12.5px; }
.sc-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 9px 10px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.sc-t th.r { text-align: right; }
.sc-t th.sortable { cursor: pointer; user-select: none; }
.sc-t th.sortable:hover { color: var(--brand); }
.sc-t td { padding: 9px 10px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.sc-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.sc-t tr:last-child td { border-bottom: none; }
.sc-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.sc-nm:hover { text-decoration: underline; }
.sc-sub { font-size: 11px; color: var(--muted-2); margin-top: 2px; white-space: nowrap; }
.sc-score { font-weight: 800; }
.sc-tag { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); white-space: nowrap; }
.sc-ops { white-space: nowrap; }
.sc-op-link { display: inline-block; font-size: 12px; font-weight: 700; color: var(--ink-2); margin-left: 8px; background: transparent; border: 0; padding: 0; cursor: pointer; font-family: inherit; }
.sc-op-link:hover { text-decoration: underline; }
.sc-op-link.primary { color: var(--brand); }
.up { color: var(--up); }
.down { color: var(--down); }
.arrow { font-size: 10px; color: var(--brand); }
.sc-empty { color: var(--muted-2); text-align: center; padding: 26px 0; }
.sc-pager { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; font-size: 12.5px; color: var(--ink-2); }
.sc-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 18px; }
.sc-state { color: var(--muted); padding: 30px 0; font-size: 13px; }
.sc-error { display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
@media (max-width: 720px) {
  .sc-kpi .v { font-size: 17px; }
  .sc-input { min-width: 140px; }
}
</style>
