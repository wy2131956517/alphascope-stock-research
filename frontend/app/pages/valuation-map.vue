<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>质量 × 估值矩阵</h1>
      <p class="tool-lead">
        把全池标的同时放到「估值性价比（横轴）× 基本面质量（纵轴）」上：优先看高质量且价格合理，避开又贵又差。
        <span class="muted">{{ payload?.count || 0 }} 只标的 · 更新于 {{ payload?.updated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !payload" class="tool-empty">正在加载估值矩阵…</p>
    <div v-else-if="error && !payload" class="tool-error">
      估值矩阵数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refresh">重试</button>
    </div>
    <div v-else-if="!payload || !rows.length" class="tool-empty">暂无估值矩阵数据。</div>

    <template v-else>
      <div class="tool-kpis">
        <div class="tool-kpi" v-for="q in quadCards" :key="q.id" :style="{ borderTopColor: q.color, cursor: 'pointer' }" @click="activeQuad = activeQuad === q.id ? '' : q.id">
          <div class="k">{{ q.label }}</div>
          <div class="v num">{{ q.count }} <small style="font-size:11px;color:var(--muted)">只</small></div>
          <div class="n">{{ q.desc }}</div>
        </div>
      </div>

      <section class="tool-card">
        <div class="tool-ctl">
          <input v-model="q" class="tool-input" type="search" placeholder="搜索代码 / 名称 / 行业 / 板块" />
          <select v-model="market" class="tool-select">
            <option value="">全部市场</option>
            <option v-for="m in markets" :key="m" :value="m">{{ m }}</option>
          </select>
          <select v-model="sector" class="tool-select">
            <option value="">全部板块</option>
            <option v-for="s in sectors" :key="s" :value="s">{{ s }}</option>
          </select>
          <select v-model="activeQuad" class="tool-select">
            <option value="">全部象限</option>
            <option value="gold">高质量 · 合理价</option>
            <option value="cheap">低质量 · 便宜</option>
            <option value="expensive">高质量 · 偏贵</option>
            <option value="avoid">低质量 · 偏贵</option>
          </select>
          <button type="button" class="tool-btn" @click="reset">重置</button>
          <span class="tool-cnt">命中 <b>{{ filtered.length }}</b> / {{ rows.length }}</span>
        </div>
        <div class="vm-chart"><EChart :option="chartOption" height="470px" /></div>
        <div class="vm-legend">
          <span v-for="q in quadCards" :key="q.id"><i :style="{ background: q.color }" />{{ q.label }}</span>
          <span class="muted">横轴 = 估值性价比分，纵轴 = 基本面质量分；点大小 = 综合评分；灰线为 55 分分界。</span>
        </div>
      </section>

      <section class="tool-card">
        <div class="tool-ctl">
          <h3 style="margin:0">标的明细</h3>
          <select v-model="tableSort" class="tool-select" style="margin-left:auto">
            <option value="o">按综合分排序</option>
            <option value="v">按估值性价比排序</option>
            <option value="f">按质量分排序</option>
            <option value="up">按估值空间排序</option>
            <option value="chg">按涨跌幅排序</option>
          </select>
        </div>
        <div class="tool-scroll" style="max-height:560px">
          <table class="tool-table">
            <thead>
              <tr>
                <th>标的</th><th>板块 / 行业</th><th class="r">现价</th><th class="r">涨跌%</th>
                <th class="r">质量分</th><th class="r">估值分</th><th class="r">综合分</th>
                <th class="r">PE</th><th class="r">PB</th><th class="r">ROE%</th><th class="r">股息%</th><th class="r">空间%</th><th>象限</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in paged" :key="r.k || r.sy">
                <td><a class="tool-link" :href="href(r.h)">{{ r.n }}</a><div class="tool-sub num">{{ r.sy }} · {{ r.m }}</div></td>
                <td><div>{{ r.sec || '—' }}</div><div class="tool-sub">{{ r.ind || '' }}</div></td>
                <td class="r num">{{ fmt(r.px, 2) }}</td>
                <td class="r num" :class="chgClass(r.chg)">{{ pct(r.chg) }}</td>
                <td class="r num">{{ fmt(r.f) }}</td>
                <td class="r num">{{ fmt(r.v) }}</td>
                <td class="r num"><b>{{ fmt(r.o) }}</b></td>
                <td class="r num">{{ fmt(r.pe) }}</td>
                <td class="r num">{{ fmt(r.pb, 2) }}</td>
                <td class="r num">{{ fmt(r.roe) }}</td>
                <td class="r num">{{ fmt(r.dy) }}</td>
                <td class="r num">{{ pct(r.up) }}</td>
                <td><span class="tool-tag" :class="quadMeta[r.quad || '']?.cls">{{ quadMeta[r.quad || '']?.label || '—' }}</span></td>
              </tr>
              <tr v-if="!paged.length"><td colspan="13" class="tool-empty">没有匹配的标的</td></tr>
            </tbody>
          </table>
        </div>
        <div class="tool-pager">
          <button class="tool-btn sm" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button class="tool-btn sm" type="button" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span>每页 {{ PAGE_SIZE }} 条 · 点击上方象限卡片可筛选</span>
        </div>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 质量 / 估值分为规则化刻度 · 不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

useHead({ title: '估值地图 · AlphaScope' })

interface Row { k?: string; n?: string; sy?: string; m?: string; sec?: string; ind?: string; v?: number; f?: number; o?: number; pe?: number; pb?: number; roe?: number; dy?: number; up?: number; rt?: string; h?: string; px?: number; chg?: number; quad?: string }
interface Payload { updated_at?: string; count: number; rows: Row[] }

const PAGE_SIZE = 30
const quadMeta: Record<string, { label: string; cls: string; color: string; desc: string }> = {
  gold: { label: '高质量 · 合理价', cls: 'up', color: '#dc2626', desc: '质量≥55 且 估值≥55' },
  cheap: { label: '低质量 · 便宜', cls: 'brand', color: '#2563eb', desc: '估值≥55、质量<55' },
  expensive: { label: '高质量 · 偏贵', cls: 'warn', color: '#d97706', desc: '质量≥55、估值<55' },
  avoid: { label: '低质量 · 偏贵', cls: '', color: '#64748b', desc: '质量<55 且 估值<55' },
}

const { data: payload, error, loading, refresh } = usePortalData<Payload>('valuation-map')
const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

const rows = computed<Row[]>(() => (payload.value?.rows || []).map((r) => ({ ...r, quad: quadOf(r) })))
const markets = computed(() => Array.from(new Set(rows.value.map((r) => r.m).filter(Boolean))).sort() as string[])
const sectors = computed(() => Array.from(new Set(rows.value.map((r) => r.sec).filter(Boolean))).sort() as string[])
const q = ref('')
const market = ref('')
const sector = ref('')
const activeQuad = ref('')
const tableSort = ref<'o' | 'v' | 'f' | 'up' | 'chg'>('o')
const page = ref(1)
watch([q, market, sector, activeQuad, tableSort], () => { page.value = 1 })

function quadOf(r: Row) {
  if (r.v == null || r.f == null) return ''
  if (r.v >= 55 && r.f >= 55) return 'gold'
  if (r.f >= 55) return 'expensive'
  if (r.v >= 55) return 'cheap'
  return 'avoid'
}
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const list = rows.value.filter((r) => {
    if (kw && !`${r.sy || ''} ${r.n || ''} ${r.sec || ''} ${r.ind || ''}`.toLowerCase().includes(kw)) return false
    if (market.value && r.m !== market.value) return false
    if (sector.value && r.sec !== sector.value) return false
    if (activeQuad.value && r.quad !== activeQuad.value) return false
    return true
  })
  const key = tableSort.value
  list.sort((a, b) => (b[key] as number ?? -1e9) - (a[key] as number ?? -1e9))
  return list
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
watch(totalPages, (n) => { if (page.value > n) page.value = n })
const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

const quadCards = computed(() => ['gold', 'cheap', 'expensive', 'avoid'].map((id) => {
  const meta = quadMeta[id] ?? { label: id, cls: '', color: '#64748b', desc: '' }
  return { id, ...meta, count: rows.value.filter((r) => r.quad === id).length }
}))

const { palette: chartTheme } = useChartTheme()

const chartOption = computed(() => {
  const ct = chartTheme.value
  const defs = ['gold', 'cheap', 'expensive', 'avoid'].map((id) => {
    const meta = quadMeta[id] ?? { label: id, color: '#64748b' }
    return {
      name: meta.label,
      type: 'scatter',
      symbolSize: (val: number[]) => Math.max(5, Math.min(16, 5 + ((val[2] || 0) - 40) / 7)),
      itemStyle: { color: meta.color, opacity: 0.8 },
      data: filtered.value.filter((r) => r.quad === id && r.v != null && r.f != null).map((r) => [r.v, r.f, r.o ?? null, r.n, r.sy, r.rt, r.up]),
    }
  })
  return {
    animation: false,
    grid: { left: 46, right: 18, top: 18, bottom: 42 },
    tooltip: {
      trigger: 'item',
      backgroundColor: ct.tooltipBg,
      borderColor: ct.tooltipBorder,
      textStyle: { color: ct.tooltipText, fontSize: 12 },
      formatter: (p: any) => {
        const d = p.data || []
        return `<b>${d[3] || ''}</b> (${d[4] || ''})<br/>估值分 ${d[0] ?? '—'} · 质量分 ${d[1] ?? '—'} · 综合 ${d[2] ?? '—'}<br/>评级 ${d[5] || '—'} · 估值空间 ${d[6] == null ? '—' : d[6] + '%'}`
      },
    },
    xAxis: { name: '估值性价比', min: 0, max: 100, axisLine: { lineStyle: { color: ct.axisLine } }, axisLabel: { color: ct.muted }, nameTextStyle: { color: ct.muted }, splitLine: { lineStyle: { color: ct.splitLine } } },
    yAxis: { name: '基本面质量', min: 0, max: 100, axisLine: { lineStyle: { color: ct.axisLine } }, axisLabel: { color: ct.muted }, nameTextStyle: { color: ct.muted }, splitLine: { lineStyle: { color: ct.splitLine } } },
    series: defs.map((g, idx) => ({
      ...g,
      markLine: idx === 0
        ? { silent: true, symbol: 'none', lineStyle: { color: ct.muted, type: 'dashed' }, label: { show: false }, data: [{ xAxis: 55 }, { yAxis: 55 }] }
        : undefined,
    })),
  }
})

function reset() { q.value = ''; market.value = ''; sector.value = ''; activeQuad.value = ''; tableSort.value = 'o' }
function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
</script>

<style scoped>
.vm-chart { border: 1px solid var(--line-soft); border-radius: 12px; background: var(--surface-2); padding: 4px 4px 0; }
.vm-legend { display: flex; flex-wrap: wrap; gap: 9px 14px; margin-top: 9px; font-size: 11.5px; color: var(--muted); }
.vm-legend span { display: inline-flex; align-items: center; gap: 5px; }
.vm-legend i { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
</style>