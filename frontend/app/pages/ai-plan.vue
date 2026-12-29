<template>
  <main class="ap-wrap">
    <!-- 加载态 -->
    <p v-if="loading && !payload" class="ap-state">正在加载建仓测算数据…</p>

    <!-- 中性错误态：不写硬报错文案，提供重试 -->
    <div v-else-if="error && !payload" class="ap-state ap-error">
      <p>建仓测算数据暂时不可用，请稍后重试。</p>
      <button class="ap-btn" type="button" @click="refresh">重新加载</button>
    </div>

    <!-- 中性空态 -->
    <div v-else-if="!payload" class="ap-state">暂无数据</div>

    <template v-else>
      <p class="ap-lead">
        AI 建仓测算把 {{ plans.length }} 只 A 股标的的研报快照、估值、分红与长历史统计汇总成一张表；买入区、止损与目标价均由规则化刻度计算，不构成买入建议。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <!-- 顶部 KPI -->
      <div class="ap-kpis">
        <div class="ap-kpi">
          <div class="k">计划标的数</div>
          <div class="v num">{{ kpis.total }}</div>
          <div class="n">纳入测算的 A 股标的</div>
        </div>
        <div class="ap-kpi">
          <div class="k">平均综合评分</div>
          <div class="v num">{{ kpis.avgScore != null ? kpis.avgScore.toFixed(1) : '—' }}</div>
          <div class="n">可评分 {{ kpis.scoredCount }}/{{ kpis.total }} 只</div>
        </div>
        <div class="ap-kpi">
          <div class="k">平均股息率</div>
          <div class="v num">{{ kpis.avgDy != null ? `${kpis.avgDy.toFixed(2)}%` : '—' }}</div>
          <div class="n">按最近一期分红口径</div>
        </div>
        <div class="ap-kpi">
          <div class="k">红利五星达标</div>
          <div class="v num">{{ kpis.div5Count }}</div>
          <div class="n">近五年分红率连续达标</div>
        </div>
        <div class="ap-kpi">
          <div class="k">平均目标空间</div>
          <div class="v num">{{ kpis.avgUpside != null ? `${kpis.avgUpside.toFixed(2)}%` : '—' }}</div>
          <div class="n">(目标价 − 现价) / 现价</div>
        </div>
      </div>

      <section class="ap-card">
        <!-- 筛选行 -->
        <div class="ap-ctl">
          <input v-model="q" class="ap-input" type="text" placeholder="按代码 / 名称 / 行业 / 板块搜索" />
          <select v-model="rating" class="ap-select">
            <option value="">全部评级</option>
            <option v-for="opt in ratingOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select v-model="sortKey" class="ap-select">
            <option value="score">按综合评分排序</option>
            <option value="dy">按股息率排序</option>
            <option value="upside">按目标空间排序</option>
          </select>
          <button type="button" class="ap-btn" @click="resetFilters">重置</button>
          <span class="ap-cnt">命中 <b class="num">{{ filtered.length }}</b> / {{ plans.length }} 只</span>
        </div>

        <!-- 数据表 -->
        <div class="ap-scroll">
          <table class="ap-t">
            <thead>
              <tr>
                <th>代码</th>
                <th>名称</th>
                <th>行业</th>
                <th class="r">现价</th>
                <th class="r">涨跌%</th>
                <th class="r" @click="toggleSort('dy')">股息率% <span class="arrow">{{ arrow('dy') }}</span></th>
                <th class="r">PE</th>
                <th class="r">PB</th>
                <th class="r" @click="toggleSort('score')">综合分 <span class="arrow">{{ arrow('score') }}</span></th>
                <th>评级</th>
                <th>买入区</th>
                <th class="r">止损</th>
                <th class="r" @click="toggleSort('upside')">目标价 <span class="arrow">{{ arrow('upside') }}</span></th>
                <th class="r">五年 CAGR</th>
                <th>红利五星</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in paged" :key="row.s">
                <td class="ap-sub num">{{ row.s || '—' }}</td>
                <td class="ap-nm">{{ row.n || '—' }}</td>
                <td>
                  <div>{{ row.industry || '—' }}</div>
                  <div v-if="row.sector" class="ap-sub">{{ row.sector }}</div>
                </td>
                <td class="r num">{{ fmtNum(row.price, 2) }}</td>
                <td class="r num" :class="chgClass(row.chg)">{{ fmtPct(row.chg) }}</td>
                <td class="r num">{{ fmtPct(row.dy) }}</td>
                <td class="r num">{{ fmtNum(row.pe, 1) }}</td>
                <td class="r num">{{ fmtNum(row.pb, 2) }}</td>
                <td class="r num ap-score">{{ fmtNum(row.score, 1) }}</td>
                <td><span class="ap-tag">{{ row.rating || '—' }}</span></td>
                <td class="ap-sub">{{ zoneText(row) }}</td>
                <td class="r num">{{ fmtNum(row.stop, 2) }}</td>
                <td class="r num">
                  <div>{{ fmtNum(row.target, 2) }}</div>
                  <div class="ap-sub" :class="upsideClass(row)">{{ fmtPct(upsideOf(row)) }}</div>
                </td>
                <td class="r num" :class="chgClass(row.stats?.cagr5)">{{ row.stats?.cagr5 != null ? `${Number(row.stats.cagr5) > 0 ? '+' : ''}${fmtNum(row.stats.cagr5, 1)}%` : '—' }}</td>
                <td>
                  <span v-if="row.div5_ok" class="ap-star">达标</span>
                  <span v-else class="ap-sub">—</span>
                </td>
              </tr>
              <tr v-if="!paged.length">
                <td colspan="15" class="ap-empty">暂无符合条件的标的</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- 分页 -->
        <div class="ap-pager">
          <button type="button" class="ap-btn" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button type="button" class="ap-btn" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span class="muted">每页 {{ PAGE_SIZE }} 条</span>
        </div>
      </section>

      <p class="ap-foot">
        页面由 Nuxt 静态生成 · 数据契约与后端 /api/v1/ai-plan 同源，静态产物回退 public/data/ai-plan.json；表内指标为规则化刻度，不构成收益预测。
        <a class="ap-legacy" :href="legacyHref">旧版完整交互计算器（ai_plan.html）</a>
      </p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { AiPlanItem, AiPlanPayload } from '~/types/ai-plan'

useHead({ title: 'AI 建仓测算 · AlphaScope' })

const PAGE_SIZE = 50

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const legacyHref = `${base}ai_plan.html`

const { data: payload, error, loading, refresh } = usePortalData<AiPlanPayload>('ai-plan')

const plans = computed<AiPlanItem[]>(() => payload.value?.ai_plan?.plans ?? [])

// ---------------- 筛选状态 ----------------
const q = ref('')
const rating = ref('')
const sortKey = ref<'score' | 'dy' | 'upside'>('score')
const sortDir = ref<-1 | 1>(-1)
const page = ref(1)

watch([q, rating, sortKey], () => {
  page.value = 1
})

// ---------------- KPI ----------------
const kpis = computed(() => {
  const all = plans.value
  const scores: number[] = []
  const dys: number[] = []
  const upsides: number[] = []
  let div5Count = 0
  for (const r of all) {
    if (typeof r.score === 'number') scores.push(r.score)
    if (typeof r.dy === 'number') dys.push(r.dy)
    const up = upsideOf(r)
    if (up != null) upsides.push(up)
    if (r.div5_ok) div5Count += 1
  }
  return {
    total: all.length,
    scoredCount: scores.length,
    avgScore: scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null,
    avgDy: dys.length ? dys.reduce((a, b) => a + b, 0) / dys.length : null,
    div5Count,
    avgUpside: upsides.length ? upsides.reduce((a, b) => a + b, 0) / upsides.length : null,
  }
})

// ---------------- 评级选项 ----------------
function countBy(access: (r: AiPlanItem) => string | null | undefined) {
  const counter: Record<string, number> = {}
  for (const r of plans.value) {
    const v = access(r) || ''
    if (!v) continue
    counter[v] = (counter[v] || 0) + 1
  }
  return Object.entries(counter)
    .sort((a, b) => b[1] - a[1])
    .map(([value, n]) => ({ value, label: `${value} (${n})` }))
}
const ratingOptions = computed(() => countBy((r) => r.rating))

// ---------------- 过滤 + 排序 ----------------
function matchText(r: AiPlanItem, kw: string) {
  const hay = `${r.s || ''} ${r.n || ''} ${r.industry || ''} ${r.sector || ''}`.toLowerCase()
  return hay.includes(kw)
}

function upsideOf(r: AiPlanItem): number | null {
  if (typeof r.target !== 'number' || typeof r.price !== 'number' || r.price <= 0) return null
  return (r.target - r.price) / r.price * 100
}

function sortValue(r: AiPlanItem, key: 'score' | 'dy' | 'upside'): number | null {
  if (key === 'score') return typeof r.score === 'number' ? r.score : null
  if (key === 'dy') return typeof r.dy === 'number' ? r.dy : null
  return upsideOf(r)
}

const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const out = plans.value.filter((r) => {
    if (kw && !matchText(r, kw)) return false
    if (rating.value && r.rating !== rating.value) return false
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
    return (av - bv) * dir
  })
  return out
})

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))

watch(totalPages, (tp) => {
  if (page.value > tp) page.value = tp
})

const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

function toggleSort(key: 'score' | 'dy' | 'upside') {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === -1 ? 1 : -1
  } else {
    sortKey.value = key
    sortDir.value = -1
  }
}

function arrow(key: 'score' | 'dy' | 'upside') {
  if (sortKey.value !== key) return ''
  return sortDir.value === -1 ? '▼' : '▲'
}

function resetFilters() {
  q.value = ''
  rating.value = ''
  sortKey.value = 'score'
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
function chgClass(v: number | null | undefined) {
  if (typeof v !== 'number') return 'muted'
  return v > 0 ? 'up' : v < 0 ? 'down' : 'muted'
}
function upsideClass(r: AiPlanItem) {
  const up = upsideOf(r)
  if (up == null) return 'muted'
  return up > 0 ? 'up' : up < 0 ? 'down' : 'muted'
}
function zoneText(r: AiPlanItem): string {
  if (typeof r.zl !== 'number' || typeof r.zh !== 'number') return '—'
  return `${r.zl.toFixed(2)} ~ ${r.zh.toFixed(2)}`
}
</script>

<style scoped>
.ap-wrap { max-width: 1280px; margin: 0 auto; padding: 26px 22px 60px; }
.ap-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.ap-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.ap-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.ap-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.ap-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.ap-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.ap-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.ap-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.ap-input, .ap-select { border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 9px; padding: 7px 10px; font-size: 12.5px; font-family: inherit; }
.ap-input { min-width: 220px; }
.ap-btn { border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); border-radius: 9px; padding: 7px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer; transition: .15s; }
.ap-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.ap-btn:disabled { opacity: .45; cursor: not-allowed; }
.ap-cnt { font-size: 12px; color: var(--muted); margin-left: auto; }
.ap-scroll { overflow-x: auto; }
.ap-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 1180px; }
.ap-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.ap-t th.r { text-align: right; }
.ap-t th[class*='r'] { cursor: pointer; user-select: none; }
.ap-t th:hover { color: var(--brand); }
.ap-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.ap-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.ap-t tr:last-child td { border-bottom: none; }
.ap-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.ap-sub { font-size: 11px; color: var(--muted-2); margin-top: 3px; white-space: nowrap; }
.ap-score { font-weight: 800; }
.ap-tag { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); white-space: nowrap; }
.ap-star { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--down-soft); color: var(--down); white-space: nowrap; }
.up { color: var(--up); }
.down { color: var(--down); }
.arrow { font-size: 10px; color: var(--brand); }
.ap-empty { color: var(--muted-2); text-align: center; padding: 26px 0; }
.ap-pager { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; font-size: 12.5px; color: var(--ink-2); }
.ap-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; line-height: 1.7; }
.ap-legacy { display: inline-block; margin-left: 6px; color: var(--brand); font-weight: 700; }
.ap-legacy:hover { text-decoration: underline; }
.ap-state { color: var(--muted); padding: 30px 0; font-size: 13px; }
.ap-error { display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
@media (max-width: 720px) {
  .ap-kpi .v { font-size: 17px; }
  .ap-input { min-width: 140px; }
}
</style>
