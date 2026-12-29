<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>全市场公司资料库</h1>
      <p class="tool-lead">
        全市场 A 股公司档案：行情快照、主营与简介、概念亮点、券商研报与分红行动按需加载。列表只在进入页面时加载索引，点开某家公司才拉取它的详情分片。
        <span class="muted">索引更新于 {{ meta?.generated_at || '—' }} · 共 {{ rows.length }} 家</span>
      </p>
    </section>

    <p v-if="loading && !rows.length" class="tool-empty">正在加载公司索引（精简版约 0.38MB，行情按页按需加载）…</p>
    <div v-else-if="error && !rows.length" class="tool-error">
      公司索引暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="reload">重试</button>
    </div>

    <template v-else-if="rows.length">
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">公司总数</div><div class="v num">{{ rows.length }}</div><div class="n">按市场分片存储，共 {{ shardCount }} 个分片</div></div>
        <div class="tool-kpi"><div class="k">有研报覆盖</div><div class="v num">{{ withReports }}</div><div class="n">索引 reports 字段 &gt; 0</div></div>
        <div class="tool-kpi"><div class="k">行业数</div><div class="v num">{{ industries.length }}</div><div class="n">按同花顺行业分类</div></div>
        <div class="tool-kpi"><div class="k">模块</div><div class="v" style="font-size:12.5px;font-weight:700">5 类详情</div><div class="n">基本资料 / 亮点 / 实时快照 / 研报 / 分红</div></div>
      </div>

      <section v-if="detail || detailLoading || detailError" class="tool-card cd-detail">
        <div class="cd-detail-head">
          <div>
            <h3 style="margin-bottom:2px">{{ detail?.basic?.name || activeName || '正在加载公司详情…' }} <span class="tool-sub num">{{ activeCode }}</span></h3>
            <div class="tool-sub" v-if="detail">{{ detail.basic?.market }} · {{ detail.basic?.board }} · {{ detail.basic?.industry }}</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <NuxtLink v-if="activeCode" class="tool-btn sm" :to="`/stock-calc?symbol=${encodeURIComponent(activeCode)}`">算建仓/做T</NuxtLink>
            <NuxtLink v-if="activeCode" class="tool-btn sm" :to="`/portfolio-lab?symbols=${encodeURIComponent(activeCode)}`">组合回测</NuxtLink>
            <button type="button" class="tool-btn sm" @click="closeDetail">关闭</button>
          </div>
        </div>
        <div v-if="detailLoading" class="tool-empty">正在按需加载详情分片…</div>
        <div v-else-if="detailError" class="tool-error">详情加载失败：{{ detailError }}</div>
        <template v-else-if="detail">
          <div v-if="snapshot" class="cd-metrics">
            <div><span>现价</span><b class="num">{{ fmt(snapshot.price, 2) }}</b></div>
            <div><span>涨跌幅</span><b class="num" :class="chgClass(snapshot.change_percent)">{{ pct(snapshot.change_percent) }}</b></div>
            <div><span>最高 / 最低</span><b class="num">{{ fmt(snapshot.high, 2) }} / {{ fmt(snapshot.low, 2) }}</b></div>
            <div><span>成交额</span><b class="num">{{ fmtMoney(snapshot.turnover) }}</b></div>
            <div><span>换手率 / 量比</span><b class="num">{{ fmt(snapshot.turnover_rate, 2) }}% / {{ fmt(snapshot.volume_ratio, 2) }}</b></div>
            <div><span>总市值</span><b class="num">{{ fmtMoney(snapshot.market_cap) }}</b></div>
            <div><span>PE(TTM)</span><b class="num">{{ fmt(snapshot.pe_ttm, 2) }}</b></div>
            <div><span>主力净流入</span><b class="num" :class="chgClass(snapshot.main_force_net_inflow)">{{ fmtMoney(snapshot.main_force_net_inflow) }}</b></div>
          </div>

          <div class="tool-grid2" style="margin-top:12px">
            <div>
              <h4>公司亮点与主营（同花顺）</h4>
              <div v-if="profile" class="cd-kv">
                <div v-if="profile.company_highlights"><span>亮点</span><b>{{ profile.company_highlights }}</b></div>
                <div v-if="profile.main_business"><span>主营</span><b>{{ profile.main_business }}</b></div>
                <div v-if="profile.most_profitable_business"><span>最赚钱业务</span><b>{{ profile.most_profitable_business }}</b></div>
                <div v-if="profile.controller"><span>实控人</span><b>{{ profile.controller }}</b></div>
                <div v-if="profile.region"><span>地区</span><b>{{ profile.region }}</b></div>
                <div v-if="(profile.concepts || []).length"><span>概念</span><span class="tool-pill-row"><span v-for="c in profile.concepts" :key="c" class="tool-tag brand">{{ c }}</span></span></div>
              </div>
              <div v-else class="tool-sub">暂无亮点模块数据。</div>

              <h4 style="margin-top:12px">基本资料（东方财富 F10）</h4>
              <div v-if="basic" class="cd-kv">
                <div><span>公司全称</span><b>{{ basic.name_full || '—' }}</b></div>
                <div v-if="basic.name_en"><span>英文名</span><b>{{ basic.name_en }}</b></div>
                <div v-if="basic.former_name"><span>曾用名</span><b>{{ basic.former_name }}</b></div>
                <div v-if="basic.industry_em"><span>东财行业</span><b>{{ basic.industry_em }}</b></div>
                <div v-if="basic.industry_csrc"><span>证监会行业</span><b>{{ basic.industry_csrc }}</b></div>
                <div v-if="basic.company_profile"><span>简介</span><b style="font-weight:500">{{ basic.company_profile }}</b></div>
              </div>
              <div v-else class="tool-sub">暂无基本资料模块数据。</div>
            </div>

            <div>
              <h4>券商研报（{{ (reports || []).length }} 篇）</h4>
              <div v-if="(reports || []).length" class="tool-scroll" style="max-height:250px">
                <table class="tool-table">
                  <thead><tr><th>日期</th><th>标题 / 机构</th><th>评级</th></tr></thead>
                  <tbody>
                    <tr v-for="(r, i) in reports || []" :key="r.item_id || i">
                      <td class="tool-sub num">{{ r.date }}</td>
                      <td><a v-if="r.url" :href="r.url" target="_blank" rel="noopener" class="tool-link">{{ r.title }}</a><span v-else>{{ r.title }}</span><div class="tool-sub">{{ r.org }} · {{ r.researcher || '—' }}</div></td>
                      <td><span class="tool-tag brand">{{ r.rating || '—' }}</span></td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else class="tool-sub">暂无研报记录。</div>

              <h4 style="margin-top:12px">分红送配（{{ (actions || []).length }} 条）</h4>
              <div v-if="(actions || []).length" class="tool-scroll" style="max-height:230px">
                <table class="tool-table">
                  <thead><tr><th>实施日期</th><th>报告期</th><th>方案</th><th>进度</th></tr></thead>
                  <tbody>
                    <tr v-for="(a, i) in actions || []" :key="i">
                      <td class="tool-sub num">{{ a.date }}</td>
                      <td class="tool-sub num">{{ a.report_date }}</td>
                      <td>{{ a.summary }}</td>
                      <td class="tool-sub">{{ a.progress }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else class="tool-sub">暂无分红记录。</div>
            </div>
          </div>
        </template>
      </section>

      <section class="tool-card">
        <div class="tool-ctl">
          <input v-model="q" class="tool-input" type="search" placeholder="代码 / 名称 / 拼音 / 行业" />
          <select v-model="market" class="tool-select"><option value="">全部市场</option><option v-for="m in markets" :key="m" :value="m">{{ m }}</option></select>
          <select v-model="industry" class="tool-select" style="max-width:180px"><option value="">全部行业</option><option v-for="s in industries" :key="s" :value="s">{{ s }}</option></select>
          <label class="cd-check"><input v-model="onlyReports" type="checkbox" /> 仅有研报覆盖</label>
          <span class="tool-cnt">命中 <b>{{ filtered.length }}</b> / {{ rows.length }}</span>
        </div>
        <div class="tool-scroll" style="max-height:620px">
          <table class="tool-table">
            <thead><tr><th>代码</th><th>名称</th><th>市场 / 板块</th><th>行业</th><th class="r">现价</th><th class="r">涨跌%</th><th class="r">总市值</th><th class="r">PE</th><th class="r">研报数</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in paged" :key="r.code" :class="{ 'cd-on': r.code === activeCode }">
                <td class="num"><b>{{ r.code }}</b></td>
                <td><b>{{ r.name }}</b><div class="tool-sub">{{ r.pinyin }}</div></td>
                <td class="tool-sub">{{ r.market }} · {{ r.board }}</td>
                <td class="tool-sub">{{ r.industry || '—' }}</td>
                <td class="r num">{{ fmt(r.price, 2) }}</td>
                <td class="r num" :class="chgClass(r.pct)">{{ pct(r.pct) }}</td>
                <td class="r num">{{ fmtMoney(r.mcap) }}</td>
                <td class="r num">{{ fmt(r.pe, 2) }}</td>
                <td class="r num">{{ r.reports }}</td>
                <td><button class="tool-btn sm" type="button" @click="openDetail(r)">{{ r.code === activeCode ? '刷新' : '查看' }}</button></td>
              </tr>
              <tr v-if="!paged.length"><td colspan="10" class="tool-empty">没有匹配的公司</td></tr>
            </tbody>
          </table>
        </div>
        <div class="tool-pager">
          <button class="tool-btn sm" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button class="tool-btn sm" type="button" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span>每页 {{ PAGE_SIZE }} 家 · 共 {{ filtered.length }} 家</span>
        </div>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 公司资料按需读取分片 · 数据仅供研究参考，不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

useHead({ title: '公司资料库 · AlphaScope' })

interface CompanyRow { code: string; name: string; market: string; board: string; industry: string; pinyin: string; price?: number; pct?: number; mcap?: number; pe?: number; reports: number; shard: number; status?: number }
interface IndexPayload { generated_at?: string; shard_size?: number; count?: number; module_shards?: Record<string, string>; fields?: string[]; quote_fields?: string[]; quotes_path?: string; items?: any[][] }

const PAGE_SIZE = 40
const { data: idx, error, loading, reload } = useClientJson<IndexPayload>('companies/index.json')
const meta = computed(() => idx.value || null)
// 现价/涨跌/市值/PE 按分片懒加载：只拉当前页涉及的 1~2 个分片（每个约 3KB）
const quotesByShard = ref<Record<number, any[][]>>({})
const quotePromises = new Map<number, Promise<void>>()
function ensureQuotes(shard: number) {
  if (quotesByShard.value[shard] || quotePromises.has(shard)) return
  const dir = idx.value?.quotes_path || 'quotes'
  const file = `companies/${dir}/shard_${String(shard).padStart(4, '0')}.json`
  const p = fetchClientJson<any[]>(file, { cache: true })
    .then((rows) => {
      quotesByShard.value = { ...quotesByShard.value, [shard]: Array.isArray(rows) ? rows : [] }
    })
    .catch(() => {
      quotePromises.delete(shard)
    })
  quotePromises.set(shard, p)
}
const rows = computed<CompanyRow[]>(() => {
  const p = idx.value
  if (!p?.items) return []
  const f = p.fields || ['code', 'name', 'market', 'board', 'industry', 'pinyin', 'reports', 'shard', 'status']
  const qf = p.quote_fields || ['price', 'pct', 'mcap', 'pe']
  const shardSize = p.shard_size || 100
  return p.items.map((arr, i) => {
    const o: any = {}
    f.forEach((k, j) => { o[k] = arr[j] })
    const shard = o.shard ?? 0
    const q = quotesByShard.value[shard]?.[i % shardSize]
    if (Array.isArray(q)) qf.forEach((k, j) => { o[k] = q[j] })
    return o as CompanyRow
  })
})
const shardCount = computed(() => new Set(rows.value.map((r) => r.shard)).size)
const withReports = computed(() => rows.value.filter((r) => (r.reports || 0) > 0).length)
const markets = computed(() => Array.from(new Set(rows.value.map((r) => r.market).filter(Boolean))).sort() as string[])
const industries = computed(() => Array.from(new Set(rows.value.map((r) => r.industry).filter(Boolean))).sort() as string[])

const q = ref('')
const market = ref('')
const industry = ref('')
const onlyReports = ref(false)
const page = ref(1)
watch([q, market, industry, onlyReports], () => { page.value = 1 })
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return rows.value.filter((r) => {
    if (market.value && r.market !== market.value) return false
    if (industry.value && r.industry !== industry.value) return false
    if (onlyReports.value && !((r.reports || 0) > 0)) return false
    if (kw && !`${r.code} ${r.name} ${r.pinyin || ''} ${r.industry || ''}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
watch(totalPages, (n) => { if (page.value > n) page.value = n })
const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))
watch(
  () => Array.from(new Set(paged.value.map((r) => r.shard))).sort((a, b) => a - b).join(','),
  (key) => {
    if (!key) return
    for (const part of key.split(',')) {
      const n = Number(part)
      if (Number.isFinite(n)) ensureQuotes(n)
    }
  },
  { immediate: true },
)

const activeCode = ref('')
const activeName = ref('')
const detailLoading = ref(false)
const detailError = ref('')
const detail = ref<Record<string, any> | null>(null)
const snapshot = computed(() => detail.value?.snapshot || null)
const profile = computed(() => detail.value?.profile || null)
const basic = computed(() => detail.value?.basic || null)
const reports = computed<any[] | null>(() => detail.value?.reports || null)
const actions = computed<any[] | null>(() => detail.value?.actions || null)

const shardCache = new Map<string, Promise<any[]>>()
async function loadShard(file: string, cache = true): Promise<any[]> {
  if (cache && shardCache.has(file)) return shardCache.get(file)!
  const p = fetchClientJson<any>(file).then((d) => (Array.isArray(d) ? d : []))
  if (cache) shardCache.set(file, p)
  return p
}
const moduleCache = new Map<string, Promise<Record<string, any>>>()
async function loadModule(modPath: string, shard: number, code: string): Promise<any | null> {
  const clean = modPath.replace(/^\/+/, '')
  const normalized = clean.startsWith('companies/') ? clean : `companies/${clean}`
  const file = `${normalized}/shard_${String(shard).padStart(4, '0')}.json`
  let p = moduleCache.get(file)
  if (!p) {
    p = fetchClientJson<Record<string, any>>(file, { cache: true }).catch(() => {
      moduleCache.delete(file)
      return {}
    })
    moduleCache.set(file, p)
  }
  const data = await p
  return data?.[code]?.data ?? null
}

async function openDetail(row: CompanyRow) {
  activeCode.value = row.code
  activeName.value = row.name
  detailLoading.value = true
  detailError.value = ''
  detail.value = null
  try {
    const shardFile = `companies/shards/shard_${String(row.shard).padStart(4, '0')}.json`
    const shardRows = await loadShard(shardFile)
    const entry = shardRows.find((x: any) => x?.basic?.code === row.code) || null
    const base = entry?.basic || { ...row }
    const mods: Record<string, string> = idx.value?.module_shards || {}
    const [basicData, profileData, snapData, reportData, actionsData] = await Promise.all([
      loadModule(mods.company_basic || 'modules/company_basic', row.shard, row.code).catch(() => null),
      loadModule(mods.profile || 'modules/profile', row.shard, row.code).catch(() => null),
      loadModule(mods.market_snapshot || 'modules/market_snapshot', row.shard, row.code).catch(() => null),
      loadModule(mods.research_reports || 'modules/research_reports', row.shard, row.code).catch(() => null),
      loadModule(mods.corporate_actions || 'modules/corporate_actions', row.shard, row.code).catch(() => null),
    ])
    detail.value = {
      basic: { ...base, ...(basicData || {}) },
      profile: profileData,
      snapshot: snapData,
      reports: Array.isArray(reportData) ? reportData : [],
      actions: Array.isArray(actionsData) ? actionsData : [],
    }
  } catch (e) {
    detailError.value = e instanceof Error ? e.message : String(e)
  } finally {
    detailLoading.value = false
  }
  if (typeof window !== 'undefined') window.scrollTo({ top: 110, behavior: 'smooth' })
}
function closeDetail() {
  activeCode.value = ''
  activeName.value = ''
  detail.value = null
  detailError.value = ''
}

const route = useRoute()
let deepLinked = false
watch(rows, (list) => {
  if (deepLinked || !list.length) return
  const qCode = String(route.query.code || route.query.symbol || '').trim()
  if (!qCode) return
  const hit = list.find((r) => r.code === qCode)
  if (hit) {
    deepLinked = true
    q.value = qCode
    void openDetail(hit)
  }
}, { immediate: true })

function fmt(v?: number | null, d = 2) { return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function fmtMoney(v?: number | null) {
  if (v == null) return '—'
  const abs = Math.abs(Number(v))
  const sign = Number(v) < 0 ? '-' : ''
  if (abs >= 1e8) return `${sign}¥${(abs / 1e8).toFixed(2)} 亿`
  if (abs >= 1e4) return `${sign}¥${(abs / 1e4).toFixed(2)} 万`
  return `${sign}¥${abs.toFixed(0)}`
}
</script>

<style scoped>
.cd-detail { border-color: color-mix(in srgb, var(--brand) 32%, var(--line)); }
.cd-detail-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.cd-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(138px, 1fr)); gap: 8px; margin-top: 10px; }
.cd-metrics div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px; padding: 7px 9px; display: flex; flex-direction: column; gap: 2px; }
.cd-metrics span { font-size: 10.5px; color: var(--muted); }
.cd-metrics b { font-size: 12.5px; }
.cd-kv { display: flex; flex-direction: column; gap: 6px; font-size: 12px; line-height: 1.65; }
.cd-kv > div { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 8px; align-items: start; }
.cd-kv span:first-child { color: var(--muted); font-size: 11px; padding-top: 1px; }
.cd-kv b { font-weight: 600; color: var(--ink-2); }
.cd-check { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--muted); }
.cd-on { background: var(--brand-soft) !important; }
h4 { margin: 0 0 7px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
</style>