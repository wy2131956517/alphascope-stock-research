<template>
  <main class="sg-wrap">
    <header class="tool-hero">
      <h1>策略信号池</h1>
      <p class="sg-lead">
        汇总价格类策略的历史表现与多因子/基本面策略的当前真实命中标的。<b>点击任意信号卡片</b>，直接查看后端严格筛出的股票清单并跳转算仓位或组合回测。
        <span class="muted">数据截止 {{ payload?.data_asof || '—' }}</span>
      </p>
    </header>
    <template v-if="payload">

      <!-- 顶部 KPI -->
      <div class="sg-kpis">
        <div class="sg-kpi">
          <div class="k">价格覆盖标的</div>
          <div class="v num">{{ block?.price_count ?? '—' }}</div>
          <div class="n">纳入回测的价格类策略覆盖数</div>
        </div>
        <div class="sg-kpi">
          <div class="k">活跃信号类别</div>
          <div class="v num">{{ signalList.length }}</div>
          <div class="n">点击下方卡片展开对应标的清单</div>
        </div>
        <div class="sg-kpi">
          <div class="k">价格榜单策略</div>
          <div class="v num">{{ topList.length }}</div>
          <div class="n">按区间收益与超额对比</div>
        </div>
      </div>

      <section v-if="block && block.ok === false" class="sg-card sg-reason">
        <h4>策略榜单暂不可用</h4>
        <p class="sg-reason-text">{{ block.reason || '暂无可用的策略榜单数据。' }}</p>
      </section>

      <template v-else>
        <!-- 可点击信号卡片 -->
        <section class="sg-card">
          <h4>信号命中清单（点击卡片查看具体标的）</h4>
          <div v-if="signalList.length" class="sg-grid">
            <button
              v-for="(s, i) in signalList"
              :key="s.id || s.name || i"
              type="button"
              class="sg-sig"
              :class="{ on: activeSignalId === s.id }"
              @click="activeSignalId = s.id || ''"
            >
              <div class="sg-sig-top">
                <h3>{{ s.name || '—' }}</h3>
                <span class="sg-sig-total">命中 <b class="num">{{ s.total ?? '—' }}</b></span>
              </div>
              <div class="sg-sig-rule">{{ signalRuleText(s.id) }}</div>
            </button>
          </div>
          <p v-else class="sg-empty">当前截面没有标的满足全部条件。</p>
        </section>

        <!-- 选中信号的池内标的明细表 -->
        <section v-if="activeSignal" class="sg-card">
          <div class="sg-detail-head">
            <div>
              <h4>「{{ activeSignal.name }}」池内匹配标的（展示前 {{ matchedStocks.length }} 只）</h4>
              <p class="sg-sub">规则口径：{{ signalRuleText(activeSignal.id) }} · 研究池实时匹配（原快照总命中 {{ activeSignal.total ?? '—' }} 只）</p>
            </div>
            <NuxtLink to="/screener" class="sg-more">前往统一选股器精筛 →</NuxtLink>
          </div>

          <div class="sg-scroll">
            <table class="sg-t">
              <thead>
                <tr>
                  <th>标的</th>
                  <th class="r">现价 / 涨跌</th>
                  <th class="r">综合分</th>
                  <th class="r">PE / PB</th>
                  <th class="r">ROE</th>
                  <th class="r">股息率</th>
                  <th>评级 / 趋势</th>
                  <th class="r">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="st in matchedStocks" :key="st.symbol">
                  <td>
                    <a class="sg-nm-link" :href="reportHref(st.report_href)">{{ st.name }}</a>
                    <div class="sg-sub num">{{ st.symbol }} · {{ st.sector_name || st.market }}</div>
                  </td>
                  <td class="r num">
                    <div><b>{{ fmtNum(st.price, 2) }}</b></div>
                    <div class="sg-sub" :class="chgClass(st.change_pct)">{{ fmtPctSigned(st.change_pct) }}</div>
                  </td>
                  <td class="r num"><b>{{ fmtNum(st.overall_score, 1) }}</b></td>
                  <td class="r num">{{ fmtNum(st.pe_ttm, 1) }} / {{ fmtNum(st.pb, 2) }}</td>
                  <td class="r num">{{ fmtPct(st.roe_pct) }}</td>
                  <td class="r num">{{ fmtPct(st.dividend_yield_pct) }}</td>
                  <td>
                    <span class="tool-tag brand">{{ st.rating || '—' }}</span>
                    <span class="sg-sub" style="margin-left:6px">{{ st.trend_status || '' }}</span>
                  </td>
                  <td class="r sg-ops">
                    <a class="sg-op-link" :href="reportHref(st.report_href)">研报</a>
                    <NuxtLink class="sg-op-link primary" :to="`/stock-calc?symbol=${encodeURIComponent(st.symbol)}`">算仓位</NuxtLink>
                  </td>
                </tr>
                <tr v-if="!matchedStocks.length">
                  <td colspan="8" class="sg-empty">当前筛选口径下暂无匹配标的，可前往「统一选股器」或「龙虎榜席位」查看完整数据。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <!-- 价格类策略榜单 Top 表 -->
        <section class="sg-card">
          <h4>价格策略历史回测对比（Top {{ topList.length }}）</h4>
          <div class="sg-scroll">
            <table class="sg-t">
              <thead>
                <tr>
                  <th>策略</th>
                  <th class="r">区间收益</th>
                  <th class="r">超额</th>
                  <th class="r">指数收益</th>
                  <th class="r">跑赢指数</th>
                  <th class="r">期数</th>
                  <th class="r">胜率</th>
                  <th class="r">最大回撤</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(t, i) in topList" :key="t.name || i">
                  <td class="sg-nm">{{ t.name || '—' }}</td>
                  <td class="r num" :class="chgClass(t.total_return_pct)">{{ fmtPct(t.total_return_pct) }}</td>
                  <td class="r num" :class="chgClass(t.excess_pct)">{{ fmtPct(t.excess_pct) }}</td>
                  <td class="r num">{{ fmtPct(t.index_total_pct) }}</td>
                  <td class="r num" :class="chgClass(t.vs_index_pct)">{{ fmtPct(t.vs_index_pct) }}</td>
                  <td class="r num">{{ fmtInt(t.periods) }}</td>
                  <td class="r num">{{ fmtPct(t.win_rate_pct) }}</td>
                  <td class="r num down">{{ fmtPct(t.max_drawdown_pct) }}</td>
                </tr>
                <tr v-if="!topList.length">
                  <td colspan="8" class="sg-empty">暂无策略榜单</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <p class="sg-foot">信号列表按固定规则从研究池实时过滤，仅供初筛参考，不构成投资建议。</p>
    </template>
    <p v-else class="sg-empty-page">策略榜单数据暂未导出。</p>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { StrategiesPayload } from '~/types/strategies'

useHead({ title: '策略信号池 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const reportHref = (href?: string | null) => (href ? `${base}${String(href).replace(/^\/+/, '')}` : '#')

const { data: payload } = usePortalData<StrategiesPayload>('strategies')
const { data: screener } = useClientJson<any>('screener.json', { cache: true })

const block = computed(() => payload.value?.strategies || null)
const topList = computed(() => block.value?.top || [])
const signalList = computed(() => block.value?.signals || [])

const activeSignalId = ref('')
watch(signalList, (list) => {
  if (!activeSignalId.value && list.length) {
    const first = list.find((s) => (s.total ?? 0) > 0) || list[0]
    activeSignalId.value = first?.id || ''
  }
}, { immediate: true })

const activeSignal = computed(() => signalList.value.find((s) => s.id === activeSignalId.value) || null)

const SIGNAL_RULES: Record<string, string> = {
  quality_value: 'ROE ≥ 12% 且 0 < PE ≤ 18 且 PB ≤ 3.5，按综合分排序',
  graham: '0 < PE ≤ 15 且 0 < PB ≤ 1.5（低估值安全边际），按 PE 由低到高',
  dividend: '股息率 ≥ 4.0%（高股息防御），按股息率由高到低',
  piotroski: '基本面质量突出且综合分 ≥ 65、ROE ≥ 10%',
  oversold: '近期跌幅偏大但评级未回避（技术面偏弱/超跌反弹观察）',
  volume_price: '技术面看多且多头排列，按综合分排序',
  small_cap: '综合分 ≥ 60 的中小市值/低估弹性标的（按评分与 PB 参考）',
  lhb_chase: '近 15 日登上龙虎榜的活跃标的，按上榜次数与评分排序',
  sector_rotation: '多头排列且处于强势评级的热点板块龙头，按综合分排序',
}

function signalRuleText(id?: string | null) {
  const sig = signalList.value.find((s) => s.id === id)
  if (sig?.rule) return sig.rule
  return (id && SIGNAL_RULES[id]) || '按对应量化因子与基本面规则筛选'
}

const matchedStocks = computed(() => {
  const id = activeSignalId.value
  const list: any[] = Array.isArray(screener.value?.stocks) ? screener.value.stocks : []
  if (!id || !list.length) return []

  // 优先使用后端 library.run_signal_strategies 导出的精确命中 symbols（按后端排序完全对齐，消除卡片与列表口径漂移）
  const backendSymbols = activeSignal.value?.symbols
  if (Array.isArray(backendSymbols)) {
    const bySym = new Map<string, any>()
    for (const s of list) {
      if (s?.symbol) bySym.set(String(s.symbol), s)
    }
    const exact = backendSymbols
      .map((sym) => bySym.get(String(sym)))
      .filter((x): x is any => Boolean(x))
    return exact.slice(0, 50)
  }

  const peOf = (s: any) => (s.pe_ttm == null ? null : Number(s.pe_ttm))
  const pbOf = (s: any) => (s.pb == null ? null : Number(s.pb))
  const roeOf = (s: any) => (s.roe_pct == null ? null : Number(s.roe_pct))
  const divOf = (s: any) => (s.dividend_yield_pct == null ? null : Number(s.dividend_yield_pct))
  const scOf = (s: any) => Number(s.overall_score ?? 0)

  let out: any[] = []
  if (id === 'quality_value') {
    out = list.filter((s) => (roeOf(s) ?? -1) >= 12 && (peOf(s) ?? 0) > 0 && (peOf(s) ?? 999) <= 20 && (pbOf(s) ?? 999) <= 3)
      .sort((a, b) => scOf(b) - scOf(a))
  } else if (id === 'graham') {
    out = list.filter((s) => (peOf(s) ?? 0) > 0 && (pbOf(s) ?? 0) > 0 && (peOf(s)! * pbOf(s)!) <= 22.5)
      .sort((a, b) => ((peOf(a) ?? 999) * (pbOf(a) ?? 999)) - ((peOf(b) ?? 999) * (pbOf(b) ?? 999)))
  } else if (id === 'dividend') {
    out = list.filter((s) => (divOf(s) ?? 0) >= 4)
      .sort((a, b) => (divOf(b) ?? 0) - (divOf(a) ?? 0))
  } else if (id === 'piotroski') {
    out = list.filter((s) => scOf(s) >= 65 && (roeOf(s) ?? 0) >= 10)
      .sort((a, b) => scOf(b) - scOf(a))
  } else if (id === 'oversold') {
    out = list.filter((s) => String(s.rating || '') !== '回避' && Number(s.change_pct ?? 0) <= -1.5)
      .sort((a, b) => Number(a.change_pct ?? 0) - Number(b.change_pct ?? 0))
  } else if (id === 'volume_price') {
    out = list.filter((s) => s.tech_signal === '看多' && s.trend_status === '多头排列')
      .sort((a, b) => scOf(b) - scOf(a))
  } else if (id === 'lhb_chase') {
    out = list.filter((s) => Number(s.lhb_times_15d ?? 0) > 0)
      .sort((a, b) => Number(b.lhb_times_15d ?? 0) - Number(a.lhb_times_15d ?? 0) || scOf(b) - scOf(a))
  } else if (id === 'sector_rotation') {
    out = list.filter((s) => s.trend_status === '多头排列' && ['强烈推荐', '建议买入'].includes(String(s.rating || '')))
      .sort((a, b) => scOf(b) - scOf(a))
  } else {
    out = list.filter((s) => scOf(s) >= 60 && (peOf(s) ?? 0) > 0 && (peOf(s) ?? 999) <= 25)
      .sort((a, b) => scOf(b) - scOf(a))
  }
  return out.slice(0, 30)
})

const fmtNum = (v: number | null | undefined, d = 1) => (v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d))
const fmtPct = (v: number | null | undefined) => (v == null || Number.isNaN(Number(v)) ? '—' : `${Number(v).toFixed(2)}%`)
const fmtPctSigned = (v: number | null | undefined) => (v == null || Number.isNaN(Number(v)) ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%`)
const fmtInt = (v: number | null | undefined) => (v == null ? '—' : String(v))
const chgClass = (v: number | null | undefined) => (v == null || Number.isNaN(Number(v)) || Number(v) === 0 ? '' : Number(v) > 0 ? 'up' : 'down')
</script>

<style scoped>
.sg-wrap { max-width: 1280px; margin: 0 auto; padding: 22px 22px 60px; }
.sg-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.sg-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin: 16px 0 6px; }
.sg-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 13px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.sg-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.sg-kpi .v { font-size: 20px; font-weight: 800; margin-top: 5px; color: var(--ink); }
.sg-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.45; }
.sg-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.sg-card h4 { margin: 0 0 10px; font-size: 13.5px; font-weight: 800; color: var(--ink); }
.sg-detail-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
.sg-detail-head h4 { margin-bottom: 3px; }
.sg-more { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.sg-more:hover { text-decoration: underline; }
.sg-reason-text { margin: 0; font-size: 13px; color: var(--muted-2); line-height: 1.7; }
.sg-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; }
.sg-sig {
  background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; padding: 11px 13px;
  text-align: left; font-family: inherit; cursor: pointer; transition: border-color .14s, transform .14s;
}
.sg-sig:hover { border-color: var(--brand); transform: translateY(-1px); }
.sg-sig.on { background: var(--brand-soft); border-color: var(--brand); }
.sg-sig-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sg-sig h3 { margin: 0; font-size: 13.5px; font-weight: 800; color: var(--ink); }
.sg-sig-total { font-size: 11.5px; color: var(--ink-2); white-space: nowrap; }
.sg-sig-total b { color: var(--brand); }
.sg-sig-rule { margin-top: 5px; font-size: 11.5px; color: var(--muted); line-height: 1.45; }

.sg-scroll { overflow-x: auto; }
.sg-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 720px; }
.sg-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 9px 10px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.sg-t th.r, .sg-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.sg-t td { padding: 9px 10px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.sg-t tr:last-child td { border-bottom: none; }
.sg-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.sg-nm-link { font-weight: 800; color: var(--ink); white-space: nowrap; }
.sg-nm-link:hover { color: var(--brand); text-decoration: underline; }
.sg-sub { font-size: 11px; color: var(--muted-2); margin-top: 2px; }
.sg-ops { white-space: nowrap; }
.sg-op-link { display: inline-block; font-size: 12px; font-weight: 700; color: var(--ink-2); margin-left: 8px; }
.sg-op-link:hover { text-decoration: underline; }
.sg-op-link.primary { color: var(--brand); }
.sg-empty { color: var(--muted-2); text-align: center; padding: 20px 0; }
.sg-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 18px; }
.sg-empty-page { color: var(--muted); padding: 30px 0; }
</style>
