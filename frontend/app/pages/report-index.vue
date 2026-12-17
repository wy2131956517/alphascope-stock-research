<template>
  <main class="ri-wrap">
    <!-- 加载态 -->
    <p v-if="loading && !payload" class="ri-state">正在加载研报库数据…</p>

    <!-- 错误态：不写硬报错文案，提供重试 -->
    <div v-else-if="error && !payload" class="ri-state ri-error">
      <p>研报库数据暂时不可用，请稍后重试。</p>
      <button class="ri-btn" type="button" @click="refresh">重新加载</button>
    </div>

    <!-- 空态：接口与静态 JSON 均无数据 -->
    <div v-else-if="!payload" class="ri-state">暂无研报数据</div>

    <template v-else>
      <p class="ri-lead">
        研报库汇总 {{ items.length }} 只标的的逐条研报入口；链接指向既有研报产物，本页不复制、不改动报告正文。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <!-- 顶部 KPI -->
      <div class="ri-kpis">
        <div class="ri-kpi">
          <div class="k">研报总数</div>
          <div class="v num">{{ block.total }}</div>
          <div class="n">覆盖板块 {{ sectorOptions.length }} 个</div>
        </div>
        <div class="ri-kpi">
          <div class="k">A股</div>
          <div class="v num">{{ marketCount('A') }}</div>
          <div class="n">港股 {{ marketCount('HK') }} · 美股 {{ marketCount('US') }}</div>
        </div>
        <div class="ri-kpi">
          <div class="k">板块数</div>
          <div class="v num">{{ sectorOptions.length }}</div>
          <div class="n">覆盖市场 {{ block.by_market.length }} 个</div>
        </div>
        <div class="ri-kpi">
          <div class="k">数据截止</div>
          <div class="v v-sm">{{ payload.data_asof || '—' }}</div>
          <div class="n">生成于 {{ payload.generated_at || '—' }}</div>
        </div>
      </div>

      <section class="ri-card">
        <!-- 筛选行 -->
        <div class="ri-ctl">
          <input v-model="q" class="ri-input" type="text" placeholder="按代码 / 名称 / 行业 / 板块搜索" />
          <select v-model="market" class="ri-select">
            <option value="">全部市场</option>
            <option value="A">A股</option>
            <option value="HK">港股</option>
            <option value="US">美股</option>
          </select>
          <select v-model="sector" class="ri-select">
            <option value="">全部板块</option>
            <option v-for="opt in sectorOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select v-model="rating" class="ri-select">
            <option value="">全部评级</option>
            <option v-for="opt in ratingOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <button type="button" class="ri-btn" @click="resetFilters">重置</button>
          <span class="ri-cnt">命中 <b class="num">{{ filtered.length }}</b> / {{ items.length }} 只</span>
        </div>

        <!-- 数据表 -->
        <div class="ri-scroll">
          <table class="ri-t">
            <thead>
              <tr>
                <th class="r" @click="toggleSort('symbol')">代码 <span class="arrow">{{ arrow('symbol') }}</span></th>
                <th>名称</th>
                <th>市场</th>
                <th>板块</th>
                <th>评级</th>
                <th class="r" @click="toggleSort('overall_score')">综合评分 <span class="arrow">{{ arrow('overall_score') }}</span></th>
                <th>研报</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in paged" :key="row.symbol">
                <td class="r num">{{ row.symbol || '—' }}</td>
                <td>
                  <div class="ri-nm">{{ row.name || '—' }}</div>
                  <div v-if="row.industry" class="ri-sub">{{ row.industry }}</div>
                </td>
                <td><span class="ri-tag">{{ marketLabel(row.market) }}</span></td>
                <td>
                  <div>{{ row.sector_name || '—' }}</div>
                </td>
                <td><span class="ri-rating">{{ row.rating || '—' }}</span></td>
                <td class="r num ri-score">{{ fmtScore(row.overall_score) }}</td>
                <td>
                  <a
                    v-if="row.exists && row.report_file"
                    class="ri-link"
                    :href="reportUrl(row)"
                    target="_blank"
                    rel="noopener"
                  >查看研报</a>
                  <span v-else class="ri-na">暂无研报</span>
                </td>
              </tr>
              <tr v-if="!paged.length">
                <td colspan="7" class="ri-empty">暂无符合条件的标的</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- 分页 -->
        <div class="ri-pager">
          <button type="button" class="ri-btn" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button type="button" class="ri-btn" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span class="muted">每页 {{ PAGE_SIZE }} 条</span>
        </div>
      </section>

      <p class="ri-foot">页面由 Nuxt 静态生成 · 数据契约与后端 /api/v1/reports 同源，静态产物回退 public/data/report-index.json；研报链接指向既有产物，未在本页复制或改动报告正文。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ReportIndexBlock, ReportIndexItem, ReportIndexPayload } from '~/types/reports'

useHead({ title: '研报库 · AlphaScope' })

const PAGE_SIZE = 50

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`

const { data: payload, error, loading, refresh } = usePortalData<ReportIndexPayload>('report-index')

// 空块兜底：数据未就绪时模板/脚本访问 block.* 不会碰到 null。
const EMPTY_BLOCK: ReportIndexBlock = { total: 0, by_market: [], by_sector: [], items: [] }
const block = computed<ReportIndexBlock>(() => payload.value?.report_index ?? EMPTY_BLOCK)
const items = computed<ReportIndexItem[]>(() => block.value.items)

// ---------------- 筛选状态 ----------------
const q = ref('')
const market = ref('')
const sector = ref('')
const rating = ref('')
const sortKey = ref<'overall_score' | 'symbol'>('overall_score')
const sortDir = ref<-1 | 1>(-1)
const page = ref(1)

watch([q, market, sector, rating], () => {
  page.value = 1
})

// ---------------- KPI / 下拉选项 ----------------
function marketCount(code: string): number {
  const hit = block.value.by_market.find((m) => m.market === code)
  return hit ? hit.count : 0
}

const sectorOptions = computed(() =>
  block.value.by_sector.map((s) => ({
    value: s.sector_id ?? '',
    label: `${s.sector_name || '—'} (${s.count})`,
  })),
)

const ratingOptions = computed(() => {
  const counter: Record<string, number> = {}
  for (const r of items.value) {
    const v = r.rating || ''
    if (!v) continue
    counter[v] = (counter[v] || 0) + 1
  }
  return Object.entries(counter)
    .sort((a, b) => b[1] - a[1])
    .map(([value, n]) => ({ value, label: `${value} (${n})` }))
})

// ---------------- 过滤 + 排序 ----------------
function matchText(r: ReportIndexItem, kw: string) {
  const hay = `${r.symbol || ''} ${r.name || ''} ${r.industry || ''} ${r.sector_name || ''}`.toLowerCase()
  return hay.includes(kw)
}

const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const out = items.value.filter((r) => {
    if (kw && !matchText(r, kw)) return false
    if (market.value && r.market !== market.value) return false
    if (sector.value && r.sector_id !== sector.value) return false
    if (rating.value && r.rating !== rating.value) return false
    return true
  })

  const dir = sortDir.value
  out.sort((a, b) => {
    const av = sortValue(a)
    const bv = sortValue(b)
    if (av == null && bv == null) return 0
    if (av == null) return 1
    if (bv == null) return -1
    if (typeof av === 'number' && typeof bv === 'number') return (av - bv) * dir
    return String(av).localeCompare(String(bv)) * dir
  })
  return out
})

function sortValue(r: ReportIndexItem): number | string | null {
  if (sortKey.value === 'overall_score') {
    return typeof r.overall_score === 'number' ? r.overall_score : null
  }
  return r.symbol || null
}

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))

watch(totalPages, (tp) => {
  if (page.value > tp) page.value = tp
})

const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

function toggleSort(key: 'overall_score' | 'symbol') {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === -1 ? 1 : -1
  } else {
    sortKey.value = key
    sortDir.value = key === 'symbol' ? 1 : -1
  }
}

function arrow(key: string) {
  if (sortKey.value !== key) return ''
  return sortDir.value === -1 ? '▼' : '▲'
}

function resetFilters() {
  q.value = ''
  market.value = ''
  sector.value = ''
  rating.value = ''
  page.value = 1
}

// ---------------- 展示格式化 ----------------
function fmtScore(v: number | null | undefined): string {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(1)
}

function marketLabel(m?: string | null): string {
  if (m === 'A') return 'A股'
  if (m === 'HK') return '港股'
  if (m === 'US') return '美股'
  return m || '—'
}

function reportUrl(row: ReportIndexItem): string {
  if (!row.exists || !row.report_file) return ''
  return `${base}reports/${row.report_file}`
}
</script>

<style scoped>
.ri-wrap { max-width: 1280px; margin: 0 auto; padding: 26px 22px 60px; }
.ri-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.ri-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.ri-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.ri-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.ri-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.ri-kpi .v-sm { font-size: 15px; line-height: 1.5; }
.ri-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.ri-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.ri-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.ri-input, .ri-select { border: 1px solid var(--line); background: var(--surface); color: var(--ink); border-radius: 9px; padding: 7px 10px; font-size: 12.5px; font-family: inherit; }
.ri-input { min-width: 220px; }
.ri-btn { border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); border-radius: 9px; padding: 7px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer; transition: .15s; }
.ri-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.ri-btn:disabled { opacity: .45; cursor: not-allowed; }
.ri-cnt { font-size: 12px; color: var(--muted); margin-left: auto; }
.ri-scroll { overflow-x: auto; }
.ri-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 860px; }
.ri-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.ri-t th.r { text-align: right; }
.ri-t th[class*='r'] { cursor: pointer; user-select: none; }
.ri-t th:hover { color: var(--brand); }
.ri-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.ri-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.ri-t tr:last-child td { border-bottom: none; }
.ri-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.ri-sub { font-size: 11px; color: var(--muted-2); margin-top: 3px; white-space: nowrap; }
.ri-score { font-weight: 800; }
.ri-tag { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--surface-2); color: var(--muted); white-space: nowrap; }
.ri-rating { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); white-space: nowrap; }
.ri-link { font-weight: 700; color: var(--brand); white-space: nowrap; }
.ri-link:hover { text-decoration: underline; }
.ri-na { font-size: 11.5px; color: var(--muted-2); white-space: nowrap; }
.arrow { font-size: 10px; color: var(--brand); }
.ri-empty { color: var(--muted-2); text-align: center; padding: 26px 0; }
.ri-pager { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; font-size: 12.5px; color: var(--ink-2); }
.ri-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.ri-state { color: var(--muted); padding: 30px 0; font-size: 13px; }
.ri-error { display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
@media (max-width: 720px) {
  .ri-kpi .v { font-size: 17px; }
  .ri-input { min-width: 140px; }
}
</style>
