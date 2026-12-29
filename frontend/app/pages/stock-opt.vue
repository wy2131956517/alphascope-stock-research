<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>单股策略回测</h1>
      <p class="tool-lead">
        对每只有足够历史的 A 股，用 10 套固定规则做走步样本外回测：前 500 日训练、后 250 日检验，取「样本外年化 − 0.5×最大回撤」最高的策略作为该股当前最优规则。所有结果含 0.14% 双边成本与 1.5% 现金收益。
        <span class="muted">目标波动 {{ data?.assumptions?.target_vol_pct ?? 20 }}% · 覆盖 {{ data?.summary?.count ?? 0 }} 只 · 更新于 {{ data?.generated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载单股回测索引（约 0.3MB，明细按需加载）…</p>
    <div v-else-if="error && !data" class="tool-error">
      单股回测数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="reload">重试</button>
    </div>

    <template v-else-if="data">
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">已回测标的</div><div class="v num">{{ data.summary?.count ?? items.length }}</div><div class="n">跳过 {{ data.summary?.skipped ?? skipped.length }} 只（历史不足 / 流动性）</div></div>
        <div class="tool-kpi" style="border-top-color:var(--status-ok)"><div class="k">高可信（A 档）</div><div class="v num">{{ data.summary?.a ?? 0 }}</div><div class="n">B 档 {{ data.summary?.b ?? 0 }} · C 档 {{ data.summary?.c ?? 0 }}</div></div>
        <div class="tool-kpi"><div class="k">A 档最优策略年化中位数</div><div class="v num">{{ fmt(data.summary?.a_best_ann_median) }}%</div><div class="n">同期买入持有中位数 {{ fmt(data.summary?.a_bh_ann_median) }}%</div></div>
        <div class="tool-kpi" style="border-top-color:var(--status-warn)"><div class="k">A 档跑赢买入持有</div><div class="v num">{{ data.summary?.a_beat_ann ?? 0 }} / {{ data.summary?.a ?? 0 }}</div><div class="n">跑赢基准的比例，样本内规则选择存在过拟合风险</div></div>
      </div>

      <div class="so-layout">
        <aside class="tool-card so-side">
          <h3>筛选标的</h3>
          <input v-model="q" class="tool-input" style="max-width:none;width:100%;margin-bottom:8px" type="search" placeholder="代码 / 名称 / 板块" />
          <div class="tool-ctl" style="gap:5px;margin-bottom:7px">
            <select v-model="tier" class="tool-select" style="flex:1">
              <option value="">全部可信度</option><option value="A">A 高可信</option><option value="B">B 中等</option><option value="C">C 低可信</option>
            </select>
            <select v-model="sortBy" class="tool-select" style="flex:1">
              <option value="score">按综合分</option><option value="ann">按最优年化</option><option value="beat">按超额</option>
            </select>
          </div>
          <div class="tool-sub" style="margin-bottom:6px">命中 {{ filtered.length }} 只 · 列表显示前 100 只</div>
          <div class="so-list">
            <button v-for="it in filtered.slice(0, 100)" :key="it.symbol" type="button" class="so-item" :class="{ on: it.symbol === selectedSymbol }" @click="selectedSymbol = it.symbol">
              <span class="so-item-main">
                <b>{{ it.name }} <span class="tool-sub num">{{ it.symbol }}</span></b>
                <span class="tool-sub">{{ it.best?.label || '—' }} · 年化 {{ fmt(it.best?.oos?.ann_pct) }}%</span>
              </span>
              <span class="tool-tag" :class="tierClass(it.trust?.tier)">{{ it.trust?.tier || '—' }}</span>
            </button>
            <div v-if="!filtered.length" class="tool-empty">没有匹配的标的</div>
          </div>
        </aside>

        <section v-if="selected" class="so-detail">
          <div class="tool-card">
            <div class="so-head">
              <div>
                <h2 style="margin:0;font-size:20px">{{ selected.name }} <span class="tool-sub num">{{ selected.symbol }} · {{ selected.sector_name }}</span></h2>
                <div style="display:flex;gap:7px;flex-wrap:wrap;margin-top:6px;align-items:center">
                  <span class="tool-tag" :class="tierClass(selected.trust?.tier)">{{ selected.trust?.tier }} 档 · {{ selected.trust?.label }}</span>
                  <span class="tool-tag brand">{{ selected.rating }}</span>
                  <span class="tool-tag">综合分 {{ fmt(selected.overall_score) }}</span>
                  <a class="tool-link" :href="href(selected.report_href)" target="_blank" rel="noopener">完整研报 →</a>
                  <NuxtLink class="tool-link" :to="`/stock-calc?symbol=${encodeURIComponent(selected.symbol)}`">算仓位/做T</NuxtLink>
                  <NuxtLink class="tool-link" :to="`/portfolio-lab?symbols=${encodeURIComponent(selected.symbol)}`">组合回测</NuxtLink>
                </div>
              </div>
              <div style="text-align:right">
                <div class="num" style="font-size:21px;font-weight:800">{{ fmt(selected.latest_price, 2) }}</div>
                <div class="tool-sub">{{ selected.latest_date }}</div>
              </div>
            </div>
            <div v-if="selected.verdict?.text" class="tool-note" style="margin-top:10px">
              <b>{{ selected.verdict?.level === 'good' ? '结论：' : '提示：' }}</b>{{ selected.verdict?.text }}
            </div>
          </div>

          <div v-if="detailError" class="tool-error">
            详细回测数据加载失败：{{ detailError }}
            <button class="tool-btn sm" type="button" style="margin-left:8px" @click="retryDetail">重试</button>
          </div>
          <div v-else-if="!detailReady" class="tool-empty">正在加载 {{ selected.name }} 的详细回测明细…</div>

          <template v-else>
          <div class="tool-card">
            <h3>最优策略：{{ selected.best?.label }} <span class="tool-sub">按风险调整后得分选出</span></h3>
            <div class="so-metrics">
              <div><span>样本外年化</span><b class="num" :class="chgClass(selected.best?.oos?.ann_pct)">{{ pct(selected.best?.oos?.ann_pct) }}</b></div>
              <div><span>累计收益</span><b class="num" :class="chgClass(selected.best?.oos?.total_return_pct)">{{ pct(selected.best?.oos?.total_return_pct) }}</b></div>
              <div><span>最大回撤</span><b class="num down">{{ pct(selected.best?.oos?.max_drawdown_pct) }}</b></div>
              <div><span>夏普</span><b class="num">{{ fmt(selected.best?.oos?.sharpe, 2) }}</b></div>
              <div><span>卡玛</span><b class="num">{{ fmt(selected.best?.oos?.calmar, 2) }}</b></div>
              <div><span>持仓暴露</span><b class="num">{{ fmt(selected.best?.oos?.exposure_pct) }}%</b></div>
              <div><span>交易次数</span><b class="num">{{ selected.best?.oos?.trades ?? '—' }}</b></div>
              <div><span>当前动作</span><b :class="actionClass(selected.best?.current?.action)">{{ selected.best?.current?.action }} {{ selected.best?.current?.position_weight_pct != null ? `${selected.best.current.position_weight_pct}%` : '' }}</b></div>
            </div>
            <p class="tool-sub" style="margin:8px 0 0">{{ selected.best?.current?.text }}</p>
          </div>

          <div class="tool-card">
            <h3>最优 vs 收益最高 vs 买入持有</h3>
            <div class="tool-scroll">
              <table class="tool-table">
                <thead><tr><th>方案</th><th>策略</th><th class="r">年化</th><th class="r">累计收益</th><th class="r">最大回撤</th><th>当前动作</th></tr></thead>
                <tbody>
                  <tr>
                    <td><span class="tool-tag brand">风险调整最优</span></td>
                    <td><b>{{ selected.best?.label }}</b></td>
                    <td class="r num" :class="chgClass(selected.best?.oos?.ann_pct)">{{ pct(selected.best?.oos?.ann_pct) }}</td>
                    <td class="r num" :class="chgClass(selected.best?.oos?.total_return_pct)">{{ pct(selected.best?.oos?.total_return_pct) }}</td>
                    <td class="r num down">{{ pct(selected.best?.oos?.max_drawdown_pct) }}</td>
                    <td class="tool-sub">{{ selected.best?.current?.action }} {{ selected.best?.current?.position_weight_pct != null ? `${selected.best.current.position_weight_pct}%` : '' }}</td>
                  </tr>
                  <tr>
                    <td><span class="tool-tag">收益最高</span></td>
                    <td><b>{{ selected.best_return?.label }}</b></td>
                    <td class="r num" :class="chgClass(selected.best_return?.oos?.ann_pct)">{{ pct(selected.best_return?.oos?.ann_pct) }}</td>
                    <td class="r num" :class="chgClass(selected.best_return?.oos?.total_return_pct)">{{ pct(selected.best_return?.oos?.total_return_pct) }}</td>
                    <td class="r num down">{{ pct(selected.best_return?.oos?.max_drawdown_pct) }}</td>
                    <td class="tool-sub">{{ selected.best_return?.current?.action }} {{ selected.best_return?.current?.position_weight_pct != null ? `${selected.best_return.current.position_weight_pct}%` : '' }}</td>
                  </tr>
                  <tr>
                    <td><span class="tool-tag">基准</span></td>
                    <td><b>买入持有</b></td>
                    <td class="r num" :class="chgClass(selected.buy_hold?.oos?.ann_pct)">{{ pct(selected.buy_hold?.oos?.ann_pct) }}</td>
                    <td class="r num" :class="chgClass(selected.buy_hold?.oos?.total_return_pct)">{{ pct(selected.buy_hold?.oos?.total_return_pct) }}</td>
                    <td class="r num down">{{ pct(selected.buy_hold?.oos?.max_drawdown_pct) }}</td>
                    <td class="tool-sub">{{ selected.buy_hold?.current?.action || '持有' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="tool-card">
            <h3>数据覆盖与可信度</h3>
            <div class="so-metrics">
              <div><span>历史区间</span><b>{{ selected.data?.start }} → {{ selected.data?.end }}</b></div>
              <div><span>交易日</span><b class="num">{{ selected.data?.n }}（约 {{ selected.data?.years }} 年）</b></div>
              <div><span>走步折数</span><b class="num">{{ selected.data?.folds }} 折</b></div>
              <div><span>样本外天数</span><b class="num">{{ selected.data?.oos_days }} 日</b></div>
              <div><span>60 日日均成交</span><b class="num">{{ selected.data?.avg_amount_60_yi }} 亿</b></div>
              <div><span>ST / 停牌</span><b class="num">{{ selected.data?.st_days }} 天 / {{ selected.data?.suspend_days }} 行</b></div>
            </div>
            <ul class="so-reasons">
              <li v-for="(r, i) in selected.trust?.reasons || []" :key="i">{{ r }}</li>
            </ul>
          </div>
          </template>
        </section>
      </div>

      <section class="tool-card" style="margin-top:14px">
        <h3>策略汇总 <span class="tool-sub">全部 {{ data.summary?.count }} 只标的的横截面统计</span></h3>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead><tr><th>策略</th><th>分类</th><th class="r">成为最优次数</th><th class="r">成为收益最高次数</th><th class="r">平均年化</th><th class="r">年化中位数</th><th class="r">平均回撤</th><th class="r">平均暴露</th><th class="r">跑赢买入持有</th></tr></thead>
            <tbody>
              <tr v-for="a in data.aggregate || []" :key="a.name">
                <td><b>{{ a.label }}</b><div class="tool-sub" style="max-width:320px">{{ a.rules }}</div></td>
                <td class="tool-sub">{{ a.category }}</td>
                <td class="r num">{{ a.wins_best }}</td>
                <td class="r num">{{ a.wins_return }}</td>
                <td class="r num" :class="chgClass(a.avg_ann)">{{ pct(a.avg_ann) }}</td>
                <td class="r num">{{ pct(a.med_ann) }}</td>
                <td class="r num down">{{ pct(a.avg_mdd) }}</td>
                <td class="r num">{{ fmt(a.avg_exposure) }}%</td>
                <td class="r num">{{ a.beat_bh_pct }}% <span class="tool-sub">({{ a.beat_bh }})</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="tool-sub" style="margin-top:8px">评分公式：{{ data.assumptions?.score_formula }}。历史回测不代表未来收益；A 档标的的「最优策略」也是在历史数据里选出来的，存在选择偏差。</p>
      </section>

      <section class="tool-card">
        <h3>全部标的 <span class="tool-sub">点击查看上方详情</span></h3>
        <div class="tool-scroll" style="max-height:440px">
          <table class="tool-table">
            <thead><tr><th>标的</th><th>板块</th><th class="r">综合分</th><th>可信</th><th>最优策略</th><th class="r">样本外年化</th><th class="r">最大回撤</th><th>当前动作</th><th></th></tr></thead>
            <tbody>
              <tr v-for="it in paged" :key="it.symbol">
                <td><b>{{ it.name }}</b><div class="tool-sub num">{{ it.symbol }} · {{ it.latest_date }}</div></td>
                <td class="tool-sub">{{ it.sector_name }}</td>
                <td class="r num">{{ fmt(it.overall_score) }}</td>
                <td><span class="tool-tag" :class="tierClass(it.trust?.tier)">{{ it.trust?.tier }}</span></td>
                <td>{{ it.best?.label }}</td>
                <td class="r num" :class="chgClass(it.best?.oos?.ann_pct)">{{ pct(it.best?.oos?.ann_pct) }}</td>
                <td class="r num down">{{ pct(it.best?.oos?.max_drawdown_pct) }}</td>
                <td class="tool-sub">{{ it.best?.current?.action }} {{ it.best?.current?.position_weight_pct != null ? `${it.best.current.position_weight_pct}%` : '' }}</td>
                <td><button class="tool-btn sm" type="button" @click="selectAndScroll(it.symbol)">查看</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="tool-pager">
          <button class="tool-btn sm" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button class="tool-btn sm" type="button" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span>每页 {{ PAGE_SIZE }} 条 · 共 {{ pagedAll.length }} 只</span>
        </div>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 数据来自单股走步样本外回测 · 不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

useHead({ title: '单股策略回测 · AlphaScope' })

interface Strategy { name?: string; label?: string; oos?: Record<string, number>; score?: number; current?: { action?: string; position_weight_pct?: number; text?: string } }
interface Item {
  symbol: string; name: string; sector_name?: string; report_href?: string; rating?: string; overall_score?: number; latest_price?: number; latest_date?: string
  shard?: number
  data?: Record<string, any>
  trust?: { tier?: string; label?: string; reasons?: string[] }
  verdict?: { level?: string; text?: string }
  best?: Strategy; best_return?: Strategy; buy_hold?: Strategy
}
interface Payload { summary?: Record<string, any>; assumptions?: Record<string, any>; aggregate?: Array<Record<string, any>>; skipped?: any[]; count: number; generated_at?: string; detail_shard_size?: number; items: Item[] }

const PAGE_SIZE = 30
const { data, error, loading, reload } = useClientJson<Payload>('stock-opt.json')
const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

const items = computed(() => data.value?.items || [])
const skipped = computed(() => data.value?.skipped || [])
const q = ref('')
const tier = ref('')
const sortBy = ref<'score' | 'ann' | 'beat'>('score')
const selectedSymbol = ref('')
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  const list = items.value.filter((it) => {
    if (kw && !`${it.symbol} ${it.name} ${it.sector_name || ''}`.toLowerCase().includes(kw)) return false
    if (tier.value && it.trust?.tier !== tier.value) return false
    return true
  })
  list.sort((a, b) => {
    if (sortBy.value === 'ann') return (b.best?.oos?.ann_pct ?? -1e9) - (a.best?.oos?.ann_pct ?? -1e9)
    if (sortBy.value === 'beat') {
      const ba = (a.best?.oos?.ann_pct ?? 0) - (a.buy_hold?.oos?.ann_pct ?? 0)
      const bb = (b.best?.oos?.ann_pct ?? 0) - (b.buy_hold?.oos?.ann_pct ?? 0)
      return bb - ba
    }
    return (b.overall_score ?? -1e9) - (a.overall_score ?? -1e9)
  })
  return list
})
watch(filtered, (list) => {
  if (!list.some((it) => it.symbol === selectedSymbol.value)) selectedSymbol.value = list[0]?.symbol || ''
})
const route = useRoute()
watch(items, (list) => {
  if (!list.length) return
  const qSym = String(route.query.symbol || route.query.code || '').trim()
  if (qSym && list.some((it) => it.symbol === qSym)) {
    selectedSymbol.value = qSym
    return
  }
  if (!selectedSymbol.value) {
    selectedSymbol.value = [...list].sort((a, b) => (b.overall_score ?? 0) - (a.overall_score ?? 0))[0]?.symbol || ''
  }
}, { immediate: true })
const details = ref<Record<string, Item>>({})
const detailLoading = ref(false)
const detailError = ref('')
const shardCache = new Map<number, Promise<Item[]>>()

function shardFile(shard: number) {
  return `stock-opt-details/shard_${String(shard).padStart(3, '0')}.json`
}
async function ensureDetail(symbol: string) {
  if (!symbol) return
  const baseItem = items.value.find((it) => it.symbol === symbol)
  if (!baseItem) return
  if (details.value[symbol]) {
    detailError.value = ''
    detailLoading.value = false
    return
  }
  const shard = baseItem.shard ?? 0
  detailLoading.value = true
  detailError.value = ''
  let p = shardCache.get(shard)
  if (!p) {
    p = fetchClientJson<Item[]>(shardFile(shard), { cache: true })
    shardCache.set(shard, p)
    p.catch(() => { shardCache.delete(shard) })
  }
  try {
    const rows = await p
    const merged = { ...details.value }
    for (const row of rows || []) {
      if (row?.symbol) merged[row.symbol] = row
    }
    details.value = merged
  } catch (e) {
    if (selectedSymbol.value === symbol) {
      detailError.value = e instanceof Error ? e.message : String(e)
    }
  } finally {
    if (selectedSymbol.value === symbol) detailLoading.value = false
  }
}
function retryDetail() {
  const baseItem = items.value.find((it) => it.symbol === selectedSymbol.value)
  if (!baseItem) return
  shardCache.delete(baseItem.shard ?? 0)
  ensureDetail(selectedSymbol.value)
}
watch(selectedSymbol, (sym) => {
  if (sym) ensureDetail(sym)
})
const selected = computed(() => {
  const baseItem = items.value.find((it) => it.symbol === selectedSymbol.value) || null
  if (!baseItem) return null
  const full = details.value[baseItem.symbol]
  return full ? { ...baseItem, ...full } : baseItem
})
const detailReady = computed(() => Boolean(selectedSymbol.value && details.value[selectedSymbol.value]))

const pagedAll = computed(() => filtered.value)
const page = ref(1)
const totalPages = computed(() => Math.max(1, Math.ceil(pagedAll.value.length / PAGE_SIZE)))
watch([q, tier, sortBy], () => { page.value = 1 })
watch(totalPages, (n) => { if (page.value > n) page.value = n })
const paged = computed(() => pagedAll.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

function selectAndScroll(symbol: string) {
  selectedSymbol.value = symbol
  if (typeof window !== 'undefined') window.scrollTo({ top: 260, behavior: 'smooth' })
}
function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function tierClass(t?: string) { return t === 'A' ? 'ok' : t === 'B' ? 'brand' : 'warn' }
function actionClass(a?: string) {
  const s = String(a || '')
  if (s.includes('买') || s.includes('加仓')) return 'up'
  if (s.includes('卖') || s.includes('减仓') || s.includes('止损')) return 'down'
  return ''
}
</script>

<style scoped>
.so-layout { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 14px; align-items: start; }
.so-side { position: sticky; top: var(--header-offset, 98px); margin-bottom: 0; max-height: calc(100vh - var(--header-offset, 98px) - 16px); display: flex; flex-direction: column; }
.so-list { overflow: auto; display: flex; flex-direction: column; gap: 4px; margin: 0 -4px; padding: 0 4px; }
.so-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; border: 1px solid transparent; background: transparent; padding: 7px 8px; border-radius: 9px; cursor: pointer; font-family: inherit; color: var(--ink); text-align: left; width: 100%; }
.so-item:hover { background: var(--surface-2); }
.so-item.on { background: var(--brand-soft); border-color: color-mix(in srgb, var(--brand) 30%, transparent); }
.so-item-main { min-width: 0; display: flex; flex-direction: column; gap: 1px; font-size: 12.5px; }
.so-detail { min-width: 0; }
.so-head { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.so-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; }
.so-metrics div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px; padding: 7px 9px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.so-metrics span { font-size: 10.5px; color: var(--muted); }
.so-metrics b { font-size: 13px; }
.so-reasons { margin: 9px 0 0; padding-left: 18px; font-size: 12px; color: var(--ink-2); line-height: 1.7; }
@media (max-width: 900px) { .so-layout { grid-template-columns: 1fr; } .so-side { position: static; max-height: 340px; } }
</style>