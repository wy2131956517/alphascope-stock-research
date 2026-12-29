<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>板块研究 · 划分与成分</h1>
      <p class="tool-lead">
        按驱动因子归并的同源板块；点击板块查看成分标的的评分、估值与股息。先判断行业在哪，再判断个股贵不贵。
        <span class="muted">更新于 {{ payload?.updated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !payload" class="tool-empty">正在加载板块数据…</p>
    <div v-else-if="error && !payload" class="tool-error">
      板块数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refresh">重试</button>
    </div>
    <div v-else-if="!payload || !payload.sectors?.length" class="tool-empty">暂无板块数据。</div>

    <template v-else>
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">覆盖板块</div><div class="v num">{{ payload.count }}</div><div class="n">按驱动因子归并</div></div>
        <div class="tool-kpi"><div class="k">覆盖标的</div><div class="v num">{{ totalStocks }}</div><div class="n">全池去重前成分计数</div></div>
        <div class="tool-kpi"><div class="k">建议买入标的</div><div class="v num">{{ totalBuy }}</div><div class="n">评级为强烈推荐 / 建议买入</div></div>
        <div class="tool-kpi"><div class="k">评分最高板块</div><div class="v" style="font-size:17px">{{ topSector?.name || '—' }}</div><div class="n">均分 {{ fmt(topSector?.avg_score) }} · {{ topSector?.count }} 只</div></div>
      </div>

      <div class="tool-ctl">
        <input v-model="q" class="tool-input" type="search" placeholder="搜索板块 / 成分股代码 / 名称" />
        <select v-model="sortKey" class="tool-select">
          <option value="score">按板块均分排序</option>
          <option value="count">按成分数量排序</option>
          <option value="buy">按建议买入数排序</option>
          <option value="upside">按平均估值空间排序</option>
        </select>
        <span class="tool-cnt">板块 <b>{{ filtered.length }}</b> / {{ sectors.length }}</span>
      </div>

      <div class="sec-layout">
        <aside class="sec-list">
          <button
            v-for="s in filtered"
            :key="s.id"
            type="button"
            class="sec-item"
            :class="{ on: activeId === s.id }"
            @click="selectedId = s.id"
          >
            <span class="sec-dot" :style="{ background: s.color || '#2563eb' }" />
            <span class="sec-main">
              <span class="sec-name">{{ s.name }}</span>
              <span class="tool-sub">{{ s.count }} 只 · 均分 {{ fmt(s.avg_score) }} · 买入 {{ s.buy_cnt }}</span>
            </span>
            <span class="tool-tag" :class="toneClass(s.grade?.tone)">{{ s.grade?.label || '—' }}</span>
          </button>
          <div v-if="!filtered.length" class="tool-empty">没有匹配的板块</div>
        </aside>

        <section v-if="selected" class="tool-card sec-detail">
          <div class="sec-head">
            <div>
              <h3 style="margin-bottom:3px">{{ selected.name }} <span class="tool-tag">{{ selected.count }} 只</span></h3>
              <div class="tool-sub">{{ selected.grade?.label || '—' }} · 均分 {{ fmt(selected.avg_score) }} · 均 PE {{ fmt(selected.avg_pe) }} · 均估值空间 {{ pct(selected.avg_upside) }}</div>
            </div>
            <div class="tool-ctl" style="margin:0">
              <input v-model="stockQ" class="tool-input" style="min-width:140px" type="search" placeholder="筛选成分股" />
              <select v-model="stockSort" class="tool-select">
                <option value="score">按综合分</option>
                <option value="chg">按涨跌幅</option>
                <option value="dy">按股息率</option>
                <option value="upside">按估值空间</option>
              </select>
            </div>
          </div>

          <div class="tool-scroll" style="margin-top:10px">
            <table class="tool-table">
              <thead>
                <tr>
                  <th>标的</th><th>行业</th><th class="r">现价</th><th class="r">涨跌%</th>
                  <th class="r">综合分</th><th>评级</th><th class="r">PE</th><th class="r">股息%</th><th class="r">估值空间</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in pagedStocks" :key="r.symbol">
                  <td>
                    <a class="tool-link" :href="href(r.report_href)">{{ r.name }}</a>
                    <div class="tool-sub num">{{ r.symbol }} · {{ r.market }}</div>
                  </td>
                  <td class="tool-sub">{{ r.industry || '—' }}</td>
                  <td class="r num">{{ fmt(r.price, 2) }}</td>
                  <td class="r num" :class="chgClass(r.change_pct)">{{ pct(r.change_pct) }}</td>
                  <td class="r num"><b>{{ fmt(r.overall_score) }}</b></td>
                  <td><span class="tool-tag brand">{{ r.rating || '—' }}</span></td>
                  <td class="r num">{{ fmt(r.pe_ttm) }}</td>
                  <td class="r num">{{ pctNoSign(r.dividend_yield_pct) }}</td>
                  <td class="r num" :class="chgClass(r.upside_pct)">{{ pct(r.upside_pct) }}</td>
                </tr>
                <tr v-if="!pagedStocks.length"><td colspan="9" class="tool-empty">没有匹配的成分股</td></tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
            <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="page >= totalPages" @click="page += 1">下一页</button>
            <span>共 {{ filteredStocks.length }} 只 · 每页 {{ PAGE_SIZE }} 条</span>
          </div>
        </section>
      </div>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 数据来自研报快照与板块归并结果 · 不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

useHead({ title: '板块 · AlphaScope' })

interface SectorStock { symbol: string; name: string; market?: string; industry?: string; price?: number; change_pct?: number; overall_score?: number; rating?: string; pe_ttm?: number; dividend_yield_pct?: number; upside_pct?: number; report_href?: string }
interface Sector { id: string; name: string; color?: string; count: number; avg_score?: number; buy_cnt?: number; grade?: { label?: string; tone?: string }; avg_pe?: number; avg_upside?: number; href?: string; stocks?: SectorStock[] }
interface SectorsPayload { updated_at?: string; count: number; sectors: Sector[] }

const PAGE_SIZE = 20
const { data: payload, error, loading, refresh } = usePortalData<SectorsPayload>('sectors')

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

const sectors = computed(() => payload.value?.sectors || [])
const q = ref('')
const sortKey = ref<'score' | 'count' | 'buy' | 'upside'>('score')
const selectedId = ref('')

function matchSector(s: Sector, kw: string) {
  if (!kw) return true
  if (`${s.name} ${s.id}`.toLowerCase().includes(kw)) return true
  return (s.stocks || []).some((r) => `${r.symbol} ${r.name}`.toLowerCase().includes(kw))
}
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const list = sectors.value.filter((s) => matchSector(s, kw))
  const key = sortKey.value
  list.sort((a, b) => {
    if (key === 'score') return (b.avg_score ?? -1e9) - (a.avg_score ?? -1e9)
    if (key === 'count') return (b.count || 0) - (a.count || 0)
    if (key === 'buy') return (b.buy_cnt || 0) - (a.buy_cnt || 0)
    return (b.avg_upside ?? -1e9) - (a.avg_upside ?? -1e9)
  })
  return list
})
const route = useRoute()
const activeId = computed(() => {
  const list = filtered.value
  if (selectedId.value && list.some((s) => s.id === selectedId.value)) return selectedId.value
  const qId = String(route.query.id || '').trim()
  if (qId && list.some((s) => s.id === qId)) return qId
  return list[0]?.id || ''
})
const selected = computed(() => sectors.value.find((s) => s.id === activeId.value) || null)
const topSector = computed(() => [...sectors.value].sort((a, b) => (b.avg_score ?? 0) - (a.avg_score ?? 0))[0] || null)
const totalStocks = computed(() => sectors.value.reduce((acc, s) => acc + (s.count || 0), 0))
const totalBuy = computed(() => sectors.value.reduce((acc, s) => acc + (s.buy_cnt || 0), 0))

const stockQ = ref('')
const stockSort = ref<'score' | 'chg' | 'dy' | 'upside'>('score')
const page = ref(1)
watch([selectedId, stockQ, stockSort], () => { page.value = 1 })

const filteredStocks = computed(() => {
  const kw = stockQ.value.trim().toLowerCase()
  const list = (selected.value?.stocks || []).filter((r) => !kw || `${r.symbol} ${r.name} ${r.industry || ''}`.toLowerCase().includes(kw))
  const key = stockSort.value
  list.sort((a, b) => {
    if (key === 'score') return (b.overall_score ?? -1e9) - (a.overall_score ?? -1e9)
    if (key === 'chg') return (b.change_pct ?? -1e9) - (a.change_pct ?? -1e9)
    if (key === 'dy') return (b.dividend_yield_pct ?? -1e9) - (a.dividend_yield_pct ?? -1e9)
    return (b.upside_pct ?? -1e9) - (a.upside_pct ?? -1e9)
  })
  return list
})
const totalPages = computed(() => Math.max(1, Math.ceil(filteredStocks.value.length / PAGE_SIZE)))
watch(totalPages, (n) => { if (page.value > n) page.value = n })
const pagedStocks = computed(() => filteredStocks.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function pctNoSign(v?: number | null) { return v == null ? '—' : `${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function toneClass(tone?: string) { return tone === 'strong' || tone === 'good' ? 'ok' : tone === 'weak' || tone === 'bad' ? 'bad' : 'brand' }
</script>

<style scoped>
.sec-layout { display: grid; grid-template-columns: 310px minmax(0, 1fr); gap: 14px; align-items: start; }
.sec-list { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; box-shadow: var(--shadow); padding: 8px; max-height: calc(100vh - var(--header-offset, 98px) - 16px); overflow: auto; display: flex; flex-direction: column; gap: 4px; position: sticky; top: var(--header-offset, 98px); }
.sec-item { display: flex; align-items: center; gap: 9px; width: 100%; text-align: left; border: 1px solid transparent; background: transparent; border-radius: 10px; padding: 9px 9px; font-family: inherit; cursor: pointer; color: var(--ink); }
.sec-item:hover { background: var(--surface-2); }
.sec-item.on { background: var(--brand-soft); border-color: color-mix(in srgb, var(--brand) 30%, transparent); }
.sec-dot { width: 9px; height: 9px; border-radius: 50%; flex: none; }
.sec-main { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 2px; }
.sec-name { font-weight: 800; font-size: 13px; }
.sec-detail { min-width: 0; margin-bottom: 0; }
.sec-head { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; align-items: flex-start; }
@media (max-width: 900px) {
  .sec-layout { grid-template-columns: 1fr; }
  .sec-list { position: static; max-height: 300px; }
}
</style>